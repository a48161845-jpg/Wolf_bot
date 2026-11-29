"""Команды администраторов."""
import asyncio

from aiogram import F, Router
from aiogram.exceptions import TelegramForbiddenError
from aiogram.types import Message

from .. import config
from .. import content as C
from ..db import db
from ..game import economy, inventory, state, users
from ..tg import register, reply, send
from ..util import GameError, normalize
from .targets import resolve_target

router = Router(name="admin")
MAX_AMOUNT = 1_000_000_000
SKIN_NAME_MAX = 32
BROADCAST_CHUNK_SIZE = 1900

RESOURCES = {word: code for code, words in {
    "dollars": "доллар|доллары|долларов",
    "keys": "ключ|ключи|ключей",
    "runes": "рун|руна|руны",
    "xp": "xp|опыт|опыта",
    "rings": "кольцо|кольца|колец",
    "marriage_xp": "брак|брака|браку|опытбрака|опыт брака",
    "firewood": "дерево|дрова|дров|древесина",
    "raw_meat": "мясо|сырое мясо|сыромясо|мяса",
    "cooked_meat": "готовое мясо|готовоемясо|приготовленное мясо",
    "weight": "вес|веса|кг",
    "bones": "кость|кости|костей|косточка|косточки|косточек",
    "larets": "ларец|ларцы|ларцов|ларца",
}.items() for word in words.split("|")}

USAGE = """🎁 ВЫДАЧА РЕСУРСОВ
————————————
• !выдать <кол-во> <ресурс> @username
• или ответом на сообщение игрока
• скин: !выдать скин <Имя> @username

💵 доллары, 🔑 ключи, 🀄 руны, ⭐ опыт (игроку и питомцу), 💍 кольца,
💞 опыт брака (обоим), 🪵 дрова, 🥩 мясо, 🍖 готовое мясо, ⚖️ вес,
🦴 кости, 🎁 ларцы. Отрицательное число — забрать."""


def is_admin(user_id: int) -> bool:
    return user_id in config.ADMIN_IDS or user_id in state.EXTRA_ADMINS


def require_admin(message: Message):
    if not is_admin(message.from_user.id):
        raise GameError("❌ Эта команда доступна только администраторам бота.")


@router.message(F.text.lower().startswith("!выдать"))
async def cmd_grant(message: Message):
    require_admin(message)
    target, args = await resolve_target(message, message.text.split()[1:])
    if target is None or len(args) < 2:
        raise GameError(USAGE)
    if args[0].lower() == "скин":
        skin = inventory.find_skin(" ".join(args[1:]))
        if skin is None:
            raise GameError(f"Неизвестный скин. Есть: {', '.join({**C.SKINS, **inventory.CUSTOM_SKINS})}")
        await reply(message, await db.write(target, economy.admin_grant_skin, target, skin))
        return
    try:
        amount = int(args[0])
    except ValueError:
        raise GameError("❌ Количество должно быть числом.") from None
    if abs(amount) > MAX_AMOUNT:
        raise GameError("❌ Слишком большое число.")
    resource = RESOURCES.get(normalize(" ".join(args[1:])))
    if resource is None:
        raise GameError(f"❌ Неизвестный ресурс.\n\n{USAGE}")
    user = await db.read(users.ensure_user, target)
    spouse = user["spouse_id"]
    await reply(message, await db.write(
        (target, spouse), economy.admin_grant, target, spouse, resource, amount))


@router.message(F.text.lower().startswith("!скин_стикер"))
async def cmd_sticker_skin(message: Message):
    require_admin(message)
    replied = message.reply_to_message
    args = message.text.split()[1:]
    if not replied or not replied.sticker or len(args) < 2:
        raise GameError("Ответьте на стикер: !скин_стикер <имя скина> @username")
    # адресат берётся из аргумента: реплай здесь занят стикером
    target_arg, name = args[-1], " ".join(args[:-1])
    if len(name) > SKIN_NAME_MAX or name in C.SKINS:
        raise GameError(f"Имя скина: до {SKIN_NAME_MAX} символов и не из базового набора.")
    if target_arg.startswith("@"):
        row = await db.read(users.find_by_username, target_arg)
        if row is None:
            raise GameError("Пользователь не найден.")
        target = row["user_id"]
    elif target_arg.isdecimal():
        target = int(target_arg)
    else:
        raise GameError("Последним укажите @username или ID игрока.")
    sticker = replied.sticker.file_id
    await db.write((), inventory.register_skin, name, sticker, message.from_user.id)
    inventory.CUSTOM_SKINS[name] = sticker
    await reply(message, f"🎭 Скин «{name}» сохранён.")
    await reply(message, await db.write(target, economy.admin_grant_skin, target, name))


@router.message(F.text.lower().startswith("!admin"))
async def cmd_admin(message: Message):
    user = message.from_user
    if user.id not in config.ADMIN_IDS:
        hint = "" if config.ADMIN_IDS else \
            f"\nДобавьте свой ID в переменную окружения ADMIN_IDS. Ваш ID: {user.id}"
        raise GameError("❌ Выдавать права может только владелец бота (ID из ADMIN_IDS)." + hint)
    await register(user)
    target, _ = await resolve_target(message, message.text.split()[1:])
    if target is None:
        raise GameError("Использование: !admin ID/@username (или ответом на сообщение)")
    await db.write(target, state.add_admin, target, user.id)
    state.EXTRA_ADMINS.add(target)
    await reply(message, f"✅ Пользователю {target} выданы права администратора.")
    await send(message.bot, target, "🛡 Вам выданы права администратора бота.")


_broadcasting = asyncio.Lock()


@router.message(F.text.lower().startswith("!рассылка"))
async def cmd_broadcast(message: Message):
    require_admin(message)
    text = message.text[len("!рассылка"):].strip()
    if not text:
        raise GameError("Использование: !рассылка <текст>")
    if _broadcasting.locked():
        raise GameError("Рассылка уже идёт.")
    async with _broadcasting:
        chats = await db.read(state.chat_ids)
        status = await reply(message, f"📣 Рассылаю в {len(chats)} чат(ов)...")
        sent = failed = 0
        chunks = [text[i:i + BROADCAST_CHUNK_SIZE]
                  for i in range(0, len(text), BROADCAST_CHUNK_SIZE)]
        for chat_id in chats:
            try:
                for index, chunk in enumerate(chunks):
                    body = f"📣 ОБЪЯВЛЕНИЕ\n————————————\n{chunk}" if index == 0 else chunk
                    await message.bot.send_message(chat_id, body)
                sent += 1
            except TelegramForbiddenError:  # бота удалили или заблокировали
                failed += 1
                await db.write((), state.forget_chat, chat_id)
            except Exception:
                failed += 1
            await asyncio.sleep(0.05)
        await status.edit_text(f"📣 Рассылка завершена: успешно {sent}, не удалось {failed}.")
