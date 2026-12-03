#!/usr/bin/env python3
"""Turn the MyTelegram Android fork (loyldg/mytelegram-android, branch layer232) into LarpGram.

  python patch_android.py <android-src> --host larpgram.duckdns.org --pubkey server_public.pem --icon larpgram-icon.jpg

- app name LarpGram, own icon, package org.larpgram.messenger (installs next to real Telegram)
- connects to the LarpGram server by host name (resolved on the device) with the server's RSA key
- +888 / +999 LarpGram numbers in the country list
- gift captions are not sent (the MyTelegram session server cannot parse them)
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rsa_fingerprint import fingerprint  # noqa: E402

PACKAGE = "org.larpgram.messenger"


def sub(path: Path, pattern: str, repl: str, count: int = 0, flags: int = 0, literal: bool = False):
    s = path.read_text(encoding="utf-8")
    if literal:
        if pattern not in s:
            raise SystemExit(f"patch failed: {path}: {pattern[:60]!r} not found")
        new = s.replace(pattern, repl) if not count else s.replace(pattern, repl, count)
    else:
        new, n = re.subn(pattern, repl, s, count=count, flags=flags)
        if not n:
            raise SystemExit(f"patch failed: {path}: /{pattern[:60]}/ not found")
    path.write_text(new, encoding="utf-8")


def patch_server(src: Path, host: str, pem: str):
    tgnet = src / "TMessagesProj/jni/tgnet"
    # 1. default datacenter address -> LarpGram host
    sub(tgnet / "ConnectionsManager.cpp", r'std::string ipv4="[^"]*";', f'std::string ipv4="{host}";')
    # 2. allow host names for datacenter addresses (resolved with getaddrinfo on the network thread)
    cs = tgnet / "ConnectionSocket.cpp"
    sub(cs, '''            if (inet_pton(AF_INET, address.c_str(), &socketAddress.sin_addr.s_addr) != 1) {
                if (LOGS_ENABLED) DEBUG_E("connection(%p) bad ipv4 %s", this, address.c_str());
                closeSocket(1, -1);
                return;
            }''', '''            if (inet_pton(AF_INET, address.c_str(), &socketAddress.sin_addr.s_addr) != 1) {
                // LarpGram: the server address may be a host name
                struct addrinfo hints = {}, *resolved = nullptr;
                hints.ai_family = AF_INET;
                hints.ai_socktype = SOCK_STREAM;
                if (getaddrinfo(address.c_str(), nullptr, &hints, &resolved) != 0 || resolved == nullptr) {
                    if (LOGS_ENABLED) DEBUG_E("connection(%p) can't resolve %s", this, address.c_str());
                    closeSocket(1, -1);
                    return;
                }
                socketAddress.sin_addr = ((struct sockaddr_in *) resolved->ai_addr)->sin_addr;
                freeaddrinfo(resolved);
            }''', literal=True)
    s = cs.read_text()
    if "#include <netdb.h>" not in s:
        cs.write_text("#include <netdb.h>\n" + s)
    # 3. server RSA key + fingerprint
    hs = tgnet / "Handshake.cpp"
    s = hs.read_text()
    m = re.search(r'(if \(serverPublicKeys\.empty\(\)\) \{)(.*?)(\n\s*\}\n)', s, re.S)
    if not m:
        raise SystemExit("patch failed: Handshake.cpp key block not found")
    lines = [l for l in pem.strip().splitlines()]
    key_c = "\n".join(f'"{l}\\n"' for l in lines)
    block = (f'{m.group(1)}\n                serverPublicKeys.emplace_back({key_c});\n'
             f'                serverPublicKeysFingerprints.push_back({hex(fingerprint(pem))}ULL);')
    hs.write_text(s[:m.start()] + block + m.group(3) + s[m.end():])


def patch_branding(src: Path, icon: Path):
    sub(src / "gradle.properties", r"^APP_PACKAGE=.*$", f"APP_PACKAGE={PACKAGE}", flags=re.M)
    gs = src / "TMessagesProj_App/google-services.json"
    gs.write_text(gs.read_text().replace('"org.telegram.messenger', f'"{PACKAGE}'))
    strings = src / "TMessagesProj/src/main/res/values/strings.xml"
    sub(strings, r'<string name="AppName">[^<]*</string>', '<string name="AppName">LarpGram</string>')
    sub(strings, r'<string name="AppNameBeta">[^<]*</string>', '<string name="AppNameBeta">LarpGram Beta</string>')
    # only the two ABIs real phones use: halves the build time
    sub(src / "TMessagesProj_App/build.gradle",
        r'(afat \{\s*ndk \{\s*abiFilters )"armeabi-v7a", "arm64-v8a", "x86", "x86_64"',
        r'\1"armeabi-v7a", "arm64-v8a"', count=1)
    make_icons(src / "TMessagesProj/src/main/res", icon)


def make_icons(res: Path, icon: Path):
    from PIL import Image, ImageDraw
    img = Image.open(icon).convert("RGB")
    # white glyph on transparent background for adaptive / monochrome layers
    gray = img.convert("L")
    glyph = Image.new("RGBA", img.size, (255, 255, 255, 0))
    glyph.putalpha(gray.point(lambda v: 255 if v > 128 else 0))
    glyph = glyph.crop(glyph.getbbox())
    sizes = {"mdpi": 1, "hdpi": 1.5, "xhdpi": 2, "xxhdpi": 3, "xxxhdpi": 4}
    for d, k in sizes.items():
        folder = res / f"mipmap-{d}"
        legacy = round(48 * k)
        sq = img.resize((legacy, legacy), Image.LANCZOS)
        sq.save(folder / "ic_launcher.png")
        mask = Image.new("L", (legacy, legacy), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, legacy - 1, legacy - 1), fill=255)
        rnd = Image.new("RGBA", (legacy, legacy), (0, 0, 0, 0))
        rnd.paste(sq, (0, 0), mask)
        rnd.save(folder / "ic_launcher_round.png")
        full = round(108 * k)          # adaptive canvas 108dp, glyph inside the 66dp safe zone
        box = 44 * k                   # glyph height/width inside the safe zone
        scale = box / max(glyph.size)
        g = glyph.resize((max(1, round(glyph.width * scale)), max(1, round(glyph.height * scale))), Image.LANCZOS)
        fg = Image.new("RGBA", (full, full), (0, 0, 0, 0))
        fg.paste(g, ((full - g.width) // 2, (full - g.height) // 2), g)
        fg.save(folder / "larp_icon_foreground.png")
    values = res / "values/larp_colors.xml"
    values.write_text('<?xml version="1.0" encoding="utf-8"?>\n<resources>\n'
                      '    <color name="larp_icon_background">#000000</color>\n</resources>\n')
    adaptive = ('<?xml version="1.0" encoding="utf-8"?>\n'
                '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
                '    <background android:drawable="@color/larp_icon_background" />\n'
                '    <foreground android:drawable="@mipmap/larp_icon_foreground" />\n'
                '    <monochrome android:drawable="@mipmap/larp_icon_foreground" />\n'
                '</adaptive-icon>\n')
    for name in ("ic_launcher.xml", "ic_launcher_round.xml"):
        (res / "mipmap-anydpi-v26" / name).write_text(adaptive)


def patch_features(src: Path):
    countries = src / "TMessagesProj/src/main/assets/countries.txt"
    s = countries.read_text(encoding="utf-8")
    s = re.sub(r"^888;FT;[^;]*;", "888;FT;LarpGram;", s, flags=re.M)
    if "\n999;" not in "\n" + s:
        s = s.rstrip("\n") + "\n999;YL;LarpGram;XXX XXXX\n"
    countries.write_text(s, encoding="utf-8")
    # the server's country list replaces countries.txt and has no +999: let the bot validate numbers
    sub(src / "TMessagesProj/src/main/java/org/telegram/ui/LoginActivity.java",
        "} else if (countryState == COUNTRY_STATE_INVALID && !BuildVars.DEBUG_VERSION",
        "} else if (false && countryState == COUNTRY_STATE_INVALID && !BuildVars.DEBUG_VERSION", literal=True)
    # gift captions: MyTelegram's session server fails on them, so they are not sent
    sub(src / "TMessagesProj/src/main/java/org/telegram/ui/Stars/StarsController.java",
        "        if (text != null && !TextUtils.isEmpty(text.text)) {\n            inputInvoice.flags |= 2;",
        "        if (false && text != null && !TextUtils.isEmpty(text.text)) { // LarpGram: no gift captions\n"
        "            inputInvoice.flags |= 2;", literal=True)


def patch_wallet_rows(src: Path):
    # Settings: always show "My Stars" and "My TON" (internal LarpGram balances), even at 0
    sub(src / "TMessagesProj/src/main/java/org/telegram/ui/ProfileActivity.java",
        "if (ApplicationLoader.isBetaBuild() || ApplicationLoader.isStandaloneBuild() || ApplicationLoader.isHuaweiStoreBuild() || (StarsController.getInstance(currentAccount, true).balanceAvailable()",
        "if (true || ApplicationLoader.isBetaBuild() || ApplicationLoader.isStandaloneBuild() || ApplicationLoader.isHuaweiStoreBuild() || (StarsController.getInstance(currentAccount, true).balanceAvailable()",
        literal=True)


def patch_profile_gifts(src: Path):
    # Pinned NFTs around the profile avatar: draw the first frame, do not play the animation
    p = src / "TMessagesProj/src/main/java/org/telegram/ui/Stars/ProfileGiftsView.java"
    for arg in ("g.document", "g.documentId"):
        sub(p, f"AnimatedEmojiDrawable.make(currentAccount, AnimatedEmojiDrawable.CACHE_TYPE_MESSAGES, {arg})",
            f"AnimatedEmojiDrawable.make(currentAccount, AnimatedEmojiDrawable.CACHE_TYPE_ALERT_PREVIEW_STATIC, {arg})",
            literal=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("--host", required=True)
    ap.add_argument("--pubkey", type=Path, required=True)
    ap.add_argument("--icon", type=Path, required=True)
    a = ap.parse_args()
    pem = a.pubkey.read_text()
    if "BEGIN RSA PUBLIC KEY" not in pem:
        raise SystemExit("the public key must be PKCS#1 PEM (BEGIN RSA PUBLIC KEY), as printed by install.sh")
    if not re.fullmatch(r"[A-Za-z0-9.-]+", a.host):
        raise SystemExit("bad host")
    patch_server(a.src, a.host, pem)
    patch_branding(a.src, a.icon)
    patch_features(a.src)
    patch_wallet_rows(a.src)
    patch_profile_gifts(a.src)
    print(f"patched for {a.host}, key fingerprint {hex(fingerprint(pem))}")


if __name__ == "__main__":
    main()
