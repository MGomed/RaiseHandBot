from __future__ import annotations

import logging

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery

from askbot.admins import is_chat_admin
from askbot.db import Database

logger = logging.getLogger(__name__)
router = Router(name="resolve")


@router.callback_query(F.data.startswith("resolve:"))
async def on_resolve(callback: CallbackQuery, bot: Bot, db: Database) -> None:
    if callback.from_user is None or callback.data is None or callback.message is None:
        return
    try:
        question_id = int(callback.data.split(":", 1)[1])
    except ValueError:
        await callback.answer("Кривой callback.", show_alert=True)
        return

    question = await db.get_question(question_id)
    if question is None:
        await callback.answer("Вопрос не найден.", show_alert=True)
        return
    if not await is_chat_admin(bot, question.chat_id, callback.from_user.id):
        await callback.answer("Только админ этого чата может закрывать вопросы.", show_alert=True)
        return
    if question.status == "resolved":
        await callback.answer("Уже разобран.")
        return

    await db.mark_resolved(question_id)
    await callback.answer("Отмечено как разобранный.")
    try:
        original_text = callback.message.html_text or callback.message.text or ""
        await callback.message.edit_text(
            f"{original_text}\n\n<i>✅ Разобран</i>",
            reply_markup=None,
        )
    except Exception as exc:
        logger.warning("Failed to edit message: %s", exc)
