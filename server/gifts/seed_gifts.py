#!/usr/bin/env python3
"""Upload LarpGram gift stickers to the server and register gifts in the auth bot.

Runs once after installation (idempotent: does nothing if the catalog already has gifts).
Logs in to LarpGram as the service account (+999 000 0000, code taken from the bot API),
uploads every .tgs as a document and registers gift types and NFT attributes.

  python seed_gifts.py --server 127.0.0.1:20443 --bot http://127.0.0.1:8088 --secret ... \
                       --pubkey server_public.pem --stickers build
"""
import argparse
import asyncio
import json
from pathlib import Path

import aiohttp
from telethon import TelegramClient, connection, errors, functions, types
from telethon.crypto import rsa
from telethon.sessions import StringSession


async def main(a):
    headers = {"X-Api-Secret": a.secret}
    async with aiohttp.ClientSession(headers=headers) as http:
        async def get(p):
            async with http.get(a.bot + p) as r:
                return await r.json()

        async def post(p, j=None):
            async with http.post(a.bot + p, json=j or {}) as r:
                data = await r.json()
                if not data.get("ok"):
                    raise SystemExit(f"bot API {p} failed: {data}")
                return data

        if (await get("/api/gifts/catalog")).get("gifts"):
            print("gift catalog already seeded, nothing to do")
            return

        phone = "+" + (await post("/api/admin/system_number"))["phone"]
        rsa.add_key(Path(a.pubkey).read_text(), old=False)
        host, port = a.server.split(":")
        session = StringSession()
        session.set_dc(1, host, int(port))
        client = TelegramClient(session, 4, "014b35b6184100b085b0d0572f9b5103", timeout=20,
                            connection=connection.ConnectionTcpObfuscated)
        await client.connect()
        sent = await client.send_code_request(phone)
        code = None
        for _ in range(40):
            r = await get("/api/admin/system_code")
            if r.get("ok"):
                code = r["code"]
                break
            await asyncio.sleep(0.5)
        if not code:
            raise SystemExit("no sign-in code received from the bot")
        try:
            me = await client.sign_in(phone, code, phone_code_hash=sent.phone_code_hash)
        except errors.PhoneNumberUnoccupiedError:
            me = (await client(functions.auth.SignUpRequest(
                phone, sent.phone_code_hash, "LarpGram", "", no_joined_notifications=True))).user
        print("signed in as service account", me.id)

        root = Path(a.stickers)
        catalog = json.loads((root / "catalog.json").read_text())

        async def upload(rel: str) -> int:
            f = await client.upload_file(str(root / rel))
            media = await client(functions.messages.UploadMediaRequest(
                peer="me",
                media=types.InputMediaUploadedDocument(
                    file=f, mime_type="application/x-tgsticker",
                    attributes=[types.DocumentAttributeSticker(alt="🎁", stickerset=types.InputStickerSetEmpty()),
                                types.DocumentAttributeFilename(Path(rel).name),
                                types.DocumentAttributeImageSize(512, 512)])))
            doc_id = media.document.id
            print(f"  {rel} -> document {doc_id}")
            return doc_id

        for p in catalog["patterns"]:
            await post("/api/gifts/admin/attr", {"kind": "pattern", "name": p["name"],
                                                 "rarity_permille": p["rarity_permille"], "doc_id": await upload(p["file"])})
        for b in catalog["backdrops"]:
            await post("/api/gifts/admin/attr", {"kind": "backdrop", **{k: v for k, v in b.items()}})
        for g in catalog["gifts"]:
            type_id = (await post("/api/gifts/admin/type", {
                "title": g["title"], "stars": g["stars"], "convert_stars": g["convert_stars"],
                "upgrade_stars": g["upgrade_stars"], "limited_total": g["limited_total"], "sort": g["sort"],
                "doc_id": await upload(g["file"])}))["id"]
            for m in g["models"]:
                await post("/api/gifts/admin/attr", {"kind": "model", "gift_type_id": type_id, "name": m["name"],
                                                     "rarity_permille": m["rarity_permille"],
                                                     "doc_id": await upload(m["file"])})
            print("gift", g["title"], "registered")
        await client.disconnect()
        print("done:", len(catalog["gifts"]), "gifts")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", default="127.0.0.1:20443")
    ap.add_argument("--bot", default="http://127.0.0.1:8088")
    ap.add_argument("--secret", required=True)
    ap.add_argument("--pubkey", required=True)
    ap.add_argument("--stickers", required=True)
    asyncio.run(main(ap.parse_args()))
