import asyncio

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton as B, Message
from sqlalchemy import func, select

from .. import keyboards as K
from ..config import settings
from ..db import Number, Payment, Session, User, add_tx, set_setting
from ..numbers import digits, fmt, is_valid
from .user import show

router = Router()
router.message.filter(F.from_user.id.in_(settings.admin_ids))
router.callback_query.filter(F.from_user.id.in_(settings.admin_ids))

HELP = """🛠 <b>Админ-панель LarpGram</b>

<b>Команды:</b>
<code>/user ID</code> — карточка пользователя
<code>/give ID 100</code> — начислить звёзды (минус — списать)
<code>/giveton ID 1.5</code> — начислить TON-баланс
<code>/ban ID</code> · <code>/unban ID</code>
<code>/whois +888 0123 4567</code> — владелец номера
<code>/setnum ID +999 123 4567</code> — выдать номер бесплатно
<code>/freenum +888 0123 4567</code> — освободить номер
<code>/price regular 115</code> · <code>/price pretty 400</code>
<code>/price daily 15</code> · <code>/price referral 100</code>"""

PRICE_KEYS = {"regular": "price_regular", "pretty": "price_pretty",
              "daily": "daily_bonus", "referral": "referral_bonus"}


class Broadcast(StatesGroup):
    text = State()


@router.callback_query(F.data == "adm")
async def cb_adm(c: CallbackQuery):
    await show(c, HELP, K.kb([
        [B(text="📊 Статистика", callback_data="adm:stats")],
        [B(text="🎁 Подарки и NFT", callback_data="ag")],
        [B(text="📣 Рассылка", callback_data="adm:bc")],
        K.back("ru"),
    ]))


@router.callback_query(F.data == "adm:stats")
async def cb_stats(c: CallbackQuery):
    async with Session() as s:
        users = await s.scalar(select(func.count()).select_from(User))
        nums = await s.scalar(select(func.count()).select_from(Number))
        paid = await s.scalar(select(func.count()).select_from(Number).where(Number.kind == "paid"))
        xtr = await s.scalar(select(func.coalesce(func.sum(Payment.amount), 0))
                             .where(Payment.method == "xtr", Payment.status == "paid"))
        ton = await s.scalar(select(func.coalesce(func.sum(Payment.amount), 0))
                             .where(Payment.method == "ton", Payment.status == "paid"))
    await show(c, f"📊 <b>Статистика</b>\n\n👥 Пользователей: {users}\n📱 Номеров: {nums} (платных {paid})\n"
                  f"⭐ Получено Stars: {xtr}\n💎 Получено TON: {ton / 1e9:.3f}",
               K.kb([K.back("ru", "adm")]))


@router.callback_query(F.data == "adm:bc")
async def cb_bc(c: CallbackQuery, state: FSMContext):
    await state.set_state(Broadcast.text)
    await show(c, "📣 Отправь сообщение для рассылки (текст/фото/видео). /cancel — отмена.",
               K.kb([K.back("ru", "adm")]))


@router.message(Command("cancel"))
async def cancel(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("Отменено.")


@router.message(Broadcast.text)
async def do_bc(m: Message, state: FSMContext, bot: Bot):
    await state.clear()
    async with Session() as s:
        ids = list((await s.execute(select(User.id).where(User.banned.is_(False), User.notify.is_(True)))).scalars())
    ok = 0
    await m.answer(f"Рассылка на {len(ids)} пользователей началась…")
    for uid in ids:
        try:
            await m.copy_to(uid)
            ok += 1
        except Exception:
            pass
        await asyncio.sleep(0.05)  # stay under Telegram's ~30 msg/s limit
    await m.answer(f"✅ Доставлено: {ok}/{len(ids)}")


def _args(command: CommandObject) -> list[str]:
    return (command.args or "").split()


@router.message(Command("user"))
async def cmd_user(m: Message, command: CommandObject):
    a = _args(command)
    if not a or not a[0].isdigit():
        return await m.answer("/user ID")
    async with Session() as s:
        u = await s.get(User, int(a[0]))
        if not u:
            return await m.answer("Не найден")
        nums = (await s.execute(select(Number).where(Number.owner_id == u.id))).scalars()
        lst = "\n".join(f"<code>{fmt(n.phone)}</code> ({n.kind})" for n in nums) or "—"
    await m.answer(f"👤 <code>{u.id}</code> @{u.username or '—'}\n⭐ {u.stars} · 💎 {u.ton_nano / 1e9:.3f}\n"
                   f"👥 рефералов: {u.referrals}\n⛔ бан: {'да' if u.banned else 'нет'}\n\n{lst}")


@router.message(Command("give", "giveton"))
async def cmd_give(m: Message, command: CommandObject):
    a = _args(command)
    try:
        uid, amount = int(a[0]), float(a[1])
    except (IndexError, ValueError):
        return await m.answer(f"/{command.command} ID сумма")
    async with Session() as s:
        u = await s.get(User, uid)
        if not u:
            return await m.answer("Не найден")
        if command.command == "give":
            u.stars += int(amount)
            add_tx(s, u, "admin", stars=int(amount))
        else:
            u.ton_nano += int(amount * 1e9)
            add_tx(s, u, "admin", ton_nano=int(amount * 1e9))
        await s.commit()
        await m.answer(f"✅ ⭐ {u.stars} · 💎 {u.ton_nano / 1e9:.3f}")


@router.message(Command("ban", "unban"))
async def cmd_ban(m: Message, command: CommandObject):
    a = _args(command)
    if not a or not a[0].isdigit():
        return await m.answer(f"/{command.command} ID")
    async with Session() as s:
        u = await s.get(User, int(a[0]))
        if not u:
            return await m.answer("Не найден")
        u.banned = command.command == "ban"
        # Banned users' numbers stop working for login (checked by the server API).
        await s.commit()
    await m.answer("✅")


@router.message(Command("whois"))
async def cmd_whois(m: Message, command: CommandObject):
    phone = digits(command.args or "")
    async with Session() as s:
        n = await s.get(Number, phone)
    await m.answer(f"<code>{fmt(phone)}</code> → <code>{n.owner_id}</code> ({n.kind})" if n else "Свободен")


@router.message(Command("setnum"))
async def cmd_setnum(m: Message, command: CommandObject):
    a = _args(command)
    if len(a) < 2 or not a[0].isdigit():
        return await m.answer("/setnum ID +номер")
    phone = digits("".join(a[1:]))
    if not is_valid(phone):
        return await m.answer("Неверный номер")
    async with Session() as s:
        if await s.get(Number, phone):
            return await m.answer("Занят")
        if not await s.get(User, int(a[0])):
            return await m.answer("Пользователь не найден")
        s.add(Number(phone=phone, owner_id=int(a[0]), kind="paid"))
        await s.commit()
    await m.answer("✅")


@router.message(Command("freenum"))
async def cmd_freenum(m: Message, command: CommandObject):
    phone = digits(command.args or "")
    async with Session() as s:
        n = await s.get(Number, phone)
        if not n:
            return await m.answer("Не найден")
        await s.delete(n)
        await s.commit()
    await m.answer("✅ Освобождён")


@router.message(Command("price"))
async def cmd_price(m: Message, command: CommandObject):
    a = _args(command)
    if len(a) != 2 or a[0] not in PRICE_KEYS or not a[1].isdigit():
        return await m.answer("/price regular|pretty|daily|referral число")
    async with Session() as s:
        await set_setting(s, PRICE_KEYS[a[0]], int(a[1]))
        await s.commit()
    await m.answer("✅")
