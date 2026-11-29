"""Походы: выбор места, соло / с зельем / вдвоём."""
import time

from aiogram import Router
from aiogram.types import CallbackQuery, Message

from .. import content as C
from ..commands import command
from ..db import Tx, db
from ..game import activities, inventory, pets, users
from ..tg import Act, alert, btn, edit, kb, register, reply, respond, send
from ..util import fmt_time, tag
from .pet import show_pet

router = Router(name="activities")


def _options(tx: Tx, user_id: int, key: str):
    user = users.ensure_user(tx, user_id)
    pet = pets.require_free(tx, user_id, "Питомец уже занят.")
    return user, pet, inventory.potion_counts(tx, user_id)


async def places_screen(user_id: int):
    pet = await db.read(pets.require_free, user_id, "Питомец уже занят.")
    lines, rows = ["🗺 КУДА ОТПРАВИТЬ ВОЛКА", "————————————"], []
    for loc in C.LOCATIONS.values():
        locked = pet["level"] < loc.min_level
        found = ", ".join("🧪" if r == "potion" else C.RESOURCES[r][0] for r in loc.loot)
        note = f"🔒 с {loc.min_level} ур." if locked else fmt_time(loc.seconds)
        lines.append(f"{loc.icon} {loc.title} — {note}\n     добыча: {found} ✨")
        if not locked:
            rows.append(btn(f"{loc.icon} {loc.title}", user_id, "walk", loc.key))
    pairs = [rows[i:i + 2] for i in range(0, len(rows), 2)]
    return "\n".join(lines), kb(*pairs, [btn("⬅ Назад к питомцу", user_id, "pet")])


async def go(user_id: int, key: str):
    """Либо сразу отправляет волка, либо возвращает меню выбора способа."""
    user, pet, potions = await db.read(_options, user_id, key)
    loc = C.LOCATIONS[key]
    married = bool(user["spouse_id"])
    speed, loot = potions.get("speed", 0) > 0, potions.get("loot", 0) > 0
    if pet["level"] >= loc.min_level and (married or speed or loot):
        first = [btn("🚶 Один", user_id, "go", key, "solo")]
        if married:
            first.append(btn("💞 Вместе", user_id, "go", key, "together"))
        rows = [first]
        if speed:
            rows.append([btn(f"🏃 Зелье скорости (-{C.POTION_SPEED_BONUS_PERCENT}% времени)",
                             user_id, "go", key, "speed")])
        if loot:
            rows.append([btn(f"🎒 Зелье добычи (+{C.POTION_LOOT_BONUS_PERCENT}%)",
                             user_id, "go", key, "loot")])
        rows.append([btn("⬅ Назад", user_id, "pet")])
        return None, (f"{loc.icon} {loc.title}: как идём?", kb(*rows))
    return await db.write(user_id, activities.start, user_id, key), None


@command("куда", "места", "прогулка", "поход")
async def cmd_places(message: Message, key: str):
    await register(message.from_user)
    await reply(message, *await places_screen(message.from_user.id))


@command(*C.LOCATIONS)
async def cmd_walk(message: Message, key: str):
    await register(message.from_user)
    text, menu = await go(message.from_user.id, key)
    await reply(message, *(menu or (text,)))


@router.callback_query(Act("places"))
async def cb_places(callback: CallbackQuery):
    await respond(callback, *await places_screen(callback.from_user.id))


@router.callback_query(Act("walk"))
async def cb_walk(callback: CallbackQuery, args: list):
    uid = callback.from_user.id
    text, menu = await go(uid, args[0])
    if menu:
        await respond(callback, *menu)
        return
    await alert(callback, text)
    await show_pet(callback.message, uid, editing=True)


@router.callback_query(Act("go"))
async def cb_go(callback: CallbackQuery, args: list):
    uid = callback.from_user.id
    key, mode = args
    if mode != "together":
        potion = None if mode == "solo" else mode
        await alert(callback, await db.write(uid, activities.start, uid, key, potion))
        await show_pet(callback.message, uid, editing=True)
        return

    user = await register(callback.from_user)
    spouse = user["spouse_id"] or 0
    await db.read(activities.check_pair, uid, spouse)
    loc = C.LOCATIONS[key]
    expires = int(time.time()) + C.JOINT_PROPOSAL_TTL_SEC
    invite = (f"💞 «{tag(user['display_name'], user['username'])}» предлагает вместе пойти: "
              f"{loc.icon} {loc.title}. Пойдёте?")
    markup = kb([btn("✅ Идти", spouse, "joint", 1, key, uid, expires),
                 btn("❌ Не идти", spouse, "joint", 0, key, uid, expires)])
    await alert(callback)
    # в личку; если партнёр не писал боту — в этот же чат
    sent = await send(callback.bot, spouse, invite, markup)
    if not sent and callback.message.chat.type != "private":
        sent = await send(callback.bot, callback.message.chat.id, invite, markup)
    await edit(callback.message,
               "💞 Предложение отправлено партнёру! Ожидайте ответа." if sent
               else "Не удалось отправить предложение: партнёр должен написать боту в личку.",
               kb([btn("⬅ Назад к питомцу", uid, "pet")]))


@router.callback_query(Act("joint"))
async def cb_joint(callback: CallbackQuery, args: list):
    uid = callback.from_user.id
    agreed, key, proposer, expires = args[0] == "1", args[1], int(args[2]), int(args[3])
    if time.time() > expires:
        await respond(callback, "⏰ Приглашение устарело.")
    elif not agreed:
        await respond(callback, "❌ Вы отказались идти вместе.")
        await send(callback.bot, proposer, "❌ Партнёр отказался идти вместе.")
    else:
        text = await db.write((uid, proposer), activities.start_joint, uid, proposer, key)
        await respond(callback, f"💞 Вы отправились вместе!\n\n{text}")
