from __future__ import annotations

import asyncio
import contextlib
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand, BotCommandScopeAllPrivateChats

from bot.config import load_config
from bot.db import Database
from bot.handlers import buyer, group, owner
from bot.services.access import Access
from bot.services.cryptobot import CryptoBot
from bot.services.platega import Platega
from bot.ui import PremiumFallbackMiddleware


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_config()
    db = Database(cfg.db_path)
    bot = Bot(cfg.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    bot.session.middleware(PremiumFallbackMiddleware())
    platega = Platega(cfg.platega_base, cfg.platega_merchant_id, cfg.platega_secret) \
        if cfg.platega_merchant_id and cfg.platega_secret else None
    crypto = CryptoBot(cfg.cryptobot_token, cfg.cryptobot_testnet) if cfg.cryptobot_token else None
    jobs: asyncio.Task | None = None
    try:
        await db.connect()
        access = Access(bot, db, cfg, platega, crypto)
        dp = Dispatcher()
        dp["db"], dp["cfg"], dp["access"] = db, cfg, access
        dp.include_routers(group.router, owner.router, buyer.router)
        await bot.set_my_commands([BotCommand(command="start", description="Начать"),
                                   BotCommand(command="my", description="Мои доступы"),
                                   BotCommand(command="admin", description="Панель владельца группы")],
                                  scope=BotCommandScopeAllPrivateChats())
        if cfg.demo_payments:
            logging.warning("DEMO_PAYMENTS=1: demo payment is ON. Never use this in production!")
        jobs = asyncio.create_task(access.run_jobs())
        logging.info("Bot @%s started", await access.username())
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        if jobs:
            jobs.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await jobs
        for c in (platega, crypto):
            if c:
                await c.close()
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
