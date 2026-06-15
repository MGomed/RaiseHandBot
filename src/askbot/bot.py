from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import (
    BotCommand,
    BotCommandScopeAllGroupChats,
    BotCommandScopeAllPrivateChats,
)

from askbot.config import Config, load_config
from askbot.db import Database
from askbot.handlers import ask, chat_lifecycle, export, resolve

logger = logging.getLogger(__name__)


GROUP_COMMANDS = [
    BotCommand(command="ask", description="Задать вопрос"),
    BotCommand(command="ask_anon", description="Задать вопрос анонимно"),
]

PRIVATE_COMMANDS = [
    BotCommand(command="export", description="Выгрузить вопросы текущей недели"),
]


async def setup_commands(bot: Bot) -> None:
    await bot.set_my_commands(GROUP_COMMANDS, scope=BotCommandScopeAllGroupChats())
    await bot.set_my_commands(PRIVATE_COMMANDS, scope=BotCommandScopeAllPrivateChats())


def build_dispatcher(db: Database, config: Config) -> Dispatcher:
    dp = Dispatcher()
    dp["db"] = db
    dp["config"] = config

    dp.include_router(chat_lifecycle.router)
    dp.include_router(ask.router)
    dp.include_router(export.router)
    dp.include_router(resolve.router)
    return dp


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    config = load_config()
    db = Database(config.db_path)
    await db.connect()

    bot = Bot(
        token=config.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = build_dispatcher(db, config)

    try:
        await setup_commands(bot)
        logger.info("Starting polling")
        await dp.start_polling(bot)
    finally:
        await db.close()
        await bot.session.close()


def run() -> None:
    asyncio.run(main())
