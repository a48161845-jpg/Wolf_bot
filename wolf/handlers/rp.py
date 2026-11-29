"""РП-команды: «обнять» ответом на сообщение или «обнять @username»."""
from aiogram import Router
from aiogram.filters import Command, Filter
from aiogram.types import Message

from .. import content as C
from ..commands import command, flooding
from ..db import db
from ..game import users
from ..tg import reply
from ..util import GameError, normalize, tag

router = Router(name="rp")
ACTIONS = {normalize(k): (k, *v) for k, v in C.RP_ACTIONS.items()}


async def perform(message: Message, key: str, username: str | None = None):
    original, verb, emoji = ACTIONS[key]
    actor = message.from_user
    if username:
        row = await db.read(users.find_by_username, username)
        if row is None:
            raise GameError(f"Не нашёл игрока {username} — возможно, он ещё не писал боту.")
        target_id, target = row["user_id"], tag(row["display_name"], row["username"])
    elif message.reply_to_message:
        user = message.reply_to_message.from_user
        target_id, target = user.id, tag(user.full_name, user.username)
    else:
        await reply(message, f"Ответьте словом «{original}» на сообщение игрока или напишите "
                             f"«{original} @username» {emoji}\nСписок: /rphelp")
        return
    if target_id == actor.id:
        raise GameError(f"{emoji} Нельзя сделать это самому себе!")
    await reply(message, f"{emoji} {tag(actor.full_name, actor.username)} {verb} {target}!")


command(*ACTIONS)(perform)


class TaggedAction(Filter):
    async def __call__(self, message: Message):
        parts = (message.text or "").split()
        if len(parts) < 2 or not parts[-1].startswith("@") or not message.from_user:
            return False
        key = normalize(" ".join(parts[:-1]))
        return {"key": key, "username": parts[-1]} if key in ACTIONS else False


@router.message(TaggedAction())
async def tagged(message: Message, key: str, username: str):
    if not flooding(message.from_user.id):
        await perform(message, key, username)


@router.message(Command("rphelp"))
async def cmd_rphelp(message: Message):
    lines = ["🎭 РП-КОМАНДЫ", "————————————",
             "Ответьте словом на сообщение игрока или напишите «команда @username»:", ""]
    lines += [f"{emoji} {key}" for key, (_, emoji) in C.RP_ACTIONS.items()]
    await reply(message, "\n".join(lines))
