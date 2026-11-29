"""Арена и вызовы на бой."""
from aiogram import Router
from aiogram.types import CallbackQuery, Message

from .. import content as C
from ..commands import command
from ..db import Tx, db
from ..game import fights, inventory, pets
from ..tg import Act, alert, btn, edit, kb, register, reply, respond, send
from ..util import GameError, fmt_time
from .pet import show_pet

router = Router(name="fights")


async def arena_screen(user_id: int):
    pet, rows = await db.read(fights.opponents, user_id)
    buttons = [[btn(f"⚔️ {o['name']} (ур. {o['level']}) — {o['display_name']}", user_id,
                    "attack", o["user_id"])] for o in rows]
    toggle = "🚪 Выйти с арены" if pet["in_arena"] else "🚩 Войти на арену"
    buttons += [[btn(toggle, user_id, "arena_toggle")],
                [btn("🔄 Обновить", user_id, "arena"), btn("⬅ К питомцу", user_id, "pet")]]
    text = "⚔️ АРЕНА — выберите соперника:" if rows else (
        "⚔️ Арена пуста — пока никто не вошёл.\nНажмите «🚩 Войти на арену», чтобы появиться там.")
    return text, kb(*buttons)


def _can_fight(tx: Tx, attacker: int, defender: int) -> int:
    pets.require_free(tx, attacker)
    pets.require_free(tx, defender, "Питомец соперника сейчас занят.", "У соперника нет живого питомца.")
    return inventory.potion_counts(tx, attacker).get("strength", 0)


def choice_kb(user_id: int, target: int):
    return kb([btn("⚔️ Обычный бой", user_id, "dofight", target, 0)],
              [btn(f"💪 С зельем силы (+{C.POTION_STRENGTH_BONUS_PERCENT}%)",
                   user_id, "dofight", target, 1)])


async def launch(bot, chat, attacker_id: int, defender_id: int, potion: bool) -> str:
    """Создаёт вызов и доставляет его сопернику (в личку, иначе в чат)."""
    ids = (attacker_id, defender_id)
    attacker, defender = await db.write(ids, fights.challenge, attacker_id, defender_id, potion)
    wait = fmt_time(C.FIGHT_CHALLENGE_TIMEOUT_SECONDS)
    text = (f"⚔️ Волк «{attacker['name']}» вызывает вашего «{defender['name']}» на бой!\n"
            f"У вас есть {wait}, чтобы ответить.")
    markup = kb([btn("✅ Принять бой", defender_id, "fight", 1, attacker_id),
                 btn("❌ Отклонить", defender_id, "fight", 0, attacker_id)])
    delivered = await send(bot, defender_id, text, markup)
    if not delivered and chat.type != "private":
        delivered = await send(bot, chat.id, text, markup)
    if not delivered:
        await db.write(ids, fights.cancel, attacker_id, defender_id)
        return "Не удалось доставить вызов: соперник должен написать боту в личку."
    potion_note = "🧪💪 Зелье силы активировано!\n" if potion else ""
    return f"{potion_note}⚔️ Вызов «{defender['name']}» отправлен! Ждём ответа (до {wait})."


@command("арена")
async def cmd_arena(message: Message, key: str):
    await register(message.from_user)
    await reply(message, *await arena_screen(message.from_user.id))


@command("бой", "драка", "сразиться")
async def cmd_fight(message: Message, key: str):
    uid = message.from_user.id
    await register(message.from_user)
    target = message.reply_to_message.from_user if message.reply_to_message else None
    if target is None or target.is_bot:
        raise GameError("Ответьте словом «бой» на сообщение того, с кем хотите сразиться ⚔️")
    if target.id == uid:
        raise GameError("Нельзя биться со своим же волком 😅")
    if await db.read(_can_fight, uid, target.id):
        await reply(message, f"⚔️ Как сразиться с {target.full_name}?", choice_kb(uid, target.id))
        return
    await reply(message, await launch(message.bot, message.chat, uid, target.id, False))


@router.callback_query(Act("arena"))
async def cb_arena(callback: CallbackQuery):
    await respond(callback, *await arena_screen(callback.from_user.id))


@router.callback_query(Act("arena_toggle"))
async def cb_arena_toggle(callback: CallbackQuery):
    uid = callback.from_user.id
    inside = await db.write(uid, fights.toggle_arena, uid)
    popup = "🚩 Вы вошли на арену!" if inside else "🚪 Вы покинули арену."
    pet = await db.read(pets.require, uid)
    if pet["busy_until"]:
        await alert(callback, popup)
        await show_pet(callback.message, uid, editing=True)
        return
    text, markup = await arena_screen(uid)
    await respond(callback, text, markup, popup=popup)


@router.callback_query(Act("attack"))
async def cb_attack(callback: CallbackQuery, args: list):
    uid, target = callback.from_user.id, int(args[0])
    if await db.read(_can_fight, uid, target):
        await respond(callback, "⚔️ Как сразиться?", choice_kb(uid, target))
        return
    await alert(callback, await launch(callback.bot, callback.message.chat, uid, target, False))
    await show_pet(callback.message, uid, editing=True)


@router.callback_query(Act("dofight"))
async def cb_do_fight(callback: CallbackQuery, args: list):
    uid, target, potion = callback.from_user.id, int(args[0]), args[1] == "1"
    result = await launch(callback.bot, callback.message.chat, uid, target, potion)
    await alert(callback)
    await edit(callback.message, result, kb([btn("🐾 К питомцу", uid, "pet")]))


@router.callback_query(Act("fight"))
async def cb_answer_fight(callback: CallbackQuery, args: list):
    uid, accepted, attacker = callback.from_user.id, args[0] == "1", int(args[1])
    ids = (uid, attacker)
    if accepted:
        await db.write(ids, fights.accept, attacker, uid)
        await respond(callback, f"⚔️ Вы приняли бой! Итог через {fmt_time(C.FIGHT_DURATION_SECONDS)}.")
    else:
        await db.write(ids, fights.cancel, attacker, uid, "❌ Соперник отклонил ваш вызов на бой.")
        await respond(callback, "❌ Вы отклонили вызов.")
