from aiogram import Router
from aiogram.types import CallbackQuery, Message

from .. import content as C
from ..commands import command
from ..db import Tx, db
from ..game import campfire, inventory
from ..tg import Act, btn, kb, register, reply, respond
from ..util import fmt_time, time_left

router = Router(name="campfire")


def _load(tx: Tx, user_id: int):
    return campfire.collect(tx, user_id), inventory.potion_counts(tx, user_id).get("cooking", 0)


async def screen(user_id: int):
    pet, potions = await db.write(user_id, _load, user_id)
    lines = ["🔥 Костёр", "————————————", f"🪵 Дрова: {pet['firewood']:.2f}",
             f"🥩 Плоть: {pet['raw_meat']}", f"🍖 Готовое мясо: {pet['cooked_meat']}", ""]
    if pet["cooking_until"]:
        lines.append(f"♨️ Мясо жарится (осталось {time_left(pet['cooking_until'])})")
    else:
        low, high = C.CAMPFIRE_WOOD_COST
        lines.append(f"На 1 порцию: {C.CAMPFIRE_MEAT_COST} 🥩 и {low}–{high:g} 🪵 (случайно). "
                     f"Жарится {fmt_time(C.CAMPFIRE_COOK_SECONDS)}.")
    rows = [[btn("🔥 Готовить мясо", user_id, "cook"), btn("🔄 Обновить", user_id, "fire")]]
    if potions:
        rows.append([btn(f"🧪 Зелье жарки ({potions} шт.): 1🥩→{C.POTION_COOKING_OUTPUT}🍖",
                         user_id, "potion_cook")])
    rows.append([btn("⬅ Назад к питомцу", user_id, "pet")])
    return "\n".join(lines), kb(*rows)


@command("костер")
async def cmd_campfire(message: Message, key: str):
    await register(message.from_user)
    await reply(message, *await screen(message.from_user.id))


@router.callback_query(Act("fire"))
async def cb_campfire(callback: CallbackQuery):
    await respond(callback, *await screen(callback.from_user.id))


@router.callback_query(Act("cook", "potion_cook"))
async def cb_cook(callback: CallbackQuery, action: str):
    uid = callback.from_user.id
    func = campfire.cook if action == "cook" else campfire.potion_cook
    popup = await db.write(uid, func, uid)
    text, markup = await screen(uid)
    await respond(callback, text, markup, popup=popup)
