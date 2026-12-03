from aiogram.types import User as TgUser
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .config import settings
from .db import Number, Session, User, add_tx, get_setting
from .numbers import generate_free, is_pretty


async def get_or_create(tg: TgUser, ref: int | None = None) -> tuple[User, bool, User | None]:
    """Returns (user, created, referrer_rewarded)."""
    async with Session() as s:
        user = await s.get(User, tg.id)
        rewarded = None
        if user:
            user.username, user.first_name = tg.username, tg.first_name
            await s.commit()
            return user, False, None
        lang = "en" if (tg.language_code or "").startswith("en") else "ru"
        user = User(id=tg.id, username=tg.username, first_name=tg.first_name, lang=lang)
        if ref and ref != tg.id:
            referrer = await s.get(User, ref)
            if referrer and not referrer.banned:
                user.referrer_id = ref
                bonus = await get_setting(s, "referral_bonus", settings.referral_bonus)
                referrer.stars += bonus
                add_tx(s, referrer, "referral", stars=bonus)
                referrer.referrals += 1
                rewarded = referrer
        s.add(user)
        await s.commit()
        return user, True, rewarded


async def load(uid: int) -> User | None:
    async with Session() as s:
        return await s.get(User, uid)


async def free_number(uid: int) -> str:
    """Return the user's free +7 number, creating it if needed (one per user)."""
    async with Session() as s:
        res = await s.execute(select(Number).where(Number.owner_id == uid, Number.kind == "free"))
        n = res.scalar_one_or_none()
        if n:
            return n.phone
        for _ in range(5):
            phone = await generate_free(s, "7")
            s.add(Number(phone=phone, owner_id=uid, kind="free"))
            try:
                await s.commit()
                return phone
            except IntegrityError:
                await s.rollback()
        raise RuntimeError("could not allocate number")


async def price_for(phone: str) -> int:
    async with Session() as s:
        if is_pretty(phone):
            return await get_setting(s, "price_pretty", settings.price_pretty)
        return await get_setting(s, "price_regular", settings.price_regular)


async def grant_number(uid: int, phone: str, charge_stars: int = 0) -> str:
    """Give a paid number. Returns 'ok' | 'taken' | 'balance'."""
    async with Session() as s:
        if await s.get(Number, phone):
            return "taken"
        user = await s.get(User, uid)
        if charge_stars:
            if user.stars < charge_stars:
                return "balance"
            user.stars -= charge_stars
            add_tx(s, user, "number_buy", stars=-charge_stars, title=f"+{phone}")
        s.add(Number(phone=phone, owner_id=uid, kind="paid"))
        try:
            await s.commit()
        except IntegrityError:
            await s.rollback()
            return "taken"
        return "ok"


async def add_stars(uid: int, n: int, kind: str = "topup") -> None:
    async with Session() as s:
        user = await s.get(User, uid)
        user.stars += n
        add_tx(s, user, kind, stars=n)
        await s.commit()


async def add_ton(uid: int, nano: int) -> None:
    async with Session() as s:
        user = await s.get(User, uid)
        user.ton_nano += nano
        add_tx(s, user, "topup", ton_nano=nano)
        await s.commit()
