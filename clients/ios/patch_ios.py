#!/usr/bin/env python3
"""Turn the MyTelegram iOS fork (loyldg/mytelegram-ios, branch layer232) into LarpGram.

  python patch_ios.py <ios-src> --host larpgram.duckdns.org --pubkey server_public.pem --icon larpgram-icon.jpg

- display name LarpGram, own icon
- connects to the LarpGram server by host name with the server's RSA key
- gift captions are not sent (the MyTelegram session server cannot parse them)
- refreshes the expired fake provisioning profiles (re-signed with the same fake certificate)
The IPA is built with Telegram's fake codesigning: re-sign it with your own Apple ID
(Sideloadly / AltStore / ESign) to install.
"""
import argparse
import re
from pathlib import Path


def sub(path: Path, pattern: str, repl: str, flags: int = 0, literal: bool = False):
    s = path.read_text(encoding="utf-8")
    if literal:
        if pattern not in s:
            raise SystemExit(f"patch failed: {path}: {pattern[:60]!r} not found")
        new = s.replace(pattern, repl)
    else:
        new, n = re.subn(pattern, repl, s, flags=flags)
        if not n:
            raise SystemExit(f"patch failed: {path}: /{pattern[:60]}/ not found")
    path.write_text(new, encoding="utf-8")


def refresh_fake_profiles(src: Path, years: int = 5):
    """Telegram's fake provisioning profiles expire (rules_apple refuses expired ones):
    re-sign them, with a later ExpirationDate, using the fake self-signed certificate."""
    import datetime
    import plistlib
    import subprocess
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.serialization import pkcs7, pkcs12
    fake = src / "build-system/fake-codesigning"
    key, cert, _ = pkcs12.load_key_and_certificates((fake / "certs/SelfSigned.p12").read_bytes(), b"")
    until = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0, tzinfo=None) + datetime.timedelta(days=365 * years)
    for prof in sorted((fake / "profiles").glob("*.mobileprovision")):
        der = prof.read_bytes()
        raw = subprocess.run(["openssl", "cms", "-verify", "-noverify", "-inform", "DER"], input=der,
                             capture_output=True, check=False).stdout
        if not raw:  # LibreSSL has no cms: the plist is stored as-is inside the DER blob
            raw = der[der.index(b"<?xml"):der.index(b"</plist>") + len(b"</plist>")]
        info = plistlib.loads(raw)
        info["ExpirationDate"] = until
        body = plistlib.dumps(info)
        signed = (pkcs7.PKCS7SignatureBuilder().set_data(body).add_signer(cert, key, hashes.SHA256())
                  .sign(serialization.Encoding.DER, []))
        prof.write_bytes(signed)
    print(f"fake provisioning profiles valid until {until:%Y-%m-%d}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("--host", required=True)
    ap.add_argument("--ip", default="", help="server IPv4, tried before the host name")
    ap.add_argument("--pubkey", type=Path, required=True)
    ap.add_argument("--icon", type=Path, required=True)
    a = ap.parse_args()
    pem = a.pubkey.read_text().strip()
    if "BEGIN RSA PUBLIC KEY" not in pem or not re.fullmatch(r"[A-Za-z0-9.-]+", a.host):
        raise SystemExit("bad key or host")
    src = a.src

    # server address: the IP first (on iOS the app did not reach the server by host name),
    # the host name as a second address for when the IP changes
    if a.ip and not re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", a.ip):
        raise SystemExit("bad ip")
    # MTContext walks the list from the end: the IP goes last so it is tried first
    seeds = f'"{a.host}"' + (f', "{a.ip}"' if a.ip else "")
    sub(src / "submodules/TelegramCore/Sources/Network/Network.swift", r'"192\.168\.1\.100"', seeds)

    # server RSA key (fingerprint is computed by MtProtoKit)
    objc_key = '@"' + '"\n             "'.join(l + "\\n" for l in pem.splitlines()[:-1]) + '"\n             "' + pem.splitlines()[-1] + '"'
    p = src / "submodules/MtProtoKit/Sources/MTDatacenterAuthMessageService.m"
    s = p.read_text()
    s, n = re.subn(r'initWithPublicKey:@"-----BEGIN RSA PUBLIC KEY-----\\n".*?"-----END RSA PUBLIC KEY-----"',
                   lambda m: "initWithPublicKey:" + objc_key, s, flags=re.S)
    if n < 2:
        raise SystemExit("patch failed: MTDatacenterAuthMessageService.m keys")
    p.write_text(s)

    refresh_fake_profiles(src)

    # sideloading (Sideloadly / AltStore with a personal Apple ID) renames the bundle and often
    # leaves the app without its app group: Telegram then stops on a black screen ("Error 2").
    # Fall back to the app's own Library folder (extensions then don't share data, the app works).
    sub(src / "submodules/TelegramUI/Sources/AppDelegate.swift",
        "let maybeAppGroupUrl = FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: appGroupName)\n",
        "let maybeAppGroupUrl = FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: appGroupName)"
        " ?? FileManager.default.urls(for: .libraryDirectory, in: .userDomainMask).first // LarpGram: sideloaded\n",
        literal=True)

    # GitHub's macOS runners ship an older Xcode than the fork asks for: drop the one
    # iOS 27.1-only call (an optional layout hint) so the app builds with that SDK too
    sub(src / "submodules/Display/Source/WindowContent.swift",
        "return self.eventView.reservedRegions(kind: .division).first(where: \\.isActive)?.frame",
        "return nil // LarpGram: needs the iOS 27.1 SDK", literal=True)
    # the Swift 6.3 compiler of that Xcode crashes in its SIL ownership verifier on these modules
    for module in ("submodules/TelegramUI/Components/ShareScreen",):
        sub(src / module / "BUILD", '    copts = [\n        "-warnings-as-errors",\n    ],',
            '    copts = [\n        "-warnings-as-errors",\n        "-Xfrontend", "-disable-sil-ownership-verifier",\n    ],',
            literal=True)

    # Settings: always show "My TON" (internal LarpGram balance), even at 0
    sub(src / "submodules/TelegramUI/Components/PeerInfo/PeerInfoScreen/Sources/PeerInfoSettingsItems.swift",
        "    if let tonState = data.tonState {\n        if abs(tonState.balance.value) > 0 {",
        "    if let tonState = data.tonState {\n        if true { // LarpGram",
        literal=True)
    sub(src / "submodules/TelegramUI/Components/PeerInfo/PeerInfoScreen/Sources/PeerInfoSettingsItems.swift",
        "        if !isPremiumDisabled || abs(starsState.balance.value) > 0 {",
        "        if true { // LarpGram", literal=True)

    # name
    sub(src / "Telegram/BUILD", r"(<key>CFBundleDisplayName</key>\s*<string>)Telegram(</string>)", r"\1LarpGram\2")

    # gift captions
    sub(src / "submodules/TelegramCore/Sources/TelegramEngine/Payments/BotPaymentForm.swift",
        "        if let text, !text.isEmpty {\n            flags |= (1 << 1)",
        "        if false, let text, !text.isEmpty { // LarpGram: no gift captions\n            flags |= (1 << 1)",
        literal=True)

    # icon: every image of the default icon set, same pixel size, opaque
    from PIL import Image
    icon = Image.open(a.icon).convert("RGB")
    iconset = src / "Telegram/Telegram-iOS/DefaultAppIcon.xcassets/AppIconLLC.appiconset"
    for f in iconset.glob("*.png"):
        w, h = Image.open(f).size
        icon.resize((w, h), Image.LANCZOS).save(f)
    print(f"patched for {a.host}")


if __name__ == "__main__":
    main()
