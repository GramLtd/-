"""LarpGram gift and NFT logic (internal assets only)."""
import random
import re
import time

from sqlalchemy import func, select

from .db import GiftAttr, GiftType, Number, Session, User, UserGift
from .numbers import digits


class GiftError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _type_dict(g: GiftType) -> dict:
    return {"id": g.id, "title": g.title, "stars": g.stars, "convert_stars": g.convert_stars,
            "upgrade_stars": g.upgrade_stars, "doc_id": g.doc_id, "limited_total": g.limited_total,
            "sold": g.sold, "upgraded": g.upgraded, "sold_out": bool(g.limited_total and g.sold >= g.limited_total)}


def _attr_dict(a: GiftAttr) -> dict:
    return {"id": a.id, "kind": a.kind, "name": a.name, "rarity_permille": a.rarity_permille, "doc_id": a.doc_id,
            "center_color": a.center_color, "edge_color": a.edge_color, "pattern_color": a.pattern_color,
            "text_color": a.text_color}


async def _gift_dict(s, g: UserGift) -> dict:
    t = await s.get(GiftType, g.gift_type_id)
    d = {"id": g.id, "type": _type_dict(t), "owner_id": g.owner_id, "from_id": g.from_id, "message": g.message,
         "name_hidden": g.name_hidden, "unsaved": g.unsaved, "converted": g.converted,
         "prepaid_upgrade": g.prepaid_upgrade, "date": g.date, "unique": None}
    if g.unique_num:
        d["unique"] = {"num": g.unique_num, "slug": g.slug, "upgraded_at": g.upgraded_at,
                       "total": t.upgraded, "title": t.title,
                       "model": _attr_dict(await s.get(GiftAttr, g.model_id)),
                       "pattern": _attr_dict(await s.get(GiftAttr, g.pattern_id)),
                       "backdrop": _attr_dict(await s.get(GiftAttr, g.backdrop_id))}
    return d


async def _wallet_user(s, phone: str) -> User:
    n = await s.get(Number, digits(phone))
    if not n:
        raise GiftError("PHONE_NOT_FOUND")
    return await s.get(User, n.owner_id, with_for_update=True)


async def catalog() -> list[dict]:
    async with Session() as s:
        rows = (await s.execute(select(GiftType).where(GiftType.enabled.is_(True))
                                .order_by(GiftType.sort, GiftType.id))).scalars()
        return [_type_dict(g) for g in rows]


async def attrs(gift_type_id: int) -> list[dict]:
    async with Session() as s:
        rows = (await s.execute(select(GiftAttr).where(
            (GiftAttr.gift_type_id == gift_type_id) | GiftAttr.gift_type_id.is_(None)))).scalars()
        return [_attr_dict(a) for a in rows]


async def send(from_id: int, from_phone: str, to_id: int, gift_type_id: int, message: str | None,
               name_hidden: bool, include_upgrade: bool) -> dict:
    async with Session() as s:
        t = await s.get(GiftType, gift_type_id, with_for_update=True)
        if not t or not t.enabled:
            raise GiftError("STARGIFT_INVALID")
        if t.limited_total and t.sold >= t.limited_total:
            raise GiftError("STARGIFT_USAGE_LIMITED")
        price = t.stars + (t.upgrade_stars if include_upgrade else 0)
        payer = await _wallet_user(s, from_phone)
        if payer.stars < price:
            raise GiftError("BALANCE_TOO_LOW")
        payer.stars -= price
        t.sold += 1
        g = UserGift(gift_type_id=t.id, owner_id=to_id, from_id=from_id, message=(message or None) and message[:255],
                     name_hidden=name_hidden, prepaid_upgrade=include_upgrade, date=int(time.time()))
        s.add(g)
        await s.commit()
        return await _gift_dict(s, g)


async def get(gift_id: int) -> dict:
    async with Session() as s:
        g = await s.get(UserGift, gift_id)
        if not g:
            raise GiftError("STARGIFT_NOT_FOUND")
        return await _gift_dict(s, g)


