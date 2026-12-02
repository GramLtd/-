from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message

from .i18n import t
from .services import get_or_create


class UserMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        tg = data.get("event_from_user")
        if tg:
            user, _, _ = await get_or_create(tg) if not _is_start(event) else (None, None, None)
            if user:
                if user.banned:
                    if isinstance(event, (Message, CallbackQuery)):
                        await event.answer(t(user.lang, "banned"))
                    return
                data["user"] = user
        return await handler(event, data)


def _is_start(event) -> bool:
    text = getattr(event, "text", None) or ""
    return text.startswith("/start")
