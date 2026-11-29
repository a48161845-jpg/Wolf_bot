"""Профиль, задания, бонус."""
from aiogram import Router
from aiogram.types import CallbackQuery, Message

from .. import content as C
from ..commands import command
from ..db import Tx, db
from ..game import minigames, pets, quests, users
from ..tg import Act, alert, btn, kb, register, reply, respond

router = Router(name="profile")


def rank_title(level: int) -> str:
    return next((name for threshold, name in reversed(C.RANKS) if level >= threshold), C.RANKS[0][1])


def _load(tx: Tx, tg_user):
    user = users.ensure_user(tx, tg_user.id, tg_user.username or "", tg_user.full_name)
    spouse = users.find_user(tx, user["spouse_id"]) if user["spouse_id"] else None
    return user, pets.get(tx, tg_user.id), spouse


async def profile_screen(tg_user):
    user, pet, spouse = await db.read(_load, tg_user)
    rank, pet_line = "Смертный", "нет 🐾"
    if pet and pet["alive"]:
        pet_line, rank = f"{pet['name']} (ур. {pet['level']})", rank_title(pet["level"])
    elif pet and pet["name"]:
        pet_line = f"{pet['name']} — 💔 погиб"
    spouse_line = f"💍 {spouse['display_name']}" if spouse else "нет"
    text = (
        "👤 ПРОФИЛЬ ИГРОКА 💬\n\n"
        f"▫️ Имя: {user['display_name']}\n▪️ ID: {user['user_id']}\n"
        f"▫️ Регистрация: {user['registered_at']}\n▪️ Ранг игрока: {rank}\n▫️ Пара: {spouse_line}\n"
        "————————————\n💰 БАЛАНС:\n"
        f"💵 Доллары: {user['dollars']}\n🔑 Ключи: {user['keys']}\n🀄 Руны: {user['runes']}\n"
        f"⭐ Опыт: {user['xp']}\n💍 Кольца: {user['rings']}\n🎁 Ларцы: {user['larets']}\n"
        f"————————————\n🐺 Питомец — {pet_line}")
    uid = tg_user.id
    markup = kb(
        [btn("🎁 Бонус", uid, "bonus"), btn("🐾 Волк", uid, "pet"), btn("🎯 Квесты", uid, "quests")],
        [btn("🔑 Лабиринт", uid, "maze"), btn("🎁 Ларец", uid, "larets")],
        [btn("🏪 Магазин", uid, "shop")] + ([btn("💍 Брак", uid, "marriage")] if spouse else []))
    return text, markup


@command("профиль", "стая")
async def cmd_profile(message: Message, key: str):
    await reply(message, *await profile_screen(message.from_user))


@router.callback_query(Act("profile"))
async def cb_profile(callback: CallbackQuery):
    await respond(callback, *await profile_screen(callback.from_user))


async def quests_screen(user_id: int) -> str:
    lines = ["🎯 З А Д А Н И Я", "《 📅 Ежедневные задания 》", ""]
    for quest, progress, done in await db.write(user_id, quests.overview, user_id):
        target = quest["target"]
        value = min(progress, target)
        filled = round(value / target * 10)
        lines += [f"{'✅' if done else '▫️'} {quest['title']}",
                  f"   {'▓' * filled}{'░' * (10 - filled)} {value:g}/{target}",
                  f"   🏆 Награда: {quests.reward_str(quest['reward'])}"]
    lines += ["", "Новый набор заданий выпадает раз в 24 часа."]
    return "\n".join(lines)


@command("квесты", "задания")
async def cmd_quests(message: Message, key: str):
    await register(message.from_user)
    await reply(message, await quests_screen(message.from_user.id))


@router.callback_query(Act("quests"))
async def cb_quests(callback: CallbackQuery):
    uid = callback.from_user.id
    await respond(callback, await quests_screen(uid), kb([btn("⬅ Назад в профиль", uid, "profile")]))


@command("бонус", "подарок")
async def cmd_bonus(message: Message, key: str):
    await register(message.from_user)
    await reply(message, await db.write(message.from_user.id, minigames.claim_bonus, message.from_user.id))


@router.callback_query(Act("bonus"))
async def cb_bonus(callback: CallbackQuery):
    uid = callback.from_user.id
    await alert(callback, await db.write(uid, minigames.claim_bonus, uid))
