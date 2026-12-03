"""HTTP API used by the LarpGram server (auth codes, number checks, internal wallet).

All requests must carry header `X-Api-Secret: <API_SECRET>`.
"""
import hmac

from aiogram import Bot
from aiohttp import web

from .config import settings
from .db import Number, Session, User, add_tx
from .i18n import t
from . import gifts, market
from .db import GiftAttr, GiftType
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


SYSTEM_USER_ID = -1            # LarpGram service account (gift seeding etc.)
SYSTEM_PHONE = "9990000000"
_system_codes: dict[str, str] = {}


async def send_code(request: web.Request):
    data = await request.json()
    phone, code = digits(data.get("phone", "")), str(data.get("code", ""))
    n, u = await _owner(phone)
    if not n:
        return web.json_response({"ok": False, "error": "PHONE_NUMBER_UNOCCUPIED"}, status=404)
    if u.banned:
        return web.json_response({"ok": False, "error": "PHONE_NUMBER_BANNED"}, status=403)
    if u.id == SYSTEM_USER_ID:
        _system_codes[phone] = code
        return web.json_response({"ok": True, "owner_id": u.id})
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
        add_tx(s, u, data.get("kind") or "charge", stars=d_stars, ton_nano=d_ton, title=data.get("title"))
        await s.commit()
        return web.json_response({"ok": True, "stars": u.stars, "ton_nano": u.ton_nano})


# ----------------------------- gifts -----------------------------
def _gift_route(fn):
    async def wrapper(request: web.Request):
        try:
            data = await request.json() if request.can_read_body else {}
            return web.json_response({"ok": True, **(await fn(request, data))})
        except gifts.GiftError as e:
            return web.json_response({"ok": False, "error": e.code}, status=400)
    return wrapper


@_gift_route
async def gifts_catalog(request, _):
    return {"gifts": await gifts.catalog()}


@_gift_route
async def gifts_attrs(request, _):
    return {"attrs": await gifts.attrs(int(request.match_info["type_id"]))}


@_gift_route
async def gifts_send(request, d):
    return {"gift": await gifts.send(int(d["from_id"]), d["from_phone"], int(d["to_id"]), int(d["gift_type_id"]),
                                     d.get("message"), bool(d.get("name_hidden")), bool(d.get("include_upgrade")))}


@_gift_route
async def gifts_item(request, _):
    return {"gift": await gifts.get(int(request.match_info["gift_id"]))}


@_gift_route
async def gifts_slug(request, _):
    return {"gift": await gifts.get_by_slug(request.match_info["slug"])}


@_gift_route
async def gifts_list(request, _):
    q = request.query
    return await gifts.list_for(int(request.match_info["owner_id"]), int(q.get("viewer", 0)),
                                int(q.get("offset", 0)), min(int(q.get("limit", 50)), 100),
                                int(q.get("collection", 0)) or None,
                                {x for x in q.get("exclude", "").split(",") if x}, q.get("by_value") == "1")


@_gift_route
async def gifts_value(request, _):
    return await gifts.value_info(request.match_info["slug"])


@_gift_route
async def gift_collections(request, _):
    q = request.query
    return {"collections": await gifts.collections(int(request.match_info["owner_id"]), int(q.get("viewer", 0)))}


def _ids(v) -> list[int]:
    return [int(x) for x in v or []]


@_gift_route
async def gift_collection_create(request, d):
    return {"collection": await gifts.collection_create(int(d["owner_id"]), d.get("title", ""), _ids(d.get("gift_ids")))}


@_gift_route
async def gift_collection_update(request, d):
    return {"collection": await gifts.collection_update(int(d["owner_id"]), int(d["collection_id"]), d.get("title"),
                                                        _ids(d.get("delete")), _ids(d.get("add")), _ids(d.get("order")))}


@_gift_route
async def gift_collection_delete(request, d):
    await gifts.collection_delete(int(d["owner_id"]), int(d["collection_id"]))
    return {}


@_gift_route
async def gift_collections_reorder(request, d):
    await gifts.collections_reorder(int(d["owner_id"]), _ids(d.get("order")))
    return {}


