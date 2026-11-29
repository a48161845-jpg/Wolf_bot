"""!передать <кол-во> <ресурс> @username"""
from aiogram import F, Router
from aiogram.types import Message

from ..db import db
from ..game import economy
from ..tg import register, reply
from ..util import GameError, normalize
from .targets import resolve_target

router = Router(name="transfer")
MAX_AMOUNT = 1_000_000_000

RESOURCES = {word: code for code, words in {
    "raw_meat": "мясо|сырое мясо|мяса|сыромясо",
    "firewood": "дерево|дрова|дров|древесина",
    "cooked_meat": "готовое мясо|готовоемясо|приготовленное мясо",
    "runes": "руна|руны|рун",
    "keys": "ключ|ключи|ключей",
    "rings": "кольцо|кольца|колец",
    "dollars": "доллар|доллары|долларов|доллара",
}.items() for word in words.split("|")}

POTION_WORDS = {word: code for code, words in {
    "strength": "сила|силы|силу", "speed": "скорость|скорости",
    "loot": "добыча|добычи|добычу", "cooking": "жарка|жарки|жарку",
}.items() for word in words.split("|")}

USAGE = """🔁 ПЕРЕДАЧА РЕСУРСОВ
————————————
• !передать <кол-во> <ресурс> @username
• или ответом на сообщение игрока

🥩 мясо, 🪵 дрова, 🍖 готовое мясо, 🀄 руны, 🔑 ключи, 💍 кольца, 💵 доллары,
🧪 зелье <сила/скорость/добыча/жарка>

Пример: !передать 1 зелье силы @friend"""


def parse_resource(words: list[str]) -> str:
    phrase = normalize(" ".join(words))
    first, _, rest = phrase.partition(" ")
    if first in ("зелье", "зелья", "зелий") and rest in POTION_WORDS:
        return "potion:" + POTION_WORDS[rest]
    if phrase in RESOURCES:
        return RESOURCES[phrase]
    raise GameError(f"❌ Неизвестный ресурс «{phrase}».\n\n{USAGE}")


@router.message(F.text.lower().startswith("!передать"))
async def cmd_transfer(message: Message):
    await register(message.from_user)
    uid = message.from_user.id
    target, args = await resolve_target(message, message.text.split()[1:])
    if target is None or len(args) < 2:
        raise GameError(USAGE)
    if target == uid:
        raise GameError("❌ Нельзя передать ресурсы самому себе.")
    if not args[0].isdecimal() or not 0 < int(args[0]) <= MAX_AMOUNT:
        raise GameError("❌ Количество должно быть целым числом больше нуля.")
    resource = parse_resource(args[1:])
    await reply(message, await db.write(
        (uid, target), economy.transfer, uid, target, resource, int(args[0])))
