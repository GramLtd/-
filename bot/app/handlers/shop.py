import secrets
from datetime import datetime, timedelta, timezone

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import (CallbackQuery, InlineKeyboardButton as B, LabeledPrice, Message,
                           PreCheckoutQuery)

from .. import keyboards as K
from ..config import settings
from ..db import Payment, Session, User, get_setting
from ..i18n import t
from ..numbers import digits, fmt, is_free, is_pretty, is_valid, prefix_of, suggestions
from ..services import add_stars, add_ton, grant_number, price_for
from ..ton import find_payment, fmt_ton, stars_to_nanoton, tonkeeper_link
from .user import Custom, show

router = Router()

STAR_PACKS = [100, 250, 500, 1000, 2500]
TON_PACKS = [1, 5, 10, 25]


@router.callback_query(F.data == "shop")
async def cb_shop(c: CallbackQuery, user: User):
    async with Session() as s:
        reg = await get_setting(s, "price_regular", settings.price_regular)
        pretty = await get_setting(s, "price_pretty", settings.price_pretty)
    L = user.lang
    await show(c, t(L, "shop", reg=reg, pretty=pretty), K.kb([
        [B(text=t(L, "btn_888"), callback_data="pfx:888"), B(text=t(L, "btn_999"), callback_data="pfx:999")],
        [B(text=t(L, "btn_custom"), callback_data="custom")],
        K.back(L),
    ]))


@router.callback_query(F.data.startswith("pfx:"))
async def cb_prefix(c: CallbackQuery, user: User):
    p = c.data.split(":")[1]
    async with Session() as s:
        reg = await get_setting(s, "price_regular", settings.price_regular)
        pretty = await get_setting(s, "price_pretty", settings.price_pretty)
    L = user.lang
    await show(c, f"📱 <b>+{p}</b>", K.kb([
        [B(text=t(L, "btn_reg", p=reg), callback_data=f"list:{p}:0")],
        [B(text=t(L, "btn_pretty", p=pretty), callback_data=f"list:{p}:1")],
        K.back(L, "shop"),
    ]))


@router.callback_query(F.data.startswith("list:"))
async def cb_list(c: CallbackQuery, user: User):
    _, p, pr = c.data.split(":")
    pretty = pr == "1"
    async with Session() as s:
        nums = await suggestions(s, p, pretty)
    L = user.lang
    rows = [[B(text=fmt(n), callback_data=f"buy:{n}")] for n in nums]
    rows.append([B(text=t(L, "btn_more"), callback_data=c.data), B(text=t(L, "btn_custom"), callback_data="custom")])
    rows.append(K.back(L, f"pfx:{p}"))
    kind = t(L, "kind_pretty" if pretty else "kind_reg")
    await show(c, t(L, "shop_pick", prefix=p, kind=kind), K.kb(rows))


@router.callback_query(F.data == "custom")
async def cb_custom(c: CallbackQuery, user: User, state: FSMContext):
    await state.set_state(Custom.number)
    await show(c, t(user.lang, "custom_ask"), K.kb([K.back(user.lang, "shop")]))


@router.message(Custom.number)
async def on_custom(m: Message, user: User, state: FSMContext):
    phone = digits(m.text or "")
    if not is_valid(phone) or prefix_of(phone) not in ("888", "999"):
        return await m.answer(t(user.lang, "custom_bad"))
    async with Session() as s:
        if not await is_free(s, phone):
            return await m.answer(t(user.lang, "custom_taken"))
    await state.clear()
    await buy_screen(m, user, phone)