@_gift_route
async def gifts_upgrade(request, d):
    return {"gift": await gifts.upgrade(int(d["owner_id"]), d["owner_phone"], int(d["gift_id"]))}


@_gift_route
async def gifts_transfer(request, d):
    return {"gift": await gifts.transfer(int(d["owner_id"]), int(d["gift_id"]), int(d["to_id"]))}


@_gift_route
async def gifts_convert(request, d):
    return await gifts.convert(int(d["owner_id"]), d["owner_phone"], int(d["gift_id"]))


@_gift_route
async def gifts_save(request, d):
    await gifts.set_saved(int(d["owner_id"]), int(d["gift_id"]), bool(d.get("unsave")))
    return {}


async def wallet_history(request: web.Request):
    q = request.query
    ids = [int(x) for x in q.get("ids", "").split(",") if x.isdigit()] or None
    try:
        r = await gifts.history(request.match_info["phone"], q.get("ton") == "1", q.get("dir", "all"),
                                int(q.get("offset", 0)), min(int(q.get("limit", 50)), 100), ids)
    except gifts.GiftError as e:
        return web.json_response({"ok": False, "error": str(e)}, status=400)
    return web.json_response({"ok": True, **r})


@_gift_route
async def gifts_pin(request, d):
    await gifts.set_pinned(int(d["owner_id"]), [int(x) for x in d.get("gift_ids") or []])
    return {}


@_gift_route
async def emoji_status_set(request, d):
    await gifts.set_emoji_status(int(d["user_id"]), d.get("document_id") or None, d.get("gift_id") or None,
                                 d.get("until") or None)
    return {}


@_gift_route
async def emoji_status_all(request, _):
    return {"statuses": await gifts.all_emoji_statuses()}


@_gift_route
async def gifts_collectibles(request, _):
    return {"collectibles": await gifts.collectibles_for(int(request.match_info["owner_id"]))}


@_gift_route
async def gifts_price(request, d):
    return {"gift": await gifts.set_price(int(d["owner_id"]), int(d["gift_id"]),
                                          d.get("stars") or None, d.get("ton_nano") or None)}


@_gift_route
async def gifts_resale(request, _):
    q = request.query
    ids = lambda k: [int(x) for x in q.get(k, "").split(",") if x.strip().lstrip("-").isdigit()]
    return await gifts.resale_list(int(request.match_info["type_id"]), q.get("sort", "date"),
                                   int(q.get("offset", 0)), min(int(q.get("limit", 50)), 100),
                                   ids("models"), ids("patterns"), ids("backdrops"), q.get("stars_only") == "1")


@_gift_route
async def gifts_buy_resale(request, d):
    return await gifts.buy_resale(int(d["buyer_id"]), d["buyer_phone"], int(d["gift_id"]), d["seller_phone"],
                                  bool(d.get("ton")), d.get("expected"), d.get("to_id") or None)


@_gift_route
async def gifts_admin_type(request, d):
    """Create a gift type (used by the seeding script)."""
    async with Session() as s:
        t = GiftType(title=d["title"], stars=int(d["stars"]), convert_stars=int(d.get("convert_stars", 0)),
                     upgrade_stars=int(d.get("upgrade_stars", 0)), doc_id=int(d["doc_id"]),
                     limited_total=d.get("limited_total"), sort=int(d.get("sort", 0)))
        s.add(t)
        await s.commit()
        return {"id": t.id}


@_gift_route
async def gifts_admin_attr(request, d):
    async with Session() as s:
        a = GiftAttr(kind=d["kind"], gift_type_id=d.get("gift_type_id"), name=d["name"],
                     rarity_permille=int(d["rarity_permille"]), doc_id=d.get("doc_id"),
                     center_color=d.get("center_color"), edge_color=d.get("edge_color"),
                     pattern_color=d.get("pattern_color"), text_color=d.get("text_color"))
        s.add(a)
        await s.commit()
        return {"id": a.id}


