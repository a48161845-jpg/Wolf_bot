"""Костёр: готовка мяса."""
import random

from .. import content as C
from ..db import Tx
from ..util import GameError, fmt_time, iso_in, now, parse_time
from . import inventory, pets, quests


def collect(tx: Tx, user_id: int, notify: bool = False) -> dict:
    """Забирает готовое мясо, если дожарилось, и возвращает актуального волка."""
    pet = pets.require(tx, user_id) if not notify else pets.get(tx, user_id)
    if pet and pet["cooking_until"] and parse_time(pet["cooking_until"]) <= now():
        pets.update(tx, user_id, cooking_until=None)
        pets.add(tx, user_id, cooked_meat=1)
        quests.progress(tx, user_id, "cook_meat", 1)
        if notify:
            tx.notify(user_id, "🍖 Мясо на костре готово! Получена 1 порция готового мяса.")
        pet = pets.get(tx, user_id)
    return pet


def cook(tx: Tx, user_id: int) -> str:
    pet = collect(tx, user_id)
    if pet["cooking_until"]:
        raise GameError("Мясо уже готовится на костре")
    if pet["firewood"] < C.CAMPFIRE_WOOD_MIN or pet["raw_meat"] < C.CAMPFIRE_MEAT_COST:
        raise GameError(f"Не хватает ресурсов! Нужны дрова 🪵 (остаток: {pet['firewood']:.2f}) "
                        f"и {C.CAMPFIRE_MEAT_COST} 🥩 плоти.")
    wood = round(min(random.uniform(*C.CAMPFIRE_WOOD_COST), pet["firewood"]), 2)
    wood = max(wood, C.CAMPFIRE_WOOD_MIN)
    pets.add(tx, user_id, firewood=-wood, raw_meat=-C.CAMPFIRE_MEAT_COST)
    pets.update(tx, user_id, cooking_until=iso_in(C.CAMPFIRE_COOK_SECONDS))
    return (f"🔥 Костёр разожжён! Потрачено {wood:.2f} 🪵. "
            f"Мясо будет готово через {fmt_time(C.CAMPFIRE_COOK_SECONDS)}")


def potion_cook(tx: Tx, user_id: int) -> str:
    pet = collect(tx, user_id)
    if pet["raw_meat"] < 1:
        raise GameError("Нет сырого мяса для готовки.")
    inventory.take_potion(tx, user_id, "cooking",
                          error="У вас нет зелья жарки. Купите его в магазине 🏪 → 🧪 Зелья.")
    pets.add(tx, user_id, raw_meat=-1, cooked_meat=C.POTION_COOKING_OUTPUT)
    quests.progress(tx, user_id, "cook_meat", C.POTION_COOKING_OUTPUT)
    return f"🧪🔥 Мгновенно получено {C.POTION_COOKING_OUTPUT} 🍖, дрова не потрачены."
