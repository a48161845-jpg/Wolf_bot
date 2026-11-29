"""Защита кнопок и учёт чатов."""
import asyncio
import logging
import time

from aiogram import BaseMiddleware

from .db import db
from .game import state
from .tg import alert

log = logging.getLogger("wolf_bot")
CHAT_REFRESH_SEC = 6 * 3600


class CallbackGuard(BaseMiddleware):
    """1) чужие кнопки не нажимаются; 2) пока нажатие игрока обрабатывается,
    повторные клики отклоняются и не копятся в очереди."""

    def __init__(self):
        self._busy: set[int] = set()

    async def __call__(self, handler, callback, data):
        user_id = callback.from_user.id
        owner, _, _ = (callback.data or "").partition(":")
        if not owner.isdigit() or callback.message is None:
            return await alert(callback, "Это меню устарело. Напишите «профиль» или «волк».")
        if int(owner) != user_id:
            return await alert(callback, "🚫 Это меню другого игрока! Откройте своё: «профиль» или «волк».")
        if user_id in self._busy:
            return await alert(callback, "⏳ Секунду, обрабатываю…", popup=False)
        self._busy.add(user_id)
        try:
            return await handler(callback, data)
        finally:
            self._busy.discard(user_id)


class KnownChats(BaseMiddleware):
    """Запоминает чаты для рассылки: в базу пишет редко и в фоне."""

    def __init__(self):
        self._seen: dict[int, float] = {}
        self._tasks: set[asyncio.Task] = set()

    async def _save(self, chat):
        try:
            title = chat.title or chat.full_name or chat.username or str(chat.id)
            await db.write((), state.save_chat, chat.id, chat.type, title)
        except Exception as e:
            self._seen.pop(chat.id, None)
            log.warning("Не удалось сохранить чат %s: %s", chat.id, e)

    def _remember(self, chat):
        now = time.monotonic()
        last = self._seen.get(chat.id)
        if last is None or now - last > CHAT_REFRESH_SEC:
            self._seen[chat.id] = now
            task = asyncio.create_task(self._save(chat))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

    async def __call__(self, handler, message, data):
        self._remember(message.chat)
        return await handler(message, data)

    async def on_callback(self, handler, callback, data):
        if callback.message is not None:
            self._remember(callback.message.chat)
        return await handler(callback, data)
