"""Market UI: numbers and @usernames for internal stars."""
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton as B, Message

from .. import keyboards as K
from .. import market
from ..db import Session, User
from ..numbers import fmt, user_numbers
from ..services import load

router = Router()
PAGE = 8

TX = {
    "ru": {
        "home": "🏪 <b>Маркет LarpGram</b>\n\nПокупай и продавай номера и юзернеймы за звёзды LarpGram.\n"
                "Баланс: <b>{stars} ⭐</b>\n\n<i>Звёзды, номера и юзернеймы существуют только внутри LarpGram.</i>",
        "numbers": "📱 Номера", "usernames": "🔤 Юзернеймы", "sell": "➕ Продать", "mine": "📦 Мои лоты",
        "list_n": "📱 <b>Номера на продаже</b>", "list_u": "🔤 <b>Юзернеймы на продаже</b>",
        "empty": "Пока ничего не выставлено.", "more": "Дальше ›",
        "lot_n": "📱 <b>Номер {item}</b>\n\nЦена: <b>{stars} ⭐</b>\n\nВместе с номером ты получаешь аккаунт LarpGram на нём "
                 "(если он уже создан). Прежний владелец будет разлогинен.",
        "lot_u": "🔤 <b>@{item}</b>\n\nЦена: <b>{stars} ⭐</b>\n\nЮзернейм перейдёт на аккаунт, который ты выберешь. "
                 "Текущий юзернейм этого аккаунта будет заменён.",
        "buy": "Купить за {stars} ⭐", "buy_to": "На аккаунт {phone}",
        "pick_acc": "На какой аккаунт перенести @{item}?\n<i>В аккаунт нужно хотя бы раз войти в приложении.</i>",
        "bought_n": "✅ Номер {item} теперь твой. Код входа придёт сюда.",
        "bought_u": "⏳ Оплачено, переносим @{item} на {phone}. Обычно это занимает несколько секунд.",
        "sell_what": "Что продаём?", "sell_n": "📱 Номер", "sell_u": "🔤 Юзернейм",
        "pick_num": "Выбери номер для продажи:", "no_nums": "У тебя нет номеров.",
        "pick_u_acc": "На каком аккаунте сейчас стоит юзернейм?",
        "ask_u": "Отправь юзернейм, например <code>@cool</code>.\n/cancel чтобы отменить.",
        "bad_u": "Юзернейм: латиница, цифры и _, 4-32 символа, начинается с буквы.",
        "ask_price": "Цена в звёздах (целое число):\n/cancel чтобы отменить.",
        "listed_n": "✅ Номер {item} выставлен за {stars} ⭐.",
        "listed_u": "⏳ Проверяем, что @{item} стоит на аккаунте {phone}. Как только сервер подтвердит, лот появится на маркете.",
        "my_title": "📦 <b>Мои лоты</b>", "st_checking": "проверка", "st_active": "в продаже",
        "st_transferring": "передача", "cancel_lot": "✖️ Снять {item}", "cancelled": "Лот снят.",
        "u_ok": "✅ @{item} проверен и выставлен на маркет за {stars} ⭐.",
        "u_rejected": "❌ @{item} не выставлен: он не стоит на аккаунте {phone}.",
        "u_sold_seller": "💰 @{item} продан за {stars} ⭐. Звёзды зачислены.",
        "u_sold_buyer": "✅ @{item} теперь на твоём аккаунте {phone}.",
        "u_failed_buyer": "❌ Не удалось перенести @{item} ({error}). {stars} ⭐ возвращены.",
        "n_sold_seller": "💰 Номер {item} продан за {stars} ⭐. Звёзды зачислены.",
        "err_not_found": "Лот уже недоступен.", "err_own_lot": "Это твой лот.",
        "err_no_balance": "Недостаточно звёзд.", "err_not_owner": "Это не твой номер.",
        "err_already_listed": "Уже выставлено на маркет.", "err_bad_price": "Неверная цена.",
    },
    "en": {
        "home": "🏪 <b>LarpGram market</b>\n\nBuy and sell numbers and usernames for LarpGram stars.\n"
                "Balance: <b>{stars} ⭐</b>\n\n<i>Stars, numbers and usernames exist only inside LarpGram.</i>",
        "numbers": "📱 Numbers", "usernames": "🔤 Usernames", "sell": "➕ Sell", "mine": "📦 My lots",
        "list_n": "📱 <b>Numbers for sale</b>", "list_u": "🔤 <b>Usernames for sale</b>",
        "empty": "Nothing listed yet.", "more": "More ›",
        "lot_n": "📱 <b>Number {item}</b>\n\nPrice: <b>{stars} ⭐</b>\n\nYou get the LarpGram account on this number too "
                 "(if one exists). The previous owner is signed out.",
        "lot_u": "🔤 <b>@{item}</b>\n\nPrice: <b>{stars} ⭐</b>\n\nThe username moves to the account you pick, "
                 "replacing that account's current username.",
        "buy": "Buy for {stars} ⭐", "buy_to": "To account {phone}",
        "pick_acc": "Which account gets @{item}?\n<i>The account must have signed in to the app at least once.</i>",
        "bought_n": "✅ Number {item} is yours. Login codes will arrive here.",
        "bought_u": "⏳ Paid, moving @{item} to {phone}. This usually takes a few seconds.",
        "sell_what": "What are you selling?", "sell_n": "📱 Number", "sell_u": "🔤 Username",
        "pick_num": "Pick the number to sell:", "no_nums": "You have no numbers.",
        "pick_u_acc": "Which account has the username now?",
        "ask_u": "Send the username, e.g. <code>@cool</code>.\n/cancel to stop.",
        "bad_u": "Username: latin letters, digits and _, 4-32 characters, starting with a letter.",
        "ask_price": "Price in stars (whole number):\n/cancel to stop.",
        "listed_n": "✅ Number {item} listed for {stars} ⭐.",
        "listed_u": "⏳ Checking that @{item} is set on account {phone}. The lot appears once the server confirms.",
        "my_title": "📦 <b>My lots</b>", "st_checking": "checking", "st_active": "for sale",
        "st_transferring": "transferring", "cancel_lot": "✖️ Remove {item}", "cancelled": "Lot removed.",
        "u_ok": "✅ @{item} verified and listed for {stars} ⭐.",
        "u_rejected": "❌ @{item} not listed: it is not set on account {phone}.",
        "u_sold_seller": "💰 @{item} sold for {stars} ⭐. Stars credited.",
        "u_sold_buyer": "✅ @{item} is now on your account {phone}.",
        "u_failed_buyer": "❌ Could not move @{item} ({error}). {stars} ⭐ refunded.",
        "n_sold_seller": "💰 Number {item} sold for {stars} ⭐. Stars credited.",
        "err_not_found": "This lot is no longer available.", "err_own_lot": "This is your own lot.",
        "err_no_balance": "Not enough stars.", "err_not_owner": "That is not your number.",
        "err_already_listed": "Already on the market.", "err_bad_price": "Invalid price.",
    },
}


