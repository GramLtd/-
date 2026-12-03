"""Admin panel: LarpGram gifts and NFT attributes.

Gifts are animated stickers (.tgs). The admin sends one to the bot (as a sticker or as a file),
the bot uploads it to the LarpGram server and registers the gift / NFT model / pattern.
"""
import io
import re

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton as B, Message
from sqlalchemy import func, select

from .. import keyboards as K
from ..config import settings
from ..db import GiftAttr, GiftType, Session, UserGift
from ..uploader import UploadError, upload_tgs
from .user import show

router = Router()
router.message.filter(F.from_user.id.in_(settings.admin_ids))
router.callback_query.filter(F.from_user.id.in_(settings.admin_ids))

HELP = """🎁 <b>Подарки LarpGram</b>

Подарок — анимированный стикер <b>.tgs</b>. Пришли его боту стикером или файлом, бот загрузит его на сервер.

<b>Команды:</b>
<code>/giftprice ID звёзды [улучшение] [возврат]</code> — цены подарка
<code>/giftlimit ID тираж</code> — тираж (0 — без лимита)
<code>/giftsort ID число</code> — порядок в каталоге
<code>/backdrop Название #центр #край #узор #текст редкость‰</code> — фон NFT
<code>/attrdel ID</code> — удалить модель/узор/фон
<code>/giftsoff</code> · <code>/giftson</code> — выключить/включить все подарки"""


class NewGift(StatesGroup):
    file = State()
    meta = State()


class NewAttr(StatesGroup):
    file = State()
    meta = State()


def _kb_list(gifts: list[GiftType]):
    rows = [[B(text=f"{'✅' if g.enabled else '🚫'} {g.title} · {g.stars}⭐"
                    + (f" · {g.sold}/{g.limited_total}" if g.limited_total else f" · {g.sold}"),
               callback_data=f"ag:{g.id}")] for g in gifts]
    rows.append([B(text="➕ Новый подарок", callback_data="ag:new")])
    rows.append([B(text="➕ Узор NFT", callback_data="ag:pattern"),
                 B(text="🎨 Узоры и фоны", callback_data="ag:shared")])
    rows.append(K.back("ru", "adm"))
    return K.kb(rows)


@router.callback_query(F.data == "ag")
async def cb_list(c: CallbackQuery, state: FSMContext):
    await state.clear()
    async with Session() as s:
        gifts = list((await s.execute(select(GiftType).order_by(GiftType.sort, GiftType.id))).scalars())
    await show(c, HELP, _kb_list(gifts))


async def _card(gift_id: int) -> tuple[str, object]:
    async with Session() as s:
        g = await s.get(GiftType, gift_id)
        if not g:
            return "Подарок не найден.", K.kb([K.back("ru", "ag")])
        models = list((await s.execute(select(GiftAttr).where(
            GiftAttr.kind == "model", GiftAttr.gift_type_id == g.id).order_by(GiftAttr.id))).scalars())
        owners = await s.scalar(select(func.count()).select_from(UserGift).where(UserGift.gift_type_id == g.id))
    total = sum(m.rarity_permille for m in models) or 1
    lines = [f"🎁 <b>{g.title}</b>  (ID {g.id})",
             f"Цена: {g.stars}⭐ · улучшение: {g.upgrade_stars}⭐ · возврат: {g.convert_stars}⭐",
             f"Тираж: {g.limited_total or '∞'} · продано: {g.sold} · улучшено: {g.upgraded} · у пользователей: {owners}",
             f"Статус: {'включён ✅' if g.enabled else 'выключен 🚫'}", "",
             f"<b>NFT-модели ({len(models)}):</b>"]
    lines += [f"• {m.name} — {m.rarity_permille}‰ ({m.rarity_permille * 100 / total:.1f}%) · ID {m.id}" for m in models]
    if not models:
        lines.append("нет — без моделей подарок нельзя улучшить до NFT")
    kb = K.kb([
        [B(text="➕ Модель NFT", callback_data=f"ag:model:{g.id}")],
        [B(text="🚫 Выключить" if g.enabled else "✅ Включить", callback_data=f"ag:toggle:{g.id}")],
        K.back("ru", "ag"),
    ])
    return "\n".join(lines), kb


