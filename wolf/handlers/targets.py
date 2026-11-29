"""Определение адресата команды: ответ на сообщение, @username или ID."""
from aiogram.types import Message

from ..db import db
from ..game import users
from ..tg import register
from ..util import GameError


async def resolve_target(message: Message, args: list[str]) -> tuple[int | None, list[str]]:
    """Возвращает (id адресата или None, остальные аргументы)."""
    last = args[-1] if args else ""
    if last.startswith("@"):
        row = await db.read(users.find_by_username, last)
        if row is None:
            raise GameError("Пользователь не найден (он должен хотя бы раз написать боту).")
        return row["user_id"], args[:-1]
    replied = message.reply_to_message
    if replied and replied.from_user and not replied.from_user.is_bot:
        await register(replied.from_user)
        return replied.from_user.id, args
    if last.isdigit() and len(last) >= 5:  # короткие числа — это количество, а не ID
        return int(last), args[:-1]
    return None, args
