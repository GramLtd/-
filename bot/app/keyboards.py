from aiogram.types import InlineKeyboardButton as B, InlineKeyboardMarkup

from .config import settings
from .i18n import t


def kb(rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=rows)


def main(lang: str, uid: int) -> InlineKeyboardMarkup:
    rows = [
        [B(text=t(lang, "btn_get"), callback_data="get"), B(text=t(lang, "btn_shop"), callback_data="shop")],
        [B(text=t(lang, "btn_my"), callback_data="my"), B(text=t(lang, "btn_profile"), callback_data="profile")],
        [B(text=t(lang, "btn_bonus"), callback_data="bonus"), B(text=t(lang, "btn_refs"), callback_data="refs")],
        [B(text="🏪 " + ("Маркет" if lang != "en" else "Market"), callback_data="mkt"),
         B(text=t(lang, "btn_settings"), callback_data="settings")],
    ]
    if uid in settings.admin_ids:
        rows.append([B(text=t(lang, "btn_admin"), callback_data="adm")])
    return kb(rows)


def back(lang: str, to: str = "home") -> list[B]:
    return [B(text=t(lang, "btn_back"), callback_data=to)]