async def market_jobs(request: web.Request):
    return web.json_response({"ok": True, "jobs": await market.jobs()})


async def market_job_done(request: web.Request):
    d = await request.json()
    lot = await market.job_done(d.get("kind", ""), int(d["id"]), bool(d.get("ok")), d.get("error"))
    if lot:
        from .handlers.market import notify_job
        await notify_job(request.app["bot"], lot)
    return web.json_response({"ok": True})


async def ensure_system_number() -> str:
    """Create (once) the service account number used to upload gift stickers."""
    async with Session() as s:
        if not await s.get(User, SYSTEM_USER_ID):
            s.add(User(id=SYSTEM_USER_ID, first_name="LarpGram", lang="en", notify=False))
            await s.flush()
        if not await s.get(Number, SYSTEM_PHONE):
            s.add(Number(phone=SYSTEM_PHONE, owner_id=SYSTEM_USER_ID, kind="paid"))
        await s.commit()
    return SYSTEM_PHONE


def pop_system_code() -> str | None:
    return _system_codes.pop(SYSTEM_PHONE, None)


async def admin_system_number(request: web.Request):
    return web.json_response({"ok": True, "phone": await ensure_system_number()})


async def admin_system_code(request: web.Request):
    code = pop_system_code()
    return web.json_response({"ok": code is not None, "code": code})


def build_app(bot: Bot) -> web.Application:
    app = web.Application(middlewares=[auth])
    app["bot"] = bot
    app.router.add_get("/health", health)
    app.router.add_get("/api/phone/{phone}", phone_info)
    app.router.add_post("/api/send_code", send_code)
    app.router.add_post("/api/login_alert", login_alert)
    app.router.add_get("/api/wallet/{phone}", wallet)
    app.router.add_post("/api/wallet/charge", wallet_charge)
    app.router.add_get("/api/wallet/{phone}/history", wallet_history)
    app.router.add_get("/api/gifts/catalog", gifts_catalog)
    app.router.add_get("/api/gifts/attrs/{type_id}", gifts_attrs)
    app.router.add_post("/api/gifts/send", gifts_send)
    app.router.add_get("/api/gifts/item/{gift_id}", gifts_item)
    app.router.add_get("/api/gifts/slug/{slug}", gifts_slug)
    app.router.add_get("/api/gifts/value/{slug}", gifts_value)
    app.router.add_get("/api/gifts/user/{owner_id}", gifts_list)
    app.router.add_post("/api/gifts/upgrade", gifts_upgrade)
    app.router.add_post("/api/gifts/transfer", gifts_transfer)
    app.router.add_post("/api/gifts/convert", gifts_convert)
    app.router.add_post("/api/gifts/save", gifts_save)
    app.router.add_post("/api/gifts/pin", gifts_pin)
    app.router.add_get("/api/gifts/collections/{owner_id}", gift_collections)
    app.router.add_post("/api/gifts/collections/create", gift_collection_create)
    app.router.add_post("/api/gifts/collections/update", gift_collection_update)
    app.router.add_post("/api/gifts/collections/delete", gift_collection_delete)
    app.router.add_post("/api/gifts/collections/reorder", gift_collections_reorder)
    app.router.add_post("/api/gifts/price", gifts_price)
    app.router.add_get("/api/gifts/resale/{type_id}", gifts_resale)
    app.router.add_post("/api/gifts/buy_resale", gifts_buy_resale)
    app.router.add_get("/api/gifts/collectibles/{owner_id}", gifts_collectibles)
    app.router.add_post("/api/emoji_status", emoji_status_set)
    app.router.add_get("/api/emoji_status/all", emoji_status_all)
    app.router.add_get("/api/market/jobs", market_jobs)
    app.router.add_post("/api/market/job", market_job_done)
    app.router.add_post("/api/gifts/admin/type", gifts_admin_type)
    app.router.add_post("/api/gifts/admin/attr", gifts_admin_attr)
    app.router.add_post("/api/admin/system_number", admin_system_number)
    app.router.add_get("/api/admin/system_code", admin_system_code)
    return app
