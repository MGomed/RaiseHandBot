from __future__ import annotations

import logging

from aiogram import Bot, Router
from aiogram.enums import ChatType
from aiogram.filters import ChatMemberUpdatedFilter, IS_NOT_MEMBER, MEMBER, ADMINISTRATOR
from aiogram.types import ChatMemberUpdated

from askbot.config import Config
from askbot.db import Database

logger = logging.getLogger(__name__)
router = Router(name="chat_lifecycle")


WELCOME_TEXT = (
    "<b>AskBot подключен.</b>\n\n"
    "Я собираю вопросы участников чата для еженедельного созвона.\n\n"
    "<b>Для всех:</b>\n"
    "• <code>/ask вопрос</code> — задать вопрос (имя видно)\n"
    "• <code>/ask_anon вопрос</code> — задать вопрос анонимно\n\n"
    "<b>Для админов</b> (админы группы автоматически админы бота):\n"
    "• <code>/export</code> в личке со мной — выгрузка вопросов текущей недели\n\n"
    "Сессия — одна календарная неделя (с понедельника 00:00)."
)


@router.my_chat_member(
    ChatMemberUpdatedFilter(
        member_status_changed=(IS_NOT_MEMBER | MEMBER) >> (MEMBER | ADMINISTRATOR)
    )
)
async def on_bot_added(
    event: ChatMemberUpdated,
    bot: Bot,
    db: Database,
    config: Config,
) -> None:
    chat = event.chat
    if chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return
    await db.upsert_chat(chat.id, chat.title or "", config.default_timezone)
    logger.info("Bot added to chat %s (%s)", chat.id, chat.title)
    try:
        await bot.send_message(chat.id, WELCOME_TEXT)
    except Exception as exc:
        logger.warning("Failed to send welcome to %s: %s", chat.id, exc)