async def get_by_slug(slug: str) -> dict:
    async with Session() as s:
        g = (await s.execute(select(UserGift).where(UserGift.slug == slug))).scalar_one_or_none()
        if not g:
            raise GiftError("STARGIFT_SLUG_INVALID")
        return await _gift_dict(s, g)


async def list_for(owner_id: int, viewer_id: int, offset: int, limit: int) -> dict:
    async with Session() as s:
        q = select(UserGift).where(UserGift.owner_id == owner_id, UserGift.converted.is_(False))
        if viewer_id != owner_id:
            q = q.where(UserGift.unsaved.is_(False))
        total = await s.scalar(select(func.count()).select_from(q.subquery()))
        rows = (await s.execute(q.order_by(UserGift.id.desc()).offset(offset).limit(limit))).scalars().all()
        return {"count": total, "gifts": [await _gift_dict(s, g) for g in rows],
                "next_offset": offset + len(rows) if offset + len(rows) < total else None}


async def _own(s, gift_id: int, owner_id: int) -> UserGift:
    g = await s.get(UserGift, gift_id, with_for_update=True)
    if not g or g.converted:
        raise GiftError("STARGIFT_NOT_FOUND")
    if g.owner_id != owner_id:
        raise GiftError("STARGIFT_NOT_OWNER")
    return g


def _pick(rows: list[GiftAttr]) -> GiftAttr:
    return random.choices(rows, weights=[max(a.rarity_permille, 1) for a in rows])[0]


async def upgrade(owner_id: int, owner_phone: str, gift_id: int) -> dict:
    async with Session() as s:
        g = await _own(s, gift_id, owner_id)
        if g.unique_num:
            raise GiftError("STARGIFT_ALREADY_UPGRADED")
        t = await s.get(GiftType, g.gift_type_id, with_for_update=True)
        if not g.prepaid_upgrade:
            payer = await _wallet_user(s, owner_phone)
            if payer.stars < t.upgrade_stars:
                raise GiftError("BALANCE_TOO_LOW")
            payer.stars -= t.upgrade_stars
        rows = (await s.execute(select(GiftAttr).where(
            (GiftAttr.gift_type_id == t.id) | GiftAttr.gift_type_id.is_(None)))).scalars().all()
        by = {k: [a for a in rows if a.kind == k] for k in ("model", "pattern", "backdrop")}
        if not all(by.values()):
            raise GiftError("STARGIFT_UPGRADE_UNAVAILABLE")
        t.upgraded += 1
        g.unique_num = t.upgraded
        g.slug = f"{re.sub(r'[^A-Za-z0-9]', '', t.title) or 'Gift'}-{t.upgraded}"
        g.model_id, g.pattern_id, g.backdrop_id = (_pick(by["model"]).id, _pick(by["pattern"]).id,
                                                   _pick(by["backdrop"]).id)
        g.upgraded_at = int(time.time())
        await s.commit()
        return await _gift_dict(s, g)


async def transfer(owner_id: int, gift_id: int, to_id: int) -> dict:
    async with Session() as s:
        g = await _own(s, gift_id, owner_id)
        if not g.unique_num:
            raise GiftError("STARGIFT_NOT_UNIQUE")
        if to_id == owner_id:
            raise GiftError("PEER_ID_INVALID")
        g.from_id, g.owner_id, g.unsaved, g.date = owner_id, to_id, False, int(time.time())
        await s.commit()
        return await _gift_dict(s, g)


async def convert(owner_id: int, owner_phone: str, gift_id: int) -> dict:
    async with Session() as s:
        g = await _own(s, gift_id, owner_id)
        if g.unique_num:
            raise GiftError("STARGIFT_CONVERT_UNIQUE")
        t = await s.get(GiftType, g.gift_type_id)
        payer = await _wallet_user(s, owner_phone)
        payer.stars += t.convert_stars + (t.upgrade_stars if g.prepaid_upgrade else 0)
        g.converted = True
        await s.commit()
        return {"stars": payer.stars}


async def set_saved(owner_id: int, gift_id: int, unsave: bool) -> None:
    async with Session() as s:
        g = await _own(s, gift_id, owner_id)
        g.unsaved = unsave
        await s.commit()
