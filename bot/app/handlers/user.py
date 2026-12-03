import random
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from aiogram import Bot, F, Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton as B, Message

from .. import keyboards as K
from ..config import settings
from ..db import Session, User, add_tx, get_setting
from ..i18n import t
from ..numbers import fmt, user_numbers
from ..services import free_number, get_or_create, load
from ..ton import fmt_ton

router = Router()


class Custom(StatesGroup):
    number = State()


async def show(target: Message | CallbackQuery, text: str, markup=None):
    if isinstance(target, CallbackQuery):
        try:
            await target.message.edit_text(text, reply_markup=markup, disable_web_page_preview=True)
        except Exception:
            await target.message.answer(text, reply_markup=markup, disable_web_page_preview=True)
        await target.answer()
    else:
        await target.answer(text, reply_markup=markup, disable_web_page_preview=True)


async def home(target, user: User):
    phone = await free_number(user.id)
    name = f"@{user.username}" if user.username else (user.first_name or "друг")
    await show(target, t(user.lang, "start", name=name, phone=fmt(phone)), K.main(user.lang, user.id))


@router.message(CommandStart())
async def cmd_start(m: Message, command: CommandObject, bot: Bot, state: FSMContext):
    await state.clear()
    ref = None
    if command.args and command.args.startswith("ref_"):
        try:
            ref = int(command.args[4:])
        except ValueError:
            pass
    user, created, referrer = await get_or_create(m.from_user, ref)
    if user.banned:
        return await m.answer(t(user.lang, "banned"))
    if referrer and referrer.notify:
        async with Session() as s:
            bonus = await get_setting(s, "referral_bonus", settings.referral_bonus)
        try:
            await bot.send_message(referrer.id, t(referrer.lang, "ref_new", n=bonus))
        except Exception:
            pass
    await home(m, user)


@router.callback_query(F.data.in_({"home", "get"}))
async def cb_home(c: CallbackQuery, user: User):
    await home(c, user)


@router.callback_query(F.data == "my")
async def cb_my(c: CallbackQuery, user: User):
    async with Session() as s:
        nums = await user_numbers(s, user.id)
    lines = [f"{'🆓' if n.kind == 'free' else '💎'} <code>{fmt(n.phone)}</code>" for n in nums]
    text = t(user.lang, "my", list="\n".join(lines) or t(user.lang, "my_empty"))
    L = user.lang
    await show(c, text, K.kb([
        [B(text=t(L, "btn_buy_new"), callback_data="shop"),
         B(text="🏪 " + ("Продать" if L != "en" else "Sell"), callback_data="mkt:sn")],
        [B(text=t(L, "btn_how"), callback_data="how")],
        [B(text=t(L, "btn_refresh"), callback_data="my")],
        K.back(L),
    ]))


@router.callback_query(F.data == "how")
async def cb_how(c: CallbackQuery, user: User):
    await show(c, t(user.lang, "how_code"), K.kb([K.back(user.lang, "my")]))


@router.callback_query(F.data == "profile")
async def cb_profile(c: CallbackQuery, user: User):
    async with Session() as s:
        count = len(await user_numbers(s, user.id))
    L = user.lang
    await show(c, t(L, "profile", id=user.id, count=count, stars=user.stars,
                    ton=fmt_ton(user.ton_nano), refs=user.referrals), K.kb([
        [B(text=t(L, "btn_topup"), callback_data="topup")],
        [B(text=t(L, "topup_ton"), callback_data="topupton")],
        [B(text=t(L, "btn_my"), callback_data="my")],
        K.back(L),
    ]))


@router.callback_query(F.data == "bonus")
async def cb_bonus(c: CallbackQuery, user: User):
    async with Session() as s:
        daily = await get_setting(s, "daily_bonus", settings.daily_bonus)
    L = user.lang
    await show(c, t(L, "bonus", stars=user.stars, refs=user.referrals, daily=daily, cost=settings.roulette_cost),
               K.kb([
                   [B(text=t(L, "btn_daily"), callback_data="daily")],
                   [B(text=t(L, "btn_roulette"), callback_data="spin"), B(text=t(L, "btn_refs"), callback_data="refs")],
                   K.back(L),
               ]))