def tx(lang: str, key: str, **kw) -> str:
    return TX.get(lang, TX["ru"])[key].format(**kw)


def title(lot) -> str:
    return fmt(lot.item) if lot.kind == "number" else "@" + lot.item


class Sell(StatesGroup):
    username = State()
    price = State()


async def show(c: CallbackQuery, text: str, rows):
    try:
        await c.message.edit_text(text, reply_markup=K.kb(rows))
    except Exception:
        await c.message.answer(text, reply_markup=K.kb(rows))
    await c.answer()


@router.callback_query(F.data == "mkt")
async def cb_home(c: CallbackQuery, user: User, state: FSMContext):
    await state.clear()
    L = user.lang
    await show(c, tx(L, "home", stars=user.stars), [
        [B(text=tx(L, "numbers"), callback_data="mkt:l:number:0"), B(text=tx(L, "usernames"), callback_data="mkt:l:username:0")],
        [B(text=tx(L, "sell"), callback_data="mkt:s"), B(text=tx(L, "mine"), callback_data="mkt:my")],
        K.back(L),
    ])


@router.callback_query(F.data.startswith("mkt:l:"))
async def cb_list(c: CallbackQuery, user: User):
    _, _, kind, off = c.data.split(":")
    off = int(off)
    rows, more = await market.lots(kind, off, PAGE)
    L = user.lang
    kb = [[B(text=f"{title(l)} — {l.stars} ⭐", callback_data=f"mkt:v:{l.id}")] for l in rows]
    if more:
        kb.append([B(text=tx(L, "more"), callback_data=f"mkt:l:{kind}:{off + PAGE}")])
    kb.append(K.back(L, "mkt"))
    head = tx(L, "list_n" if kind == "number" else "list_u")
    await show(c, head + ("" if rows else "\n\n" + tx(L, "empty")), kb)