@router.callback_query(F.data.regexp(r"^ag:\d+$"))
async def cb_card(c: CallbackQuery):
    text, kb = await _card(int(c.data.split(":")[1]))
    await show(c, text, kb)


@router.callback_query(F.data.startswith("ag:toggle:"))
async def cb_toggle(c: CallbackQuery):
    gid = int(c.data.split(":")[2])
    async with Session() as s:
        g = await s.get(GiftType, gid)
        if g:
            g.enabled = not g.enabled
            await s.commit()
    text, kb = await _card(gid)
    await show(c, text, kb)


@router.callback_query(F.data == "ag:shared")
async def cb_shared(c: CallbackQuery):
    async with Session() as s:
        rows = list((await s.execute(select(GiftAttr).where(GiftAttr.gift_type_id.is_(None))
                                     .order_by(GiftAttr.kind, GiftAttr.id))).scalars())
    lines = ["🎨 <b>Общие атрибуты NFT</b>", ""]
    for kind, title in (("pattern", "Узоры"), ("backdrop", "Фоны")):
        lines.append(f"<b>{title}:</b>")
        lines += [f"• {a.name} — {a.rarity_permille}‰ · ID {a.id}" for a in rows if a.kind == kind] or ["нет"]
        lines.append("")
    await show(c, "\n".join(lines), K.kb([K.back("ru", "ag")]))


# ------------------------------------------------------------ new gift / model / pattern

@router.callback_query(F.data == "ag:new")
async def cb_new(c: CallbackQuery, state: FSMContext):
    await state.set_state(NewGift.file)
    await show(c, "Пришли анимированный стикер (.tgs) для нового подарка. /cancel — отмена.",
               K.kb([K.back("ru", "ag")]))


@router.callback_query(F.data.startswith("ag:model:"))
async def cb_model(c: CallbackQuery, state: FSMContext):
    await state.set_state(NewAttr.file)
    await state.update_data(kind="model", gift_type_id=int(c.data.split(":")[2]))
    await show(c, "Пришли анимированный стикер (.tgs) для NFT-модели. /cancel — отмена.",
               K.kb([K.back("ru", "ag")]))


@router.callback_query(F.data == "ag:pattern")
async def cb_pattern(c: CallbackQuery, state: FSMContext):
    await state.set_state(NewAttr.file)
    await state.update_data(kind="pattern", gift_type_id=None)
    await show(c, "Пришли анимированный стикер (.tgs) для узора NFT (рисуется мелко по фону). /cancel — отмена.",
               K.kb([K.back("ru", "ag")]))


async def _download_tgs(m: Message, bot: Bot) -> bytes | None:
    if m.sticker:
        if not m.sticker.is_animated:
            await m.answer("Нужен анимированный стикер .tgs (не видео- и не обычный стикер).")
            return None
        file_id = m.sticker.file_id
    elif m.document and (m.document.file_name or "").lower().endswith(".tgs"):
        file_id = m.document.file_id
    else:
        await m.answer("Пришли анимированный стикер или файл .tgs. /cancel — отмена.")
        return None
    buf = io.BytesIO()
    await bot.download(file_id, destination=buf)
    return buf.getvalue()


async def _upload(m: Message, data: bytes, name: str) -> int | None:
    wait = await m.answer("⏳ Загружаю на сервер LarpGram…")
    try:
        doc_id = await upload_tgs(data, name)
    except UploadError as e:
        await wait.edit_text(f"❌ Не удалось загрузить: {e}")
        return None
    await wait.edit_text("✅ Загружено на сервер.")
    return doc_id


