#!/usr/bin/env python3
"""Turn the MyTelegram iOS fork (loyldg/mytelegram-ios, branch layer232) into LarpGram.

  python patch_ios.py <ios-src> --host larpgram.duckdns.org --pubkey server_public.pem --icon larpgram-icon.jpg

- display name LarpGram, own icon
- connects to the LarpGram server by host name with the server's RSA key
- gift captions are not sent (the MyTelegram session server cannot parse them)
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("--host", required=True)
    ap.add_argument("--pubkey", type=Path, required=True)
    ap.add_argument("--icon", type=Path, required=True)
    a = ap.parse_args()
    pem = a.pubkey.read_text().strip()
    if "BEGIN RSA PUBLIC KEY" not in pem or not re.fullmatch(r"[A-Za-z0-9.-]+", a.host):
        raise SystemExit("bad key or host")
    src = a.src

    # server address (MtProtoKit resolves host names itself)
    sub(src / "submodules/TelegramCore/Sources/Network/Network.swift", r'"192\.168\.1\.100"', f'"{a.host}"')

    # server RSA key (fingerprint is computed by MtProtoKit)
    objc_key = '@"' + '"\n             "'.join(l + "\\n" for l in pem.splitlines()[:-1]) + '"\n             "' + pem.splitlines()[-1] + '"'
    p = src / "submodules/MtProtoKit/Sources/MTDatacenterAuthMessageService.m"
    s = p.read_text()
    s, n = re.subn(r'initWithPublicKey:@"-----BEGIN RSA PUBLIC KEY-----\\n".*?"-----END RSA PUBLIC KEY-----"',
                   lambda m: "initWithPublicKey:" + objc_key, s, flags=re.S)
    if n < 2:
        raise SystemExit("patch failed: MTDatacenterAuthMessageService.m keys")
    p.write_text(s)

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
