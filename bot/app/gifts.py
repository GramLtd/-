"""LarpGram gift and NFT logic (internal assets only)."""
import random
import re
import time
import zlib

from sqlalchemy import func, select

from .db import (EmojiStatus, GiftAttr, GiftCollection, GiftCollectionItem, GiftType, Number, Session, StarsTx, User,
                 UserGift, add_tx)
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
         "prepaid_upgrade": g.prepaid_upgrade, "date": g.date, "unique": None, "pinned": bool(g.pinned),
         "resell_stars": g.resell_stars if g.resell_since else None,
         "resell_ton": g.resell_ton if g.resell_since else None}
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


async def _resale_stats(s) -> dict[int, tuple[int, int | None]]:
    """gift type id -> (lots for sale, cheapest price in stars)"""
    rows = await s.execute(select(UserGift.gift_type_id, func.count(), func.min(UserGift.resell_stars))
                           .where(UserGift.resell_since.is_not(None)).group_by(UserGift.gift_type_id))
    return {t: (n, m) for t, n, m in rows}


async def catalog() -> list[dict]:
    async with Session() as s:
        stats = await _resale_stats(s)
        rows = (await s.execute(select(GiftType).where(GiftType.enabled.is_(True))
                                .order_by(GiftType.sort, GiftType.id))).scalars()
        out = []
        for g in rows:
            d = _type_dict(g)
            d["resale_count"], d["resale_min_stars"] = stats.get(g.id, (0, None))
            out.append(d)
        return out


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
        await s.flush()
        add_tx(s, payer, "gift_send", stars=-price, peer_id=to_id, gift_id=g.id)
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


async def list_for(owner_id: int, viewer_id: int, offset: int, limit: int, collection_id: int | None = None,
                   exclude: set[str] = frozenset(), by_value: bool = False) -> dict:
    """exclude: unsaved, saved, unique, unlimited, upgradable, unupgradable"""
    async with Session() as s:
        q = select(UserGift).where(UserGift.owner_id == owner_id, UserGift.converted.is_(False))
        if viewer_id != owner_id:
            q = q.where(UserGift.unsaved.is_(False))
        if "unsaved" in exclude:
            q = q.where(UserGift.unsaved.is_(False))
        if "saved" in exclude:
            q = q.where(UserGift.unsaved.is_(True))
        if "unique" in exclude:
            q = q.where(UserGift.unique_num.is_(None))
        if "unlimited" in exclude:
            q = q.where(UserGift.unique_num.is_not(None))
        if "upgradable" in exclude or "unupgradable" in exclude:
            can = (UserGift.unique_num.is_(None)) & UserGift.gift_type_id.in_(
                select(GiftType.id).where(GiftType.upgrade_stars > 0))
            q = q.where(~can if "upgradable" in exclude else can)
        order = (UserGift.pinned.is_(None), UserGift.pinned, UserGift.id.desc())
        if collection_id:
            q = q.join(GiftCollectionItem, (GiftCollectionItem.gift_id == UserGift.id)
                       & (GiftCollectionItem.collection_id == collection_id))
            order = (GiftCollectionItem.pos, UserGift.id.desc())
        elif by_value:
            q = q.join(GiftType, GiftType.id == UserGift.gift_type_id)
            order = (UserGift.unique_num.is_(None), GiftType.stars.desc(), UserGift.id.desc())
        total = await s.scalar(select(func.count()).select_from(q.subquery()))
        rows = (await s.execute(q.order_by(*order).offset(offset).limit(limit))).scalars().all()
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
            add_tx(s, payer, "gift_upgrade", stars=-t.upgrade_stars, peer_id=owner_id, gift_id=g.id)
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
        _change_owner(g, to_id)
        await _unwear(s, g.id)
        await s.commit()
        return await _gift_dict(s, g)


async def convert(owner_id: int, owner_phone: str, gift_id: int) -> dict:
    async with Session() as s:
        g = await _own(s, gift_id, owner_id)
        if g.unique_num:
            raise GiftError("STARGIFT_CONVERT_UNIQUE")
        t = await s.get(GiftType, g.gift_type_id)
        payer = await _wallet_user(s, owner_phone)
        got = t.convert_stars + (t.upgrade_stars if g.prepaid_upgrade else 0)
        payer.stars += got
        add_tx(s, payer, "gift_convert", stars=got, peer_id=g.from_id, gift_id=g.id)
        g.converted = True
        await s.commit()
        return {"stars": payer.stars}