@router.callback_query(F.data.startswith("mkt:v:"))
async def cb_view(c: CallbackQuery, user: User):
    lot = await market.get(int(c.data.split(":")[2]))
    L = user.lang
    if not lot or lot.status != "active":
        return await c.answer(tx(L, "err_not_found"), show_alert=True)
    if lot.kind == "number":
        text = tx(L, "lot_n", item=fmt(lot.item), stars=lot.stars)
        kb = [[B(text=tx(L, "buy", stars=lot.stars), callback_data=f"mkt:b:{lot.id}")]]
    else:
        text = tx(L, "lot_u", item=lot.item, stars=lot.stars)
        kb = [[B(text=tx(L, "buy", stars=lot.stars), callback_data=f"mkt:ba:{lot.id}")]]
    kb.append(K.back(L, f"mkt:l:{lot.kind}:0"))
    await show(c, text, kb)


async def _err(c: CallbackQuery, L: str, e: market.MarketError):
    await c.answer(tx(L, "err_" + e.code) if "err_" + e.code in TX["ru"] else e.code, show_alert=True)


@router.callback_query(F.data.startswith("mkt:b:"))
async def cb_buy_number(c: CallbackQuery, user: User):
    L = user.lang
    try:
        lot = await market.buy(user.id, int(c.data.split(":")[2]))
    except market.MarketError as e:
        return await _err(c, L, e)
    await show(c, tx(L, "bought_n", item=fmt(lot.item)), [K.back(L, "mkt")])
    try:
        seller = await load(lot.seller_id)
        await c.bot.send_message(lot.seller_id, tx(seller.lang, "n_sold_seller", item=fmt(lot.item), stars=lot.stars))
    except Exception:
        pass


@router.callback_query(F.data.startswith("mkt:ba:"))
async def cb_buy_username_pick(c: CallbackQuery, user: User):
    lot_id = int(c.data.split(":")[2])
    lot = await market.get(lot_id)
    L = user.lang
    async with Session() as s:
        nums = await user_numbers(s, user.id)
    if not nums:
        return await c.answer(tx(L, "no_nums"), show_alert=True)
    kb = [[B(text=tx(L, "buy_to", phone=fmt(n.phone)), callback_data=f"mkt:bu:{lot_id}:{n.phone}")] for n in nums]
    kb.append(K.back(L, f"mkt:v:{lot_id}"))
    await show(c, tx(L, "pick_acc", item=lot.item if lot else "?"), kb)


@router.callback_query(F.data.startswith("mkt:bu:"))
async def cb_buy_username(c: CallbackQuery, user: User):
    _, _, lot_id, phone = c.data.split(":")
    L = user.lang
    try:
        lot = await market.buy(user.id, int(lot_id), phone)
    except market.MarketError as e:
        return await _err(c, L, e)
    await show(c, tx(L, "bought_u", item=lot.item, phone=fmt(phone)), [K.back(L, "mkt")])


# ------------------------------------------------------------ selling

@router.callback_query(F.data == "mkt:s")
async def cb_sell(c: CallbackQuery, user: User):
    L = user.lang
    await show(c, tx(L, "sell_what"), [
        [B(text=tx(L, "sell_n"), callback_data="mkt:sn"), B(text=tx(L, "sell_u"), callback_data="mkt:su")],
        K.back(L, "mkt"),
    ])


async def _pick_number(c: CallbackQuery, user: User, prefix: str, text_key: str):
    L = user.lang
    async with Session() as s:
        nums = await user_numbers(s, user.id)
    if not nums:
        return await c.answer(tx(L, "no_nums"), show_alert=True)
    kb = [[B(text=fmt(n.phone), callback_data=f"{prefix}:{n.phone}")] for n in nums]
    kb.append(K.back(L, "mkt:s"))
    await show(c, tx(L, text_key), kb)


@router.callback_query(F.data == "mkt:sn")
async def cb_sell_number(c: CallbackQuery, user: User):
    await _pick_number(c, user, "mkt:snp", "pick_num")