async def buy_screen(target, user: User, phone: str):
    price = await price_for(phone)
    nano = await stars_to_nanoton(price)
    L = user.lang
    kind = t(L, "kind_pretty" if is_pretty(phone) else "kind_reg")
    await show(target, t(L, "buy", phone=fmt(phone), kind=kind, price=price, ton=fmt_ton(nano), bal=user.stars),
               K.kb([
                   [B(text=t(L, "btn_pay_bal"), callback_data=f"pay:bal:{phone}")],
                   [B(text=t(L, "btn_pay_xtr"), callback_data=f"pay:xtr:{phone}")],
                   [B(text=t(L, "btn_pay_ton"), callback_data=f"pay:ton:{phone}")],
                   K.back(L, "shop"),
               ]))


@router.callback_query(F.data.startswith("buy:"))
async def cb_buy(c: CallbackQuery, user: User):
    phone = c.data.split(":")[1]
    async with Session() as s:
        if not await is_free(s, phone):
            return await c.answer(t(user.lang, "taken_meanwhile"), show_alert=True)
    await buy_screen(c, user, phone)


async def create_ton_invoice(uid: int, purpose: str, nano: int) -> str:
    comment = "LG" + secrets.token_hex(4).upper()
    async with Session() as s:
        s.add(Payment(user_id=uid, method="ton", purpose=purpose, amount=nano, comment=comment))
        await s.commit()
    return comment


async def ton_invoice_screen(c: CallbackQuery, user: User, comment: str, nano: int):
    L = user.lang
    await show(c, t(L, "ton_pay", amount=fmt_ton(nano), wallet=settings.ton_wallet, comment=comment), K.kb([
        [B(text=t(L, "btn_open_wallet"), url=tonkeeper_link(nano, comment))],
        [B(text=t(L, "btn_check"), callback_data=f"tonchk:{comment}")],
        K.back(L),
    ]))


@router.callback_query(F.data.startswith("pay:"))
async def cb_pay(c: CallbackQuery, user: User, bot: Bot):
    _, method, phone = c.data.split(":")
    L = user.lang
    async with Session() as s:
        if not await is_free(s, phone):
            return await c.answer(t(L, "taken_meanwhile"), show_alert=True)
    price = await price_for(phone)
    if method == "bal":
        res = await grant_number(user.id, phone, charge_stars=price)
        if res == "balance":
            return await c.answer(t(L, "no_balance"), show_alert=True)
        if res == "taken":
            return await c.answer(t(L, "taken_meanwhile"), show_alert=True)
        return await show(c, t(L, "bought", phone=fmt(phone)), K.kb([K.back(L, "my")]))
    if method == "xtr":
        await c.answer()
        return await bot.send_invoice(
            c.from_user.id, title=f"LarpGram {fmt(phone)}",
            description=("Номер только для входа в приватный сервер LarpGram" if L == "ru"
                         else "Number for private LarpGram sign-in only"),
            payload=f"num:{phone}", currency="XTR", prices=[LabeledPrice(label=fmt(phone), amount=price)])
    nano = await stars_to_nanoton(price)
    comment = await create_ton_invoice(user.id, f"num:{phone}", nano)
    await ton_invoice_screen(c, user, comment, nano)


@router.callback_query(F.data == "topup")
async def cb_topup(c: CallbackQuery, user: User):
    L = user.lang
    rows = [[B(text=f"⭐ {n}", callback_data=f"tu:xtr:{n}"),
             B(text=f"💎 {n} ⭐ за TON" if L == "ru" else f"💎 {n} ⭐ via TON", callback_data=f"tu:ton:{n}")]
            for n in STAR_PACKS]
    rows.append(K.back(L, "profile"))
    await show(c, t(L, "topup"), K.kb(rows))


@router.callback_query(F.data == "topupton")
async def cb_topup_ton(c: CallbackQuery, user: User):
    rows = [[B(text=f"💎 {n} TON", callback_data=f"tt:{n}")] for n in TON_PACKS]
    rows.append(K.back(user.lang, "profile"))
    await show(c, t(user.lang, "topup_ton_ask"), K.kb(rows))


@router.callback_query(F.data.startswith("tt:"))
async def cb_tt(c: CallbackQuery, user: User):
    nano = int(c.data.split(":")[1]) * 10**9
    comment = await create_ton_invoice(user.id, f"ton:{nano}", nano)
    await ton_invoice_screen(c, user, comment, nano)


