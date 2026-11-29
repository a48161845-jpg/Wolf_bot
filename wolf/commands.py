"""Текстовые команды без «/»: один быстрый поиск по словарю вместо десятков фильтров."""
import time

from aiogram import Router
from aiogram.filters import Filter
from aiogram.types import Message

from .util import normalize

router = Router(name="text_commands")
COMMANDS: dict = {}
FLOOD_INTERVAL = 0.7  # не чаще одной команды за это время от одного игрока
_last: dict[int, float] = {}


def command(*words: str):
    def decorator(func):
        for word in words:
            COMMANDS[normalize(word)] = func
        return func
    return decorator


class KnownCommand(Filter):
    async def __call__(self, message: Message):
        if not message.text or not message.from_user or message.from_user.is_bot:
            return False
        key = normalize(message.text)
        handler = COMMANDS.get(key)
        return {"handler": handler, "key": key} if handler else False


def flooding(user_id: int) -> bool:
    now = time.monotonic()
    if now - _last.get(user_id, 0) < FLOOD_INTERVAL:
        return True
    _last[user_id] = now
    return False


@router.message(KnownCommand())
async def dispatch(message: Message, handler, key: str):
    if not flooding(message.from_user.id):
        await handler(message, key)
