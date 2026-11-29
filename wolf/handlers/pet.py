"""Экран волка, кормление, воскрешение, скины, переименование."""
from aiogram import F, Router
from aiogram.types import CallbackQuery, Message

from .. import content as C
from ..commands import command, flooding
from ..db import Tx, db
from ..game import inventory, pets, users
from ..game.state import Pending
from ..tg import Act, alert, btn, edit, kb, register, reply, respond, revive_kb
from ..util import GameError, tag, time_left
from . import naming

router = Router(name="pet")


def pet_text(pet: dict) -> str:
    if pet["level"] >= C.PET_MAX_LEVEL:
        level = f"{pet['level']} (МАКС.)"
    else:
        level = f"{pet['level']} ({pet['pet_xp']}/{pets.xp_needed(pet['level'])} XP)"
    text = (
        f"🐾 {pet['name']}\n————————————\n⭐ Уровень: {level}\n🎭 Скин: {pet['skin']}\n"
        f"⚖️ Вес: {pet['weight']:.1f} кг\n🥩 Сытость: {pets.satiety(pet)[0]}%\n"
        f"🦴 Косточки: {pet['bones']}\n"
        f"🪵 Дрова: {pet['firewood']:.2f}   🥩 Плоть: {pet['raw_meat']}   🍖 Готового мяса: {pet['cooked_meat']}")
    if pet["busy_until"]:
        loc = C.LOCATIONS.get(pet["busy_activity"])
        activity = f"{loc.icon} {loc.title}" if loc else (pet["busy_activity"] or "дела").replace("_", " ")
        text += f"\n\n⏳ Сейчас: {activity}\nОсвободится через {time_left(pet['busy_until'])}"
    return text


def pet_kb(uid: int, pet: dict):
    feed = [btn("🍖 Покормить", uid, "feed")] if pet["cooked_meat"] >= C.FEED_COOKED_MEAT_COST else []
    return kb(
        [btn("🌲 Лес", uid, "walk", "лес"), btn("🏹 Охота", uid, "walk", "охота")],
        [btn("🗺 Все места", uid, "places")],
        feed + [btn("🔥 Костёр", uid, "fire")],
        [btn("🎭 Скин", uid, "skins"), btn("⚔️ Арена", uid, "arena")],
        [btn(f"✏️ Сменить имя ({C.RENAME_COST_RUNES}🀄)", uid, "rename")],
        [btn("🔄 Обновить", uid, "pet"), btn("⬅ В профиль", uid, "profile")])


async def show_pet(message: Message, user_id: int, editing: bool = False, pet: dict | None = None):
    """Экран волка: приручение, смерть или обычное меню."""
    pet = pet or await db.read(pets.get, user_id)
    markup, prompt = None, False
    if pet is None or (not pet["alive"] and not pet["name"]):
        prompt = True
        text = ("🐾 У вас пока нет питомца. Придумайте имя вашему будущему волку и "
                "ОТВЕТЬТЕ РЕПЛАЕМ на это сообщение с именем.\n\n"
                "⚠️ Если у вас был волк, и мы его, к сожалению, потеряли, напишите — @n0irxs")
    elif not pet["alive"]:
        text = (f"Ваш питомец «{pet['name']}» мёртв. 💔\nМожно воскресить его за "
                f"{C.REVIVE_COST_RUNES} 🀄 рун, либо попрощаться и приручить нового.")
        markup = revive_kb(user_id)
    else:
        text, markup = pet_text(pet), pet_kb(user_id, pet)

    if editing:
        sent = await edit(message, text, markup)
    else:
        if markup and pet["alive"]:  # стикер скина отдельным сообщением сверху
            try:
                await message.bot.send_sticker(message.chat.id, inventory.sticker_for(pet["skin"]))
            except Exception:
                pass
        sent = await reply(message, text, markup)
    if prompt:
        await naming.set_pending(user_id, Pending("tame", sent.chat.id, sent.message_id))


@command("волк")
async def cmd_wolf(message: Message, key: str):
    await register(message.from_user)
    await show_pet(message, message.from_user.id)


@router.callback_query(Act("pet"))
async def cb_pet(callback: CallbackQuery):
    await alert(callback)
    await show_pet(callback.message, callback.from_user.id, editing=True)


