from __future__ import annotations

import html
import logging
import re
from zoneinfo import ZoneInfo

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from askbot.admins import is_chat_admin
from askbot.config import Config
from askbot.db import Database, Question
from askbot.session import current_session_start, format_session_label

logger = logging.getLogger(__name__)
router = Router(name="export")


async def _chats_user_admins(bot: Bot, db: Database, user_id: int) -> list[tuple[int, str]]:
    """Return [(chat_id, title)] where user is admin in chats the bot knows."""
    async with db.conn.execute("SELECT chat_id, title FROM chats") as cur:
        rows = await cur.fetchall()
    result: list[tuple[int, str]] = []
    for row in rows:
        chat_id = row["chat_id"]
        if await is_chat_admin(bot, chat_id, user_id):
            result.append((chat_id, row["title"] or str(chat_id)))
    return result


def _build_markdown(
    chat_title: str,
    session_label: str,
    questions: list[Question],
) -> str:
    lines = [f"# Вопросы — {chat_title}", f"_Сессия: {session_label}_", ""]
    if not questions:
        lines.append("_Нет открытых вопросов._")
        return "\n".join(lines)
    for q in questions:
        author = "_анонимно_" if q.is_anon else q.author_name
        status_mark = " ✅" if q.status == "resolved" else ""
        lines.append(f"## #{q.seq_no} · {author}{status_mark}")
        lines.append("")
        lines.append(q.text)
        lines.append("")
    return "\n".join(lines)


_FILENAME_BAD_CHARS = re.compile(r'[\\/:*?"<>|\s]+')


def _sanitize_filename(title: str, chat_id: int) -> str:
    cleaned = _FILENAME_BAD_CHARS.sub("_", title).strip("_")
    cleaned = cleaned[:40]
    return cleaned or f"chat_{abs(chat_id)}"


def _resolve_button(question_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Разобран", callback_data=f"resolve:{question_id}")]
        ]
    )


def _chat_pick_keyboard(chats: list[tuple[int, str]]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=title, callback_data=f"export_chat:{cid}")]
        for cid, title in chats
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def _do_export(
    bot: Bot,
    db: Database,
    config: Config,
    user_chat_id: int,
    source_chat_id: int,
    source_chat_title: str,
) -> None:
    tz = await db.get_chat_timezone(source_chat_id) or config.default_timezone
    session_start = current_session_start(tz)
    questions = await db.list_questions(source_chat_id, session_start, include_resolved=False)
    label = format_session_label(session_start, tz)

    md = _build_markdown(source_chat_title, label, questions)
    local_start = session_start.astimezone(ZoneInfo(tz))
    filename = f"{_sanitize_filename(source_chat_title, source_chat_id)}_{local_start.strftime('%Y-%m-%d')}.md"
    await bot.send_document(
        user_chat_id,
        BufferedInputFile(md.encode("utf-8"), filename=filename),
        caption=f"<b>{source_chat_title}</b>\nСессия: {label}\nОткрытых вопросов: {len(questions)}",
    )

    if not questions:
        return
    for q in questions:
        author_html = "<i>анонимно</i>" if q.is_anon else html.escape(q.author_name)
        text_html = html.escape(q.text)
        body = (
            f"<b>#{q.seq_no}</b> · {author_html}\n"
            f"<blockquote expandable>{text_html}</blockquote>"
        )
        await bot.send_message(user_chat_id, body, reply_markup=_resolve_button(q.id))


@router.message(Command("export"), F.chat.type == ChatType.PRIVATE)
async def export_cmd(message: Message, bot: Bot, db: Database, config: Config) -> None:
    if message.from_user is None:
        return
    chats = await _chats_user_admins(bot, db, message.from_user.id)
    if not chats:
        await message.reply(
            "Не нашёл чатов, где ты админ и куда я добавлен. "
            "Добавь меня в чат и выдай админ-права."
        )
        return
    if len(chats) == 1:
        cid, title = chats[0]
        await _do_export(bot, db, config, message.chat.id, cid, title)
        return
    await message.reply(
        "Выбери чат для выгрузки:",
        reply_markup=_chat_pick_keyboard(chats),
    )


@router.message(Command("export"))
async def export_in_group(message: Message) -> None:
    await message.reply("Эту команду нужно вызывать в личке со мной.")


@router.callback_query(F.data.startswith("export_chat:"))
async def on_pick_chat(
    callback: CallbackQuery, bot: Bot, db: Database, config: Config
) -> None:
    if callback.from_user is None or callback.message is None or callback.data is None:
        return
    chat_id = int(callback.data.split(":", 1)[1])
    if not await is_chat_admin(bot, chat_id, callback.from_user.id):
        await callback.answer("Ты больше не админ этого чата.", show_alert=True)
        return
    async with db.conn.execute(
        "SELECT title FROM chats WHERE chat_id = ?", (chat_id,)
    ) as cur:
        row = await cur.fetchone()
    title = (row["title"] if row else None) or str(chat_id)
    await callback.answer()
    await _do_export(bot, db, config, callback.message.chat.id, chat_id, title)