@router.callback_query(F.data == "mkt:su")
async def cb_sell_username(c: CallbackQuery, user: User):
    await _pick_number(c, user, "mkt:sup", "pick_u_acc")


@router.callback_query(F.data.startswith("mkt:snp:"))
async def cb_sell_number_price(c: CallbackQuery, user: User, state: FSMContext):
    await state.set_state(Sell.price)
    await state.update_data(kind="number", phone=c.data.split(":")[2])
    await c.message.answer(tx(user.lang, "ask_price"))
    await c.answer()


@router.callback_query(F.data.startswith("mkt:sup:"))
async def cb_sell_username_name(c: CallbackQuery, user: User, state: FSMContext):
    await state.set_state(Sell.username)
    await state.update_data(kind="username", phone=c.data.split(":")[2])
    await c.message.answer(tx(user.lang, "ask_u"))
    await c.answer()


@router.message(Sell.username, F.text, ~F.text.startswith("/"))
async def on_username(m: Message, user: User, state: FSMContext):
    name = market.norm_username(m.text)
    if not name:
        return await m.answer(tx(user.lang, "bad_u"))
    await state.update_data(username=name)
    await state.set_state(Sell.price)
    await m.answer(tx(user.lang, "ask_price"))


@router.message(Sell.price, F.text, ~F.text.startswith("/"))
async def on_price(m: Message, user: User, state: FSMContext):
    L = user.lang
    raw = m.text.replace("⭐", "").replace(" ", "").strip()
    if not raw.isdigit():
        return await m.answer(tx(L, "err_bad_price"))
    stars = int(raw)
    d = await state.get_data()
    await state.clear()
    try:
        if d["kind"] == "number":
            lot = await market.list_number(user.id, d["phone"], stars)
            text = tx(L, "listed_n", item=fmt(lot.item), stars=stars)
        else:
            lot = await market.list_username(user.id, d["phone"], d["username"], stars)
            text = tx(L, "listed_u", item=lot.item, phone=fmt(d["phone"]))
    except market.MarketError as e:
        return await m.answer(tx(L, "err_" + e.code) if "err_" + e.code in TX["ru"] else e.code)
    await m.answer(text, reply_markup=K.kb([[B(text=tx(L, "mine"), callback_data="mkt:my")], K.back(L, "mkt")]))


@router.callback_query(F.data == "mkt:my")
async def cb_my(c: CallbackQuery, user: User):
    L = user.lang
    rows = await market.my_lots(user.id)
    lines = [f"{title(l)} — {l.stars} ⭐ · {tx(L, 'st_' + l.status)}" for l in rows]
    kb = [[B(text=tx(L, "cancel_lot", item=title(l)), callback_data=f"mkt:c:{l.id}")]
          for l in rows if l.status in ("checking", "active")]
    kb.append(K.back(L, "mkt"))
    await show(c, tx(L, "my_title") + "\n\n" + ("\n".join(lines) or tx(L, "empty")), kb)


@router.callback_query(F.data.startswith("mkt:c:"))
async def cb_cancel(c: CallbackQuery, user: User):
    try:
        await market.cancel(user.id, int(c.data.split(":")[2]))
    except market.MarketError as e:
        return await _err(c, user.lang, e)
    await c.answer(tx(user.lang, "cancelled"))
    await cb_my(c, user)


async def notify_job(bot, lot) -> None:
    """Tell seller / buyer how a server-side username step ended."""
    async def send(uid, key, **kw):
        try:
            u = await load(uid)
            await bot.send_message(uid, tx(u.lang if u else "ru", key, **kw))
        except Exception:
            pass

    item, stars = lot.item, lot.stars
    if lot.status == "active" and lot.buyer_id is None:
        await send(lot.seller_id, "u_ok", item=item, stars=stars)
    elif lot.status == "rejected":
        await send(lot.seller_id, "u_rejected", item=item, phone=fmt(lot.seller_phone or ""))
    elif lot.status == "sold":
        await send(lot.seller_id, "u_sold_seller", item=item, stars=stars)
        await send(lot.buyer_id, "u_sold_buyer", item=item, phone=fmt(lot.buyer_phone or ""))
    elif lot.buyer_id:
        await send(lot.buyer_id, "u_failed_buyer", item=item, error=lot.error or "?", stars=stars)
