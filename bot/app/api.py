"""HTTP API used by the LarpGram server (auth codes, number checks, internal wallet).

All requests must carry header `X-Api-Secret: <API_SECRET>`.
"""
import hmac

from aiogram import Bot
from aiohttp import web

from .config import settings
from .db import Number, Session, User
from .i18n import t
from .numbers import digits, fmt


@web.middleware
async def auth(request: web.Request, handler):
    if request.path == "/health":
        return await handler(request)
    if not hmac.compare_digest(request.headers.get("X-Api-Secret", ""), settings.api_secret):
        return web.json_response({"ok": False, "error": "unauthorized"}, status=401)
    return await handler(request)


async def _owner(phone: str):
    async with Session() as s:
        n = await s.get(Number, digits(phone))
        if not n or not n.active:
            return None, None
        return n, await s.get(User, n.owner_id)


async def health(_):
    return web.json_response({"ok": True})


async def phone_info(request: web.Request):
    n, u = await _owner(request.match_info["phone"])
    if not n:
        return web.json_response({"ok": True, "exists": False})
    return web.json_response({"ok": True, "exists": True, "owner_id": u.id, "banned": u.banned,
                              "allowed": not u.banned, "kind": n.kind})


async def send_code(request: web.Request):
    data = await request.json()
    phone, code = digits(data.get("phone", "")), str(data.get("code", ""))
    n, u = await _owner(phone)
    if not n:
        return web.json_response({"ok": False, "error": "PHONE_NUMBER_UNOCCUPIED"}, status=404)
    if u.banned:
        return web.json_response({"ok": False, "error": "PHONE_NUMBER_BANNED"}, status=403)
    bot: Bot = request.app["bot"]
    try:
        await bot.send_message(u.id, t(u.lang, "code", phone=fmt(phone), code=code))
    except Exception as e:
        return web.json_response({"ok": False, "error": f"DELIVERY_FAILED: {e}"}, status=502)
    return web.json_response({"ok": True, "owner_id": u.id})


async def login_alert(request: web.Request):
    data = await request.json()
    n, u = await _owner(data.get("phone", ""))
    if n and u.notify:
        try:
            await request.app["bot"].send_message(
                u.id, t(u.lang, "login_alert", phone=fmt(n.phone), device=data.get("device", "?")))
        except Exception:
            pass
    return web.json_response({"ok": True})


async def wallet(request: web.Request):
    n, u = await _owner(request.match_info["phone"])
    if not n:
        return web.json_response({"ok": False, "error": "not_found"}, status=404)
    return web.json_response({"ok": True, "stars": u.stars, "ton_nano": u.ton_nano})


async def wallet_charge(request: web.Request):
    """Atomically change balance: {"phone", "stars": -50, "ton_nano": 0}. Fails if it would go negative."""
    data = await request.json()
    d_stars, d_ton = int(data.get("stars", 0)), int(data.get("ton_nano", 0))
    async with Session() as s:
        n = await s.get(Number, digits(data.get("phone", "")))
        if not n:
            return web.json_response({"ok": False, "error": "not_found"}, status=404)
        u = await s.get(User, n.owner_id, with_for_update=True)
        if u.stars + d_stars < 0 or u.ton_nano + d_ton < 0:
            return web.json_response({"ok": False, "error": "BALANCE_TOO_LOW"}, status=402)
        u.stars += d_stars
        u.ton_nano += d_ton
        await s.commit()
        return web.json_response({"ok": True, "stars": u.stars, "ton_nano": u.ton_nano})


def build_app(bot: Bot) -> web.Application:
    app = web.Application(middlewares=[auth])
    app["bot"] = bot
    app.router.add_get("/health", health)
    app.router.add_get("/api/phone/{phone}", phone_info)
    app.router.add_post("/api/send_code", send_code)
    app.router.add_post("/api/login_alert", login_alert)
    app.router.add_get("/api/wallet/{phone}", wallet)
    app.router.add_post("/api/wallet/charge", wallet_charge)
    return app
