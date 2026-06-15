from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from askbot.config import Config
from askbot.db import Database
from askbot.session import current_session_start

logger = logging.getLogger(__name__)
router = Router(name="ask")

_GROUP_TYPES = {ChatType.GROUP, ChatType.SUPERGROUP}


def _author_display_name(message: Message) -> str:
    user = message.from_user
    if user is None:
        return "unknown"
    if user.username:
        return f"@{user.username}"
    full = " ".join(p for p in (user.first_name, user.last_name) if p)
    return full or str(user.id)


async def _handle_ask(
    message: Message,
    command: CommandObject,
    db: Database,
    config: Config,
    is_anon: bool,
) -> None:
    if message.chat.type not in _GROUP_TYPES:
        await message.reply("Эту команду нужно вызывать в групповом чате.")
        return
    text = (command.args or "").strip()
    if not text:
        cmd = "/ask_anon" if is_anon else "/ask"
        await message.reply(f"Использование: <code>{cmd} текст вопроса</code>")
        return
    if message.from_user is None:
        return

    tz = await db.upsert_chat(
        message.chat.id, message.chat.title or "", config.default_timezone
    )
    session_start = current_session_start(tz)
    question = await db.add_question(
        chat_id=message.chat.id,
        session_start_utc=session_start,
        author_id=message.from_user.id,
        author_name=_author_display_name(message),
        is_anon=is_anon,
        text=text,
    )
    label = "анонимный вопрос" if is_anon else "вопрос"
    await message.reply(f"Записал {label} #{question.seq_no} текущей недели.")


@router.message(Command("ask"))
async def ask(message: Message, command: CommandObject, db: Database, config: Config) -> None:
    await _handle_ask(message, command, db, config, is_anon=False)


@router.message(Command("ask_anon"))
async def ask_anon(message: Message, command: CommandObject, db: Database, config: Config) -> None:
    await _handle_ask(message, command, db, config, is_anon=True)