async def set_saved(owner_id: int, gift_id: int, unsave: bool) -> None:
    async with Session() as s:
        g = await _own(s, gift_id, owner_id)
        g.unsaved = unsave
        if unsave:
            g.pinned = None
        await s.commit()


PIN_LIMIT = 6


async def set_pinned(owner_id: int, gift_ids: list[int]) -> None:
    """Replace the owner's pinned gifts with gift_ids, in that order."""
    if len(gift_ids) > PIN_LIMIT:
        raise GiftError("STARGIFT_PINS_TOO_MUCH")
    async with Session() as s:
        chosen = [await _own(s, gid, owner_id) for gid in gift_ids]
        for g in (await s.execute(select(UserGift).where(UserGift.owner_id == owner_id,
                                                          UserGift.pinned.is_not(None)))).scalars():
            g.pinned = None
        for i, g in enumerate(chosen, 1):
            g.pinned, g.unsaved = i, False
        await s.commit()


def _change_owner(g: UserGift, to_id: int) -> None:
    g.from_id, g.owner_id, g.unsaved, g.date = g.owner_id, to_id, False, int(time.time())
    g.resell_stars = g.resell_ton = g.resell_since = None
    g.pinned = None


async def _unwear(s, gift_id: int) -> None:
    for st in (await s.execute(select(EmojiStatus).where(EmojiStatus.gift_id == gift_id))).scalars():
        await s.delete(st)


# ------------------------------------------------------------ emoji status (wearing NFTs)

async def _collectible_dict(s, g: UserGift) -> dict:
    t = await s.get(GiftType, g.gift_type_id)
    model, pattern, backdrop = (await s.get(GiftAttr, g.model_id), await s.get(GiftAttr, g.pattern_id),
                                await s.get(GiftAttr, g.backdrop_id))
    return {"id": g.id, "doc_id": model.doc_id, "title": f"{t.title} #{g.unique_num}", "slug": g.slug,
            "pattern_doc_id": pattern.doc_id, "center_color": backdrop.center_color,
            "edge_color": backdrop.edge_color, "pattern_color": backdrop.pattern_color,
            "text_color": backdrop.text_color}


async def set_emoji_status(user_id: int, document_id: int | None, gift_id: int | None, until: int | None) -> None:
    async with Session() as s:
        st = await s.get(EmojiStatus, user_id)
        if not document_id and not gift_id:
            if st:
                await s.delete(st)
            await s.commit()
            return
        if gift_id:
            g = await s.get(UserGift, gift_id)
            if not g or g.owner_id != user_id or not g.unique_num:
                raise GiftError("STARGIFT_NOT_OWNER")
        if not st:
            st = EmojiStatus(user_id=user_id)
            s.add(st)
        st.document_id, st.gift_id, st.until = (None if gift_id else document_id), gift_id, until or None
        await s.commit()


async def all_emoji_statuses() -> list[dict]:
    now = int(time.time())
    async with Session() as s:
        out = []
        for st in (await s.execute(select(EmojiStatus))).scalars().all():
            if st.until and st.until < now:
                continue
            d = {"user_id": st.user_id, "until": st.until}
            if st.gift_id:
                g = await s.get(UserGift, st.gift_id)
                if not g or g.owner_id != st.user_id or not g.unique_num:
                    continue
                d["collectible"] = await _collectible_dict(s, g)
            else:
                d["document_id"] = st.document_id
            out.append(d)
        return out


async def collectibles_for(user_id: int) -> list[dict]:
    async with Session() as s:
        rows = (await s.execute(select(UserGift).where(UserGift.owner_id == user_id, UserGift.unique_num.is_not(None),
                                                       UserGift.converted.is_(False))
                                .order_by(UserGift.id.desc()))).scalars().all()
        return [await _collectible_dict(s, g) for g in rows]


# ------------------------------------------------------------ internal NFT market