@router.message(NewGift.file)
async def new_gift_file(m: Message, state: FSMContext, bot: Bot):
    data = await _download_tgs(m, bot)
    if data is None:
        return
    doc_id = await _upload(m, data, "gift.tgs")
    if doc_id is None:
        return
    await state.update_data(doc_id=doc_id)
    await state.set_state(NewGift.meta)
    await m.answer("Теперь одной строкой:\n<code>Название | цена⭐ | цена улучшения⭐ | тираж</code>\n"
                   "Тираж 0 — без лимита. Например: <code>Space Cat | 50 | 100 | 0</code>")


def _num(text: str) -> int | None:
    """'50', '50⭐', '50 ⭐', '20‰', '1 000', '∞' (= 0) -> int"""
    t = text.strip()
    if t in ("∞", "-", "—", "нет"):
        return 0
    digits = "".join(ch for ch in t if ch.isdigit())
    rest = "".join(ch for ch in t if not ch.isdigit() and not ch.isspace())
    if not digits or rest.strip("⭐‰%*шт.звёздзвезд") not in ("",):
        return None
    return int(digits)


@router.message(NewGift.meta, F.text)
async def new_gift_meta(m: Message, state: FSMContext):
    parts = [p.strip() for p in m.text.split("|")]
    nums = [_num(p) for p in parts[1:]]
    if len(parts) != 4 or not parts[0] or None in nums:
        await m.answer("Формат: <code>Название | цена | цена улучшения | тираж</code>\n"
                       "Например: <code>Спотти | 50 | 25 | 100</code>")
        return
    title, (stars, upgrade, limit) = parts[0][:64], nums
    if stars < 1:
        await m.answer("Цена должна быть больше 0.")
        return
    d = await state.get_data()
    async with Session() as s:
        g = GiftType(title=title, stars=stars, convert_stars=stars * 85 // 100, upgrade_stars=upgrade,
                     doc_id=d["doc_id"], limited_total=limit or None, sort=100)
        s.add(g)
        await s.commit()
        gid = g.id
    await state.clear()
    text, kb = await _card(gid)
    await m.answer("✅ Подарок добавлен и уже виден в приложении.\n\n" + text, reply_markup=kb)


@router.message(NewAttr.file)
async def new_attr_file(m: Message, state: FSMContext, bot: Bot):
    data = await _download_tgs(m, bot)
    if data is None:
        return
    d = await state.get_data()
    doc_id = await _upload(m, data, f"{d['kind']}.tgs")
    if doc_id is None:
        return
    await state.update_data(doc_id=doc_id)
    await state.set_state(NewAttr.meta)
    await m.answer("Теперь одной строкой:\n<code>Название | редкость‰</code>\n"
                   "Редкость в промилле: 400 — часто, 20 — редко. Например: <code>Gold | 20</code>")


@router.message(NewAttr.meta, F.text)
async def new_attr_meta(m: Message, state: FSMContext):
    parts = [p.strip() for p in m.text.split("|")]
    rarity = _num(parts[1]) if len(parts) == 2 else None
    if len(parts) != 2 or not parts[0] or rarity is None or not 1 <= rarity <= 1000:
        await m.answer("Формат: <code>Название | редкость‰</code> (1–1000), например <code>Gold | 20</code>")
        return
    parts[1] = str(rarity)
    d = await state.get_data()
    async with Session() as s:
        s.add(GiftAttr(kind=d["kind"], gift_type_id=d["gift_type_id"], name=parts[0][:64],
                       rarity_permille=int(parts[1]), doc_id=d["doc_id"]))
        await s.commit()
    await state.clear()
    if d["gift_type_id"]:
        text, kb = await _card(d["gift_type_id"])
        await m.answer("✅ Модель добавлена.\n\n" + text, reply_markup=kb)
    else:
        await m.answer("✅ Узор добавлен.", reply_markup=K.kb([[B(text="🎁 К подаркам", callback_data="ag")]]))


# ------------------------------------------------------------ commands

def _ints(arg: str | None) -> list[int] | None:
    try:
        return [int(x) for x in (arg or "").split()]
    except ValueError:
        return None


