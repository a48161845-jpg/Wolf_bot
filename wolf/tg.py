"""Общие инструменты Telegram: кнопки, ответы, уведомления.

callback_data имеет вид "владелец:действие:аргументы", поэтому проверка
"чужой кнопки" не требует ни одного запроса к базе.
"""
import asyncio
import logging

from aiogram import Bot
from aiogram.client.session.middlewares.base import BaseRequestMiddleware
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiogram.filters import Filter
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from . import content as C
from .db import Note, db
from .game import users

log = logging.getLogger("wolf_bot")
ALERT_LIMIT = 200  # ограничение Telegram на текст всплывающего окна


def btn(text: str, owner: int, action: str, *args) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=":".join(map(str, (owner, action, *args))))


def kb(*rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[list(r) for r in rows if r])


def revive_kb(owner: int) -> InlineKeyboardMarkup:
    return kb([btn(f"✨ Воскресить ({C.REVIVE_COST_RUNES}🀄)", owner, "revive")],
              [btn("💔 Не воскрешать", owner, "norevive")])


class Act(Filter):
    """Фильтр кнопки по названию действия; аргументы попадают в args."""

    def __init__(self, *actions: str):
        self.actions = set(actions)

    async def __call__(self, callback: CallbackQuery):
        parts = (callback.data or "").split(":")
        if len(parts) >= 2 and parts[1] in self.actions:
            return {"action": parts[1], "args": parts[2:]}
        return False


async def register(user) -> dict:
    """Создаёт/обновляет игрока по объекту пользователя Telegram."""
    return await db.read(users.ensure_user, user.id, user.username or "", user.full_name)


async def reply(message: Message, text: str, markup=None, **kwargs) -> Message:
    try:
        return await message.reply(text, reply_markup=markup, **kwargs)
    except TelegramBadRequest:  # исходное сообщение удалено
        return await message.answer(text, reply_markup=markup, **kwargs)


async def edit(message, text: str, markup=None, parse_mode: str | None = None) -> Message | None:
    """Меняет сообщение бота; если нельзя — присылает новое."""
    if isinstance(message, Message):
        try:
            await message.edit_text(text, reply_markup=markup, parse_mode=parse_mode)
            return message
        except TelegramBadRequest as e:
            if "message is not modified" in str(e).lower():
                return message
    return await message.bot.send_message(message.chat.id, text, reply_markup=markup,
                                          parse_mode=parse_mode)


async def alert(callback: CallbackQuery, text: str | None = None, popup: bool = True):
    if text and len(text) > ALERT_LIMIT:
        text = text[:ALERT_LIMIT - 1] + "…"
    try:
        await callback.answer(text, show_alert=bool(text) and popup)
    except TelegramBadRequest:  # запрос устарел
        pass


async def respond(callback: CallbackQuery, text: str, markup=None, popup: str | None = None,
                  parse_mode: str | None = None):
    """Одновременно убирает «часики» на кнопке и обновляет экран."""
    await asyncio.gather(alert(callback, popup), edit(callback.message, text, markup, parse_mode))


async def send(bot: Bot, chat_id: int, text: str, markup=None) -> bool:
    try:
        await bot.send_message(chat_id, text, reply_markup=markup)
        return True
    except Exception as e:  # игрок не писал боту / заблокировал его / сбой сети
        log.info("Не доставлено в %s: %s", chat_id, e)
        return False


class Notifier:
    """Фоновая доставка уведомлений: игрок не ждёт, пока бот напишет другим."""

    def __init__(self, bot: Bot, concurrency: int = 10):
        self.bot = bot
        self._limit = asyncio.Semaphore(concurrency)
        self._tasks: set[asyncio.Task] = set()

    async def _deliver(self, notes: list[Note]):
        for note in notes:  # сообщения одной операции идут по порядку
            async with self._limit:
                await send(self.bot, note.user_id, note.text,
                           revive_kb(note.user_id) if note.revive else None)

    def __call__(self, notes: list[Note]):
        by_user: dict[int, list[Note]] = {}
        for note in notes:
            by_user.setdefault(note.user_id, []).append(note)
        for group in by_user.values():
            task = asyncio.create_task(self._deliver(group))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)


class RetryAfterMiddleware(BaseRequestMiddleware):
    """Если Telegram просит подождать (флуд-лимит) — ждём и повторяем один раз."""

    async def __call__(self, make_request, bot, method):
        try:
            return await make_request(bot, method)
        except TelegramRetryAfter as e:
            if e.retry_after > 10:
                raise
            await asyncio.sleep(e.retry_after)
            return await make_request(bot, method)