async def set_price(owner_id: int, gift_id: int, stars: int | None, ton_nano: int | None) -> dict:
    """Put an NFT up for sale (stars and/or TON) or take it off sale (both None)."""
    async with Session() as s:
        g = await _own(s, gift_id, owner_id)
        if not g.unique_num:
            raise GiftError("STARGIFT_NOT_UNIQUE")
        if stars is not None and stars < 1 or ton_nano is not None and ton_nano < 1:
            raise GiftError("STARGIFT_RESELL_TOO_CHEAP")
        g.resell_stars, g.resell_ton = stars, ton_nano
        g.resell_since = int(time.time()) if (stars or ton_nano) else None
        await s.commit()
        return await _gift_dict(s, g)


async def resale_list(gift_type_id: int, sort: str, offset: int, limit: int, models: list[int],
                      patterns: list[int], backdrops: list[int], stars_only: bool = False) -> dict:
    """NFTs of one collection that are for sale. sort: date | price | num.
    Filters: models / patterns by sticker document id, backdrops by attribute id."""
    async with Session() as s:
        attrs = (await s.execute(select(GiftAttr).where(
            (GiftAttr.gift_type_id == gift_type_id) | GiftAttr.gift_type_id.is_(None)))).scalars().all()
        doc_to_attr = {(a.kind, a.doc_id): a.id for a in attrs if a.doc_id}
        q = select(UserGift).where(UserGift.gift_type_id == gift_type_id, UserGift.resell_since.is_not(None))
        if stars_only:
            q = q.where(UserGift.resell_stars.is_not(None))
        if models:
            q = q.where(UserGift.model_id.in_([doc_to_attr.get(("model", d), -1) for d in models]))
        if patterns:
            q = q.where(UserGift.pattern_id.in_([doc_to_attr.get(("pattern", d), -1) for d in patterns]))
        if backdrops:
            q = q.where(UserGift.backdrop_id.in_(backdrops))
        total = await s.scalar(select(func.count()).select_from(q.subquery()))
        order = {"price": (UserGift.resell_stars.asc().nulls_last(), UserGift.id),
                 "num": (UserGift.unique_num.asc(),)}.get(sort, (UserGift.resell_since.desc(), UserGift.id.desc()))
        rows = (await s.execute(q.order_by(*order).offset(offset).limit(limit))).scalars().all()
        # how many lots carry each attribute (shown next to the filters)
        by_id = {a.id: a for a in attrs}
        counts: dict[int, int] = {}
        for row in (await s.execute(select(UserGift.model_id, UserGift.pattern_id, UserGift.backdrop_id)
                                    .where(UserGift.gift_type_id == gift_type_id,
                                           UserGift.resell_since.is_not(None)))).all():
            for aid in row:
                counts[aid] = counts.get(aid, 0) + 1
        counters = [{"kind": by_id[aid].kind, "doc_id": by_id[aid].doc_id, "attr_id": aid, "count": n}
                    for aid, n in counts.items() if aid in by_id]
        return {"count": total, "gifts": [await _gift_dict(s, g) for g in rows],
                "next_offset": offset + len(rows) if offset + len(rows) < total else None,
                "counters": counters}


async def buy_resale(buyer_id: int, buyer_phone: str, gift_id: int, seller_phone: str, ton: bool,
                     expected: int | None, to_id: int | None = None) -> dict:
    """Buy an NFT from the market. The buyer pays the seller's asking price (stars or TON);
    the NFT goes to to_id (the buyer, or a user the buyer gifts it to)."""
    async with Session() as s:
        g = await s.get(UserGift, gift_id, with_for_update=True)
        if not g or not g.resell_since:
            raise GiftError("STARGIFT_NOT_FOR_SALE")
        price = g.resell_ton if ton else g.resell_stars
        if not price:
            raise GiftError("STARGIFT_NOT_FOR_SALE")
        if expected is not None and expected != price:
            raise GiftError("STARGIFT_RESELL_PRICE_CHANGED")
        if g.owner_id == buyer_id:
            raise GiftError("STARGIFT_OWNER_INVALID")
        buyer = await _wallet_user(s, buyer_phone)
        seller = await _wallet_user(s, seller_phone)
        if ton:
            if buyer.ton_nano < price:
                raise GiftError("BALANCE_TOO_LOW")
            buyer.ton_nano -= price
            seller.ton_nano += price
        else:
            if buyer.stars < price:
                raise GiftError("BALANCE_TOO_LOW")
            buyer.stars -= price
            seller.stars += price
        seller_id = g.owner_id
        d_stars, d_ton = (0, price) if ton else (price, 0)
        add_tx(s, buyer, "resale_buy", stars=-d_stars, ton_nano=-d_ton, peer_id=seller_id, gift_id=g.id)
        add_tx(s, seller, "resale_sell", stars=d_stars, ton_nano=d_ton, peer_id=buyer_id, gift_id=g.id)
        _change_owner(g, to_id or buyer_id)
        g.from_id = buyer_id if to_id and to_id != buyer_id else seller_id
        await _unwear(s, g.id)
        await s.commit()
        return {"gift": await _gift_dict(s, g), "seller_id": seller_id, "price": price, "ton": ton}