@router.message(Command("giftprice"))
async def cmd_price(m: Message, command: CommandObject):
    v = _ints(command.args)
    if not v or len(v) < 2:
        return await m.answer("<code>/giftprice ID звёзды [улучшение] [возврат]</code>")
    async with Session() as s:
        g = await s.get(GiftType, v[0])
        if not g:
            return await m.answer("Подарок не найден.")
        g.stars = v[1]
        if len(v) > 2:
            g.upgrade_stars = v[2]
        g.convert_stars = v[3] if len(v) > 3 else min(g.convert_stars, g.stars)
        await s.commit()
    await m.answer("✅ Цены обновлены.")


@router.message(Command("giftlimit"))
async def cmd_limit(m: Message, command: CommandObject):
    v = _ints(command.args)
    if not v or len(v) != 2:
        return await m.answer("<code>/giftlimit ID тираж</code> (0 — без лимита)")
    async with Session() as s:
        g = await s.get(GiftType, v[0])
        if not g:
            return await m.answer("Подарок не найден.")
        if v[1] and v[1] < g.sold:
            return await m.answer(f"Уже продано {g.sold}, тираж не может быть меньше.")
        g.limited_total = v[1] or None
        await s.commit()
    await m.answer("✅ Тираж обновлён.")


@router.message(Command("giftsort"))
async def cmd_sort(m: Message, command: CommandObject):
    v = _ints(command.args)
    if not v or len(v) != 2:
        return await m.answer("<code>/giftsort ID число</code>")
    async with Session() as s:
        g = await s.get(GiftType, v[0])
        if not g:
            return await m.answer("Подарок не найден.")
        g.sort = v[1]
        await s.commit()
    await m.answer("✅ Порядок обновлён.")


@router.message(Command("giftsoff", "giftson"))
async def cmd_all(m: Message, command: CommandObject):
    on = command.command == "giftson"
    async with Session() as s:
        for g in (await s.execute(select(GiftType))).scalars():
            g.enabled = on
        await s.commit()
    await m.answer("✅ Все подарки включены." if on else "✅ Все подарки выключены.")


HEX = re.compile(r"^#?([0-9a-fA-F]{6})$")


@router.message(Command("backdrop"))
async def cmd_backdrop(m: Message, command: CommandObject):
    p = (command.args or "").split()
    colors = [HEX.match(x) for x in p[-5:-1]] if len(p) >= 6 else []
    if len(p) < 6 or not all(colors) or not p[-1].isdigit() or not 1 <= int(p[-1]) <= 1000:
        return await m.answer("<code>/backdrop Название #центр #край #узор #текст редкость‰</code>\n"
                              "Например: <code>/backdrop Midnight #2B2B3A #0D0D14 #5A5A7A #FFFFFF 200</code>")
    c = [int(x.group(1), 16) for x in colors]
    async with Session() as s:
        a = GiftAttr(kind="backdrop", gift_type_id=None, name=" ".join(p[:-5])[:64], rarity_permille=int(p[-1]),
                     center_color=c[0], edge_color=c[1], pattern_color=c[2], text_color=c[3])
        s.add(a)
        await s.commit()
    await m.answer(f"✅ Фон добавлен (ID {a.id}).")


@router.message(Command("attrdel"))
async def cmd_attrdel(m: Message, command: CommandObject):
    v = _ints(command.args)
    if not v or len(v) != 1:
        return await m.answer("<code>/attrdel ID</code>")
    async with Session() as s:
        a = await s.get(GiftAttr, v[0])
        if not a:
            return await m.answer("Атрибут не найден.")
        used = await s.scalar(select(func.count()).select_from(UserGift).where(
            (UserGift.model_id == a.id) | (UserGift.pattern_id == a.id) | (UserGift.backdrop_id == a.id)))
        if used:
            return await m.answer(f"Атрибут уже у {used} NFT — удалить нельзя (иначе они сломаются).")
        await s.delete(a)
        await s.commit()
    await m.answer("✅ Удалён.")