@router.callback_query(F.data.startswith("tu:"))
async def cb_tu(c: CallbackQuery, user: User, bot: Bot):
    _, method, n = c.data.split(":")
    n = int(n)
    if method == "xtr":
        await c.answer()
        return await bot.send_invoice(c.from_user.id, title=f"{n} ⭐ LarpGram",
                                      description=("Внутренние звёзды LarpGram, только для приватного сервера"
                                                   if user.lang == "ru" else
                                                   "Internal LarpGram stars, private server only"),
                                      payload=f"stars:{n}", currency="XTR",
                                      prices=[LabeledPrice(label=f"{n} ⭐", amount=n)])
    nano = await stars_to_nanoton(n)
    comment = await create_ton_invoice(user.id, f"stars:{n}", nano)
    await ton_invoice_screen(c, user, comment, nano)


async def fulfil(bot: Bot, user: User, purpose: str) -> str:
    """Apply a paid purpose. Returns the message to show."""
    L = user.lang
    kind, _, val = purpose.partition(":")
    if kind == "num":
        res = await grant_number(user.id, val)
        if res == "ok":
            return t(L, "bought", phone=fmt(val))
        # Number got taken while paying: refund into internal balance.
        price = await price_for(val)
        await add_stars(user.id, price, kind="refund")
        return t(L, "taken_meanwhile") + f"\n+{price} ⭐"
    if kind == "stars":
        await add_stars(user.id, int(val))
        return t(L, "topup_done", amount=f"{val} ⭐")
    if kind == "ton":
        await add_ton(user.id, int(val))
        return t(L, "topup_done", amount=f"{fmt_ton(int(val))} TON")
    return "?"


@router.callback_query(F.data.startswith("tonchk:"))
async def cb_ton_check(c: CallbackQuery, user: User, bot: Bot):
    comment = c.data.split(":")[1]
    L = user.lang
    async with Session() as s:
        from sqlalchemy import select
        p = (await s.execute(select(Payment).where(Payment.comment == comment,
                                                   Payment.user_id == user.id))).scalar_one_or_none()
        if not p or p.status == "paid":
            return await c.answer("✅", show_alert=False)
        created = p.created_at.replace(tzinfo=timezone.utc) if p.created_at.tzinfo is None else p.created_at
        expired = datetime.now(timezone.utc) - created > timedelta(minutes=30)
        try:
            tx = await find_payment(comment, p.amount)
        except Exception:
            tx = None
        if not tx:
            if expired:
                p.status = "expired"
                await s.commit()
                return await c.answer(t(L, "ton_expired"), show_alert=True)
            return await c.answer(t(L, "ton_wait"), show_alert=True)
        if (await s.execute(select(Payment).where(Payment.external_id == tx))).scalar_one_or_none():
            return await c.answer(t(L, "ton_wait"), show_alert=True)
        p.status, p.external_id = "paid", tx
        await s.commit()
        purpose = p.purpose
    await show(c, await fulfil(bot, user, purpose), K.kb([K.back(L)]))


@router.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    kind, _, val = q.invoice_payload.partition(":")
    if kind == "num":
        async with Session() as s:
            if not await is_free(s, val):
                return await q.answer(ok=False, error_message="Number already taken / Номер уже занят")
    await q.answer(ok=True)


@router.message(F.successful_payment)
async def on_paid(m: Message, user: User, bot: Bot):
    sp = m.successful_payment
    async with Session() as s:
        s.add(Payment(user_id=user.id, method="xtr", purpose=sp.invoice_payload, amount=sp.total_amount,
                      status="paid", external_id=sp.telegram_payment_charge_id))
        await s.commit()
    await m.answer(await fulfil(bot, user, sp.invoice_payload), reply_markup=K.kb([K.back(user.lang)]))