# ------------------------------------------------------------ wallet history

async def history(phone: str, ton: bool, direction: str, offset: int, limit: int, ids: list[int] | None = None) -> dict:
    """Stars (or TON) history of the wallet that owns phone, newest first. direction: all | in | out."""
    async with Session() as s:
        n = await s.get(Number, digits(phone))
        if not n:
            raise GiftError("PHONE_NOT_FOUND")
        u = await s.get(User, n.owner_id)
        col = StarsTx.ton_nano if ton else StarsTx.stars
        q = select(StarsTx).where(StarsTx.user_id == u.id, col != 0)
        if ids is not None:
            q = q.where(StarsTx.id.in_(ids))
        if direction == "in":
            q = q.where(col > 0)
        elif direction == "out":
            q = q.where(col < 0)
        rows = (await s.execute(q.order_by(StarsTx.id.desc()).offset(offset).limit(limit + 1))).scalars().all()
        more = len(rows) > limit
        items = []
        for r in rows[:limit]:
            g = await s.get(UserGift, r.gift_id) if r.gift_id else None
            items.append({"id": r.id, "amount": r.ton_nano if ton else r.stars, "kind": r.kind, "title": r.title,
                          "peer_id": r.peer_id, "date": r.date,
                          "gift": await _gift_dict(s, g) if g and not g.converted else None})
        return {"balance": u.ton_nano if ton else u.stars, "items": items,
                "next_offset": offset + limit if more else None}


# ------------------------------------------------------------ gift collections (profile Gifts tab)

COLLECTIONS_LIMIT = 30


async def _items(s, c: GiftCollection) -> list[UserGift]:
    """Gifts of the collection the owner still has, in order."""
    rows = await s.execute(select(UserGift).join(GiftCollectionItem, GiftCollectionItem.gift_id == UserGift.id)
                           .where(GiftCollectionItem.collection_id == c.id, UserGift.owner_id == c.owner_id,
                                  UserGift.converted.is_(False))
                           .order_by(GiftCollectionItem.pos, UserGift.id.desc()))
    return list(rows.scalars())


async def _collection_dict(s, c: GiftCollection, viewer_id: int) -> dict:
    items = [g for g in await _items(s, c) if viewer_id == c.owner_id or not g.unsaved]
    icon = None
    if items:
        g = items[0]
        icon = (await s.get(GiftAttr, g.model_id)).doc_id if g.unique_num else (await s.get(GiftType, g.gift_type_id)).doc_id
    return {"id": c.id, "title": c.title, "count": len(items), "icon_doc": icon,
            "hash": zlib.crc32(f"{c.title}|{[g.id for g in items]}".encode())}


async def collections(owner_id: int, viewer_id: int) -> list[dict]:
    async with Session() as s:
        rows = (await s.execute(select(GiftCollection).where(GiftCollection.owner_id == owner_id)
                                .order_by(GiftCollection.sort, GiftCollection.id))).scalars().all()
        return [await _collection_dict(s, c, viewer_id) for c in rows]


async def _own_collection(s, owner_id: int, cid: int) -> GiftCollection:
    c = await s.get(GiftCollection, cid, with_for_update=True)
    if not c or c.owner_id != owner_id:
        raise GiftError("COLLECTION_INVALID")
    return c


async def _add_items(s, c: GiftCollection, gift_ids: list[int]) -> None:
    have = {i.gift_id: i for i in (await s.execute(select(GiftCollectionItem).where(
        GiftCollectionItem.collection_id == c.id))).scalars()}
    pos = max((i.pos for i in have.values()), default=0)
    for gid in gift_ids:
        await _own(s, gid, c.owner_id)
        if gid not in have:
            pos += 1
            s.add(GiftCollectionItem(collection_id=c.id, gift_id=gid, pos=pos))


