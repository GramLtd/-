"""Internal LarpGram market for numbers and @usernames. Prices are in internal stars.

Numbers live in the bot DB, so a number sale is done here (the seller's sessions on the
account are then closed by the server, see ServerJob "logout"). Usernames live on the
LarpGram server: the server verifies a username lot before it goes on sale and moves the
username to the buyer's account after payment (see /api/market/jobs).
"""
import re
import time

from sqlalchemy import select

from .db import MarketLot, Number, ServerJob, Session, User, add_tx

USERNAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{3,31}$")
MAX_STARS = 10_000_000


class MarketError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def norm_username(text: str) -> str | None:
    u = text.strip().lstrip("@").split("/")[-1]
    return u if USERNAME_RE.match(u) else None


async def _active_lot(s, kind: str, item: str):
    return await s.scalar(select(MarketLot).where(
        MarketLot.kind == kind, MarketLot.item.ilike(item),
        MarketLot.status.in_(("checking", "active", "transferring"))))


async def list_number(seller_id: int, phone: str, stars: int) -> MarketLot:
    if not 1 <= stars <= MAX_STARS:
        raise MarketError("bad_price")
    async with Session() as s:
        n = await s.get(Number, phone)
        if not n or n.owner_id != seller_id or not n.active:
            raise MarketError("not_owner")
        if await _active_lot(s, "number", phone):
            raise MarketError("already_listed")
        lot = MarketLot(kind="number", item=phone, seller_id=seller_id, stars=stars, status="active",
                        created_at=int(time.time()))
        s.add(lot)
        await s.commit()
        return lot


async def list_username(seller_id: int, account_phone: str, username: str, stars: int) -> MarketLot:
    if not 1 <= stars <= MAX_STARS:
        raise MarketError("bad_price")
    async with Session() as s:
        n = await s.get(Number, account_phone)
        if not n or n.owner_id != seller_id:
            raise MarketError("not_owner")
        if await _active_lot(s, "username", username):
            raise MarketError("already_listed")
        lot = MarketLot(kind="username", item=username, seller_id=seller_id, seller_phone=account_phone,
                        stars=stars, status="checking", created_at=int(time.time()))
        s.add(lot)
        await s.commit()
        return lot


async def lots(kind: str, offset: int, limit: int) -> tuple[list[MarketLot], int]:
    async with Session() as s:
        q = select(MarketLot).where(MarketLot.kind == kind, MarketLot.status == "active")
        rows = (await s.execute(q.order_by(MarketLot.stars, MarketLot.id).offset(offset).limit(limit + 1))).scalars().all()
        return list(rows[:limit]), len(rows) > limit


async def my_lots(seller_id: int) -> list[MarketLot]:
    async with Session() as s:
        return list((await s.execute(select(MarketLot).where(
            MarketLot.seller_id == seller_id, MarketLot.status.in_(("checking", "active", "transferring")))
            .order_by(MarketLot.id.desc()))).scalars().all())


async def get(lot_id: int) -> MarketLot | None:
    async with Session() as s:
        return await s.get(MarketLot, lot_id)


async def cancel(seller_id: int, lot_id: int) -> None:
    async with Session() as s:
        lot = await s.get(MarketLot, lot_id, with_for_update=True)
        if not lot or lot.seller_id != seller_id or lot.status not in ("checking", "active"):
            raise MarketError("not_found")
        lot.status, lot.updated_at = "cancelled", int(time.time())
        await s.commit()


async def buy(buyer_id: int, lot_id: int, buyer_phone: str | None = None) -> MarketLot:
    """Number: done at once. Username: the buyer's stars are held and the server moves the
    username to the account `buyer_phone`; finish_transfer() completes or refunds."""
    async with Session() as s:
        lot = await s.get(MarketLot, lot_id, with_for_update=True)
        if not lot or lot.status != "active":
            raise MarketError("not_found")
        if lot.seller_id == buyer_id:
            raise MarketError("own_lot")
        buyer = await s.get(User, buyer_id, with_for_update=True)
        if buyer.stars < lot.stars:
            raise MarketError("no_balance")
        now = int(time.time())
        if lot.kind == "number":
            n = await s.get(Number, lot.item, with_for_update=True)
            if not n or n.owner_id != lot.seller_id:
                lot.status = "cancelled"
                await s.commit()
                raise MarketError("not_found")
            seller = await s.get(User, lot.seller_id, with_for_update=True)
            buyer.stars -= lot.stars
            seller.stars += lot.stars
            add_tx(s, buyer, "market_buy", stars=-lot.stars, title=f"+{lot.item}")
            add_tx(s, seller, "market_sell", stars=lot.stars, title=f"+{lot.item}")
            n.owner_id, n.active = buyer_id, True
            lot.status, lot.buyer_id, lot.updated_at = "sold", buyer_id, now
            # the old owner must not keep a signed-in session on the account
            s.add(ServerJob(kind="logout", phone=lot.item, created_at=now))
        else:
            n = await s.get(Number, buyer_phone or "")
            if not n or n.owner_id != buyer_id:
                raise MarketError("not_owner")
            buyer.stars -= lot.stars   # held until the server confirms the transfer
            add_tx(s, buyer, "market_buy", stars=-lot.stars, title=f"@{lot.item}")
            lot.status, lot.buyer_id, lot.buyer_phone, lot.updated_at = "transferring", buyer_id, buyer_phone, now
        await s.commit()
        return lot


# ------------------------------------------------------------ server side

async def jobs() -> list[dict]:
    async with Session() as s:
        out = []
        for lot in (await s.execute(select(MarketLot).where(
                MarketLot.status.in_(("checking", "transferring"))).order_by(MarketLot.id))).scalars():
            out.append({"id": lot.id, "kind": "check" if lot.status == "checking" else "transfer",
                        "username": lot.item, "seller_phone": lot.seller_phone, "buyer_phone": lot.buyer_phone})
        for j in (await s.execute(select(ServerJob).where(ServerJob.done.is_(False)).order_by(ServerJob.id))).scalars():
            out.append({"id": j.id, "kind": j.kind, "phone": j.phone})
        return out


async def job_done(kind: str, job_id: int, ok: bool, error: str | None) -> MarketLot | None:
    """Returns the lot whose state changed (for notifications)."""
    async with Session() as s:
        if kind not in ("check", "transfer"):
            j = await s.get(ServerJob, job_id)
            if j:
                j.done = True
                await s.commit()
            return None
        lot = await s.get(MarketLot, job_id, with_for_update=True)
        if not lot:
            return None
        now = int(time.time())
        if kind == "check" and lot.status == "checking":
            lot.status, lot.error = ("active", None) if ok else ("rejected", error)
        elif kind == "transfer" and lot.status == "transferring":
            buyer = await s.get(User, lot.buyer_id, with_for_update=True)
            if ok:
                seller = await s.get(User, lot.seller_id, with_for_update=True)
                seller.stars += lot.stars
                add_tx(s, seller, "market_sell", stars=lot.stars, title=f"@{lot.item}")
                lot.status = "sold"
            else:
                buyer.stars += lot.stars   # refund
                add_tx(s, buyer, "market_refund", stars=lot.stars, title=f"@{lot.item}")
                # the seller no longer holds the username: take the lot down; otherwise back on sale
                lot.status = "cancelled" if error == "NOT_OWNER" else "active"
                lot.error = error
        else:
            return None
        lot.updated_at = now
        await s.commit()
        return lot
