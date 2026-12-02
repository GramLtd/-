"""TON payments: prefilled transfer link + verification through toncenter."""
import base64
import time

import aiohttp

from .config import settings

_rate_cache: tuple[float, float] = (0.0, 0.0)


async def ton_usd() -> float:
    global _rate_cache
    if time.time() - _rate_cache[1] < 600 and _rate_cache[0]:
        return _rate_cache[0]
    try:
        async with aiohttp.ClientSession() as s:
            async with s.get("https://tonapi.io/v2/rates?tokens=ton&currencies=usd", timeout=10) as r:
                data = await r.json()
                rate = float(data["rates"]["TON"]["prices"]["USD"])
                _rate_cache = (rate, time.time())
                return rate
    except Exception:
        return _rate_cache[0] or settings.ton_usd_fallback


async def stars_to_nanoton(stars: int) -> int:
    usd = stars * settings.star_usd
    return int(usd / await ton_usd() * 1e9)


def fmt_ton(nano: int) -> str:
    return f"{nano / 1e9:.3f}".rstrip("0").rstrip(".")


def transfer_link(nano: int, comment: str) -> str:
    return f"ton://transfer/{settings.ton_wallet}?amount={nano}&text={comment}"


def tonkeeper_link(nano: int, comment: str) -> str:
    return f"https://app.tonkeeper.com/transfer/{settings.ton_wallet}?amount={nano}&text={comment}"


def _decode_comment(msg: dict) -> str:
    if msg.get("message"):
        return msg["message"]
    body = (msg.get("msg_data") or {}).get("text")
    if body:
        try:
            return base64.b64decode(body).decode(errors="ignore")
        except Exception:
            return ""
    return ""


async def find_payment(comment: str, min_nano: int) -> str | None:
    """Return tx hash of an incoming transfer with this comment and enough value."""
    params = {"address": settings.ton_wallet, "limit": 50, "archival": "false"}
    headers = {"X-API-Key": settings.toncenter_api_key} if settings.toncenter_api_key else {}
    async with aiohttp.ClientSession() as s:
        async with s.get("https://toncenter.com/api/v2/getTransactions", params=params,
                         headers=headers, timeout=15) as r:
            data = await r.json()
    for tx in data.get("result", []):
        msg = tx.get("in_msg") or {}
        if _decode_comment(msg).strip() == comment and int(msg.get("value", 0)) >= min_nano:
            return tx["transaction_id"]["hash"]
    return None
