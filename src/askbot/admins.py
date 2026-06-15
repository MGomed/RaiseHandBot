from __future__ import annotations

import logging
import time

from aiogram import Bot
from aiogram.enums import ChatMemberStatus

logger = logging.getLogger(__name__)

_CACHE_TTL_SECONDS = 60
_cache: dict[int, tuple[float, set[int]]] = {}

_ADMIN_STATUSES = {ChatMemberStatus.CREATOR, ChatMemberStatus.ADMINISTRATOR}


async def get_chat_admin_ids(bot: Bot, chat_id: int) -> set[int]:
    now = time.time()
    cached = _cache.get(chat_id)
    if cached and now - cached[0] < _CACHE_TTL_SECONDS:
        return cached[1]
    try:
        admins = await bot.get_chat_administrators(chat_id)
    except Exception as exc:
        logger.warning("Failed to fetch admins for %s: %s", chat_id, exc)
        return cached[1] if cached else set()
    ids = {a.user.id for a in admins if a.status in _ADMIN_STATUSES}
    _cache[chat_id] = (now, ids)
    return ids


async def is_chat_admin(bot: Bot, chat_id: int, user_id: int) -> bool:
    return user_id in await get_chat_admin_ids(bot, chat_id)