def _look(tx: Tx, user_id: int | None, username: str | None):
    user = users.find_by_username(tx, username) if username else users.find_user(tx, user_id)
    return (user, pets.get(tx, user["user_id"])) if user else (None, None)


@router.message(F.text.lower().startswith("твой волк"))
async def cmd_other_wolf(message: Message):
    if flooding(message.from_user.id):
        return
    args = message.text.split()[2:]
    username = args[-1] if args and args[-1].startswith("@") else None
    target = message.reply_to_message.from_user if message.reply_to_message else None
    if username:
        user, pet = await db.read(_look, None, username)
    elif target:
        user, pet = await db.read(_look, target.id, None)
    else:
        raise GameError("Ответьте «твой волк» на сообщение игрока или напишите «твой волк @username».")
    if not user or not pet or not pet["name"]:
        raise GameError("У этого игрока ещё нет питомца.")
    owner = tag(user["display_name"], user["username"])
    if not pet["alive"]:
        await reply(message, f"🐾 Питомец игрока {owner} — «{pet['name']}» — мёртв. 💔")
        return
    await reply(message, f"👀 Питомец игрока {owner}:\n\n{pet_text(pet)}")


@router.callback_query(Act("feed"))
async def cb_feed(callback: CallbackQuery):
    uid = callback.from_user.id
    await alert(callback, await db.write(uid, pets.feed, uid))
    await show_pet(callback.message, uid, editing=True)


@router.callback_query(Act("revive"))
async def cb_revive(callback: CallbackQuery):
    uid = callback.from_user.id
    text = await db.write(uid, pets.revive, uid)
    await alert(callback, text)
    await show_pet(callback.message, uid, editing=True)


@router.callback_query(Act("norevive"))
async def cb_decline_revive(callback: CallbackQuery):
    uid = callback.from_user.id
    name = await db.write(uid, pets.decline_revive, uid)
    await respond(callback, f"Вы решили не воскрешать «{name}». Он отправляется в лучший мир... 💔")
    await show_pet(callback.message, uid)  # сразу предлагаем приручить нового


# ---------- скины ----------

async def skins_screen(user_id: int):
    def load(tx: Tx):
        return pets.require(tx, user_id, "Сначала приручите волка"), inventory.owned_skins(tx, user_id)
    pet, owned = await db.read(load)
    rows = []
    for name in dict.fromkeys((*C.SKINS, *inventory.CUSTOM_SKINS)):
        if name in owned:
            label = f"✅ {name} (надето)" if name == pet["skin"] else f"🐺 {name} (надеть)"
            rows.append([btn(label, user_id, "skin", inventory.skin_id(name))])
    rows.append([btn("⬅ Назад к питомцу", user_id, "pet")])
    text = (f"🎭 Ваши скины (сейчас: «{pet['skin']}»).\n"
            "Новые скины можно купить в 🏪 Магазине → 🐺 Скины.")
    return text, kb(*rows)


@router.callback_query(Act("skins"))
async def cb_skins(callback: CallbackQuery):
    await respond(callback, *await skins_screen(callback.from_user.id))


@router.callback_query(Act("skin"))
async def cb_wear_skin(callback: CallbackQuery, args: list):
    uid = callback.from_user.id
    name = inventory.skin_by_id(args[0])
    popup = await db.write(uid, inventory.wear_or_buy_skin, uid, name)
    text, markup = await skins_screen(uid)
    await respond(callback, text, markup, popup=popup)


# ---------- переименование ----------

@router.callback_query(Act("rename"))
async def cb_rename(callback: CallbackQuery):
    uid = callback.from_user.id

    def check(tx: Tx):
        user = users.ensure_user(tx, uid)
        pets.require(tx, uid, "Сначала приручите волка")
        if user["runes"] < C.RENAME_COST_RUNES:
            raise GameError(f"Недостаточно рун ({C.RENAME_COST_RUNES}🀄 нужно)")

    await db.read(check)
    await alert(callback)
    sent = await reply(callback.message, "✏️ Пришлите новое имя ОТВЕТОМ (реплаем) на это сообщение.")
    await naming.set_pending(uid, Pending("rename", sent.chat.id, sent.message_id))