@router.callback_query(F.data == "daily")
async def cb_daily(c: CallbackQuery, user: User):
    now = datetime.now(timezone.utc)
    async with Session() as s:
        u = await s.get(User, user.id)
        last = u.last_daily.replace(tzinfo=timezone.utc) if u.last_daily and u.last_daily.tzinfo is None else u.last_daily
        if last and now - last < timedelta(hours=24):
            left = timedelta(hours=24) - (now - last)
            h, rem = divmod(int(left.total_seconds()), 3600)
            return await c.answer(t(u.lang, "daily_wait", h=h, m=rem // 60), show_alert=True)
        daily = await get_setting(s, "daily_bonus", settings.daily_bonus)
        u.stars += daily
        add_tx(s, u, "daily", stars=daily)
        u.last_daily = now
        await s.commit()
    await c.answer(t(user.lang, "daily_ok", n=daily), show_alert=True)
    user.stars += daily
    await cb_bonus(c, user)


# Expected value ~ 8.3 for a 10-star spin: a small house edge.
PRIZES = [(0, 40), (5, 25), (10, 15), (20, 12), (50, 6), (100, 2)]


@router.callback_query(F.data == "spin")
async def cb_spin(c: CallbackQuery, user: User):
    cost = settings.roulette_cost
    async with Session() as s:
        u = await s.get(User, user.id)
        if u.stars < cost:
            return await c.answer(t(u.lang, "no_balance"), show_alert=True)
        prize = random.choices([p for p, _ in PRIZES], weights=[w for _, w in PRIZES])[0]
        u.stars += prize - cost
        add_tx(s, u, "roulette", stars=prize - cost)
        await s.commit()
        user.stars = u.stars
    await c.answer(t(user.lang, "roulette_res", prize=prize) if prize else t(user.lang, "roulette_lose"),
                   show_alert=True)
    await cb_bonus(c, user)


@router.callback_query(F.data == "refs")
async def cb_refs(c: CallbackQuery, user: User, bot: Bot):
    me = await bot.me()
    link = f"https://t.me/{me.username}?start=ref_{user.id}"
    async with Session() as s:
        bonus = await get_setting(s, "referral_bonus", settings.referral_bonus)
    L = user.lang
    share = f"https://t.me/share/url?url={quote(link)}&text={quote(t(L, 'share_text'))}"
    await show(c, t(L, "refs", n=user.referrals, bonus=bonus, link=link), K.kb([
        [B(text=t(L, "btn_share"), url=share)],
        K.back(L),
    ]))


@router.callback_query(F.data == "settings")
async def cb_settings(c: CallbackQuery, user: User):
    L = user.lang
    await show(c, t(L, "settings"), K.kb([
        [B(text=t(L, "btn_profile"), callback_data="profile")],
        [B(text=("✅ " if L == "ru" else "") + "🇷🇺 Русский", callback_data="lang:ru"),
         B(text=("✅ " if L == "en" else "") + "🇬🇧 English", callback_data="lang:en")],
        [B(text=t(L, "btn_notify", v=t(L, "yes" if user.notify else "no")), callback_data="notify")],
        K.back(L),
    ]))


@router.callback_query(F.data.startswith("lang:"))
async def cb_lang(c: CallbackQuery, user: User):
    async with Session() as s:
        u = await s.get(User, user.id)
        u.lang = c.data.split(":")[1]
        await s.commit()
    await cb_settings(c, await load(user.id))


@router.callback_query(F.data == "notify")
async def cb_notify(c: CallbackQuery, user: User):
    async with Session() as s:
        u = await s.get(User, user.id)
        u.notify = not u.notify
        await s.commit()
    await cb_settings(c, await load(user.id))
