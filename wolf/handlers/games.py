"""Лабиринт и ларец."""
from aiogram import Router
from aiogram.types import CallbackQuery, Message

from .. import content as C
from ..commands import command
from ..db import db
from ..game import minigames
from ..tg import Act, btn, kb, register, reply, respond

router = Router(name="games")


def maze_kb(uid: int):
    return kb([btn(label, uid, "move", key) for key, label in C.MAZE_DIRECTIONS.items()],
              [btn("🏳 Сдаться", uid, "maze_quit")])


def done_kb(uid: int):
    return kb([btn("🔁 Ещё раз", uid, "maze"), btn("⬅ В профиль", uid, "profile")])


@router.callback_query(Act("maze"))
async def cb_maze(callback: CallbackQuery):
    uid = callback.from_user.id
    await respond(callback, await db.write(uid, minigames.maze_open, uid), maze_kb(uid))


@router.callback_query(Act("move"))
async def cb_move(callback: CallbackQuery, args: list):
    uid = callback.from_user.id
    text, over = await db.write(uid, minigames.maze_move, uid, args[0])
    await respond(callback, text, done_kb(uid) if over else maze_kb(uid))


@router.callback_query(Act("maze_quit"))
async def cb_maze_quit(callback: CallbackQuery):
    uid = callback.from_user.id
    await respond(callback, await db.write(uid, minigames.maze_quit, uid), done_kb(uid))


async def larets_screen(tg_user):
    user = await register(tg_user)
    uid = tg_user.id
    text = (f"🎁 ЛАРЕЦ\n————————————\nУ вас: {user['larets']} 🎁 ларцов, {user['keys']} 🔑 ключей\n"
            f"Открытие: {C.LARETS_OPEN_KEY_COST} 🔑 + 1 🎁.\n\n"
            "Ларец — редкая находка (лабиринт, древние руины или администратор).")
    rows = []
    if user["larets_pending"] or (user["larets"] >= 1 and user["keys"] >= C.LARETS_OPEN_KEY_COST):
        rows.append([btn("🎁 Открыть ларец", uid, "larets_open")])
    rows.append([btn("⬅ Назад в профиль", uid, "profile")])
    return text, kb(*rows)


@command("ларец")
async def cmd_larets(message: Message, key: str):
    await reply(message, *await larets_screen(message.from_user))


@router.callback_query(Act("larets"))
async def cb_larets(callback: CallbackQuery):
    await respond(callback, *await larets_screen(callback.from_user))


@router.callback_query(Act("larets_open"))
async def cb_larets_open(callback: CallbackQuery):
    uid = callback.from_user.id
    await db.write(uid, minigames.larets_open, uid)
    cells = [btn("❓", uid, "larets_pick", i) for i in range(9)]
    await respond(callback, "🎁 Выберите одну из 9 ячеек:", kb(cells[:3], cells[3:6], cells[6:]))


@router.callback_query(Act("larets_pick"))
async def cb_larets_pick(callback: CallbackQuery):
    uid = callback.from_user.id
    await respond(callback, await db.write(uid, minigames.larets_pick, uid),
                  kb([btn("🎁 К ларцам", uid, "larets")]))
