import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.enums import ParseMode
from aiohttp import web

from .api import build_app
from .config import settings
from .db import init_db
from .handlers import admin, gifts_admin, market, shop, user
from .middleware import UserMiddleware


async def main():
    logging.basicConfig(level=logging.INFO)
    await init_db()
    session = None
    if settings.telegram_api_url:
        session = AiohttpSession(api=TelegramAPIServer.from_base(settings.telegram_api_url))
    bot = Bot(settings.bot_token, session=session, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.message.outer_middleware(UserMiddleware())
    dp.callback_query.outer_middleware(UserMiddleware())
    dp.include_routers(admin.router, gifts_admin.router, market.router, shop.router, user.router)

    runner = web.AppRunner(build_app(bot))
    await runner.setup()
    await web.TCPSite(runner, settings.api_host, settings.api_port).start()
    logging.info("API on %s:%s", settings.api_host, settings.api_port)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
