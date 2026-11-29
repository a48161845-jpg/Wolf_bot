"""Приём и подтверждение имени питомца."""
import html
import re
import time

from aiogram import F, Router
from aiogram.filters import Filter
from aiogram.types import CallbackQuery, Message

from .. import content as C
from ..commands import COMMANDS
from ..db import Tx, db
from ..game import pets, state, users
from ..game.state import PENDING, Pending
from ..tg import Act, btn, kb, reply, respond
from ..util import GameError, normalize

reply_router = Router(name="naming_reply")
router = Router(name="naming")
fallback_router = Router(name="naming_fallback")
NUDGE_COOLDOWN = 120
_nudged: dict[int, float] = {}
STALE = "Это подтверждение уже неактуально. Напишите «волк»."


async def set_pending(user_id: int, pending: Pending | None):
    await db.write(user_id, state.save_pending, user_id, pending)
    if pending:
        PENDING[user_id] = pending
    else:
        PENDING.pop(user_id, None)


def clean_name(raw: str) -> str:
    name = re.sub(r"[\u0000-\u001f\u007f\u200b-\u200f\u2028-\u202e\ufeff]", " ", raw)
    return re.sub(r"\s+", " ", name).strip()[:C.PET_NAME_MAX].strip()


class NameReply(Filter):
    """Ответ именно на запрос имени (проверка только по памяти)."""

    async def __call__(self, message: Message):
        user = message.from_user
        pending = user and PENDING.get(user.id)
        replied = message.reply_to_message
        if not pending or not replied or not message.text or message.text.startswith(("/", "!")):
            return False
        if not replied.from_user or replied.from_user.id != message.bot.id:
            return False
        if pending.chat_id and pending.chat_id != message.chat.id:
            return False
        if pending.msg_id and pending.msg_id != replied.message_id:
            return False
        return {"pending": pending}


@reply_router.message(NameReply())
async def receive_name(message: Message, pending: Pending):
    uid = message.from_user.id
    name = clean_name(message.text)
    if not name:
        raise GameError("Имя не может быть пустым. Попробуйте ещё раз.")
    safe = html.escape(name)
    if pending.action == "rename":
        question = (f"✏️ Переименовать питомца в «<b>{safe}</b>»?\n"
                    f"С вас спишется {C.RENAME_COST_RUNES} 🀄 рун.")
    else:
        question = f"🐺 Назвать питомца «<b>{safe}</b>»?"
    buttons = [[btn("✅ Да, это имя", uid, "name_ok"), btn("✏️ Другое", uid, "name_redo")]]
    if pending.action == "rename":
        buttons.append([btn("✖ Отмена", uid, "name_cancel")])
    sent = await reply(message, question + "\n\nПодтвердите кнопкой или ответьте другим именем.",
                       kb(*buttons), parse_mode="HTML")
    await set_pending(uid, Pending(pending.action, sent.chat.id, sent.message_id, name))


def _current(user_id: int, message_id: int) -> Pending:
    pending = PENDING.get(user_id)
    if not pending or (pending.msg_id and pending.msg_id != message_id):
        raise GameError(STALE)
    return pending


def _apply_name(tx: Tx, user_id: int, action: str, name: str):
    users.ensure_user(tx, user_id)
    if action == "tame":
        pet = pets.get(tx, user_id)
        if pet and pet["alive"]:
            raise GameError("У вас уже есть живой питомец.")
        pets.create(tx, user_id, name)
    else:
        pets.require(tx, user_id, "Сначала приручите волка")
        users.spend(tx, user_id, "Недостаточно рун.", runes=C.RENAME_COST_RUNES)
        pets.update(tx, user_id, name=name)
    state.save_pending(tx, user_id, None)


@router.callback_query(Act("name_ok"))
async def cb_name_ok(callback: CallbackQuery):
    from .pet import show_pet
    uid = callback.from_user.id
    pending = _current(uid, callback.message.message_id)
    if not pending.name:
        raise GameError(STALE)
    await db.write(uid, _apply_name, uid, pending.action, pending.name)
    PENDING.pop(uid, None)
    if pending.action == "tame":
        await respond(callback, f"🐺 Питомец «{pending.name}» успешно приручён!")
        await show_pet(callback.message, uid)
    else:
        await respond(callback, f"✅ Питомца теперь зовут «{pending.name}»")


@router.callback_query(Act("name_redo"))
async def cb_name_redo(callback: CallbackQuery):
    uid = callback.from_user.id
    pending = _current(uid, callback.message.message_id)
    await set_pending(uid, Pending(pending.action, callback.message.chat.id, callback.message.message_id))
    await respond(callback, "✏️ Хорошо. Пришлите другое имя ОТВЕТОМ (реплаем) на это сообщение.")


@router.callback_query(Act("name_cancel"))
async def cb_name_cancel(callback: CallbackQuery):
    uid = callback.from_user.id
    _current(uid, callback.message.message_id)
    await set_pending(uid, None)
    await respond(callback, "✖ Переименование отменено. Руны не списаны.")


@fallback_router.message(F.chat.type == "private", F.text)
async def nudge(message: Message):
    """В личке напоминаем, что имя нужно прислать реплаем."""
    uid = message.from_user.id
    if uid not in PENDING or message.text.startswith(("/", "!")) or normalize(message.text) in COMMANDS:
        return
    if time.monotonic() - _nudged.get(uid, -NUDGE_COOLDOWN) >= NUDGE_COOLDOWN:
        _nudged[uid] = time.monotonic()
        await reply(message, "Пожалуйста, ответьте (реплаем) на сообщение бота с запросом имени.")
