"""Upload sticker files (.tgs) to the LarpGram server as documents.

The bot logs in to the LarpGram server as the service account (+999 000 0000); its sign-in
code never leaves this process (see api.send_code). The session is kept in DATA_DIR.
"""
import asyncio
import logging
import socket
from pathlib import Path

from telethon import TelegramClient, connection, errors, functions, types
from telethon.crypto import rsa
from telethon.sessions import StringSession

from .api import ensure_system_number, pop_system_code
from .config import settings

log = logging.getLogger(__name__)
_lock = asyncio.Lock()
_client: TelegramClient | None = None
_key_loaded = False


class UploadError(Exception):
    pass


def _session_file() -> Path:
    return Path(settings.data_dir) / "service.session"


async def _connect() -> TelegramClient:
    global _client, _key_loaded
    if _client and _client.is_connected():
        return _client
    if not _key_loaded:
        try:
            rsa.add_key(Path(settings.server_pubkey_path).read_text(), old=False)
        except OSError as e:
            raise UploadError(f"server public key not found: {settings.server_pubkey_path}") from e
        _key_loaded = True
    host, port = settings.larpgram_server.rsplit(":", 1)
    f = _session_file()
    session = StringSession(f.read_text().strip() if f.exists() else None)
    if not f.exists():
        ip = (await asyncio.get_running_loop().getaddrinfo(host, None, family=socket.AF_INET))[0][4][0]
        session.set_dc(1, ip, int(port))
    client = TelegramClient(session, 4, "014b35b6184100b085b0d0572f9b5103", timeout=20,
                            connection=connection.ConnectionTcpObfuscated)
    await client.connect()
    if not await client.is_user_authorized():
        phone = "+" + await ensure_system_number()
        sent = await client.send_code_request(phone)
        code = None
        for _ in range(40):
            code = pop_system_code()
            if code:
                break
            await asyncio.sleep(0.5)
        if not code:
            raise UploadError("no sign-in code for the service account")
        try:
            await client.sign_in(phone, code, phone_code_hash=sent.phone_code_hash)
        except errors.PhoneNumberUnoccupiedError:
            await client(functions.auth.SignUpRequest(phone, sent.phone_code_hash, "LarpGram", ""))
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(client.session.save())
        f.chmod(0o600)
    _client = client
    return client


async def upload_tgs(data: bytes, filename: str = "gift.tgs") -> int:
    """Upload an animated sticker and return its document id on the LarpGram server."""
    if not data.startswith(b"\x1f\x8b"):
        raise UploadError("not a .tgs animated sticker")
    async with _lock:
        try:
            client = await _connect()
            f = await client.upload_file(data, file_name=filename)
            media = await client(functions.messages.UploadMediaRequest(
                peer="me",
                media=types.InputMediaUploadedDocument(
                    file=f, mime_type="application/x-tgsticker",
                    attributes=[types.DocumentAttributeSticker(alt="🎁", stickerset=types.InputStickerSetEmpty()),
                                types.DocumentAttributeFilename(filename),
                                types.DocumentAttributeImageSize(512, 512)])))
            return media.document.id
        except UploadError:
            raise
        except Exception as e:  # network / server errors
            log.exception("sticker upload failed")
            global _client
            _client = None
            raise UploadError(str(e) or type(e).__name__) from e