async def collection_create(owner_id: int, title: str, gift_ids: list[int]) -> dict:
    title = (title or "").strip()[:64]
    if not title:
        raise GiftError("COLLECTION_TITLE_EMPTY")
    async with Session() as s:
        n = await s.scalar(select(func.count()).where(GiftCollection.owner_id == owner_id))
        if n >= COLLECTIONS_LIMIT:
            raise GiftError("COLLECTIONS_TOO_MANY")
        c = GiftCollection(owner_id=owner_id, title=title, sort=n + 1)
        s.add(c)
        await s.flush()
        await _add_items(s, c, gift_ids)
        await s.commit()
        return await _collection_dict(s, c, owner_id)


async def collection_update(owner_id: int, cid: int, title: str | None, delete_ids: list[int], add_ids: list[int],
                            order_ids: list[int]) -> dict:
    async with Session() as s:
        c = await _own_collection(s, owner_id, cid)
        if title is not None:
            if not title.strip():
                raise GiftError("COLLECTION_TITLE_EMPTY")
            c.title = title.strip()[:64]
        if delete_ids:
            for i in (await s.execute(select(GiftCollectionItem).where(
                    GiftCollectionItem.collection_id == c.id, GiftCollectionItem.gift_id.in_(delete_ids)))).scalars():
                await s.delete(i)
        if add_ids:
            await _add_items(s, c, add_ids)
        if order_ids:
            await s.flush()
            items = {i.gift_id: i for i in (await s.execute(select(GiftCollectionItem).where(
                GiftCollectionItem.collection_id == c.id))).scalars()}
            for p, gid in enumerate(order_ids, 1):
                if gid in items:
                    items[gid].pos = p
        await s.commit()
        return await _collection_dict(s, c, owner_id)


async def collection_delete(owner_id: int, cid: int) -> None:
    async with Session() as s:
        c = await _own_collection(s, owner_id, cid)
        for i in (await s.execute(select(GiftCollectionItem).where(GiftCollectionItem.collection_id == c.id))).scalars():
            await s.delete(i)
        await s.delete(c)
        await s.commit()


async def collections_reorder(owner_id: int, order: list[int]) -> None:
    async with Session() as s:
        rows = {c.id: c for c in (await s.execute(select(GiftCollection).where(
            GiftCollection.owner_id == owner_id))).scalars()}
        for p, cid in enumerate(order, 1):
            if cid in rows:
                rows[cid].sort = p
        await s.commit()


async def value_info(slug: str) -> dict:
    """Prices of an NFT for the "value" sheet: first sale, last resale, market floor and average."""
    async with Session() as s:
        g = (await s.execute(select(UserGift).where(UserGift.slug == slug))).scalar_one_or_none()
        if not g:
            raise GiftError("STARGIFT_SLUG_INVALID")
        t = await s.get(GiftType, g.gift_type_id)
        last = (await s.execute(select(StarsTx).where(StarsTx.gift_id == g.id, StarsTx.kind == "resale_sell",
                                                      StarsTx.stars > 0)
                                .order_by(StarsTx.id.desc()).limit(1))).scalar_one_or_none()
        type_gifts = select(UserGift.id).where(UserGift.gift_type_id == t.id)
        avg = await s.scalar(select(func.avg(StarsTx.stars)).where(
            StarsTx.kind == "resale_sell", StarsTx.stars > 0, StarsTx.gift_id.in_(type_gifts)))
        row = (await s.execute(select(func.min(UserGift.resell_stars), func.count()).where(
            UserGift.gift_type_id == t.id, UserGift.resell_since.is_not(None),
            UserGift.resell_stars.is_not(None)))).one()
        floor, listed = row[0], row[1]
        initial = t.stars + t.upgrade_stars
        value = last.stars if last else (int(avg) if avg else (floor or initial))
        return {"initial_date": g.upgraded_at or g.date, "initial_stars": initial,
                "last_date": last.date if last else None, "last_price": last.stars if last else None,
                "floor": floor, "average": int(avg) if avg else None, "listed": listed,
                "value": value, "value_is_average": not last and bool(avg)}
