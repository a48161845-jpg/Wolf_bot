"""Магазин и зелья."""
from aiogram import Router
from aiogram.types import CallbackQuery, Message

from .. import content as C
from ..commands import command
from ..db import db
from ..game import inventory, pets
from ..tg import Act, alert, btn, kb, register, reply, respond

router = Router(name="shop")
SHOP_TITLE = "🏪 Магазин — выберите раздел:"
CLOSED = "🚧 Пока нету. Этот раздел появится позже."


def main_kb(uid: int):
    return kb([btn("🐺 Скины", uid, "shop_skins")],
              [btn("🧪 Зелья", uid, "shop_potions")],
              [btn("💍 Кольца (брак)", uid, "shop_rings")],
              [btn("📛 Префикс — пока нету", uid, "closed")],
              [btn("🛡 Анти-таргет — пока нету", uid, "closed")],
              [btn("⬅ Назад в профиль", uid, "profile")])


def back(uid: int):
    return [btn("⬅ Назад в магазин", uid, "shop")]


async def potions_screen(uid: int):
    owned = await db.read(inventory.potion_counts, uid)
    lines = ["🧪 ЗЕЛЬЯ — покупаются за доллары:", ""]
    rows = []
    for kind, info in C.POTIONS.items():
        lines.append(f"{info['icon']} {info['title']}: {info['desc']}")
        rows.append([btn(f"{info['icon']} {info['title']} — {info['price']}💵 (есть: {owned.get(kind, 0)})",
                         uid, "buy_potion", kind)])
    return "\n".join(lines), kb(*rows, back(uid))


async def skins_screen(uid: int):
    owned = await db.read(inventory.owned_skins, uid)
    rows = [[btn(f"✅ {name} (куплен)" if name in owned else f"{name} — {price}💵",
                 uid, "buy_skin", inventory.skin_id(name))] for name, price in C.SKINS.items()]
    return "🐺 Скины питомца (нажмите, чтобы купить или надеть):", kb(*rows, back(uid))


@command("магазин")
async def cmd_shop(message: Message, key: str):
    await register(message.from_user)
    await reply(message, SHOP_TITLE, main_kb(message.from_user.id))


@command("зелья")
async def cmd_potions(message: Message, key: str):
    uid = message.from_user.id
    await register(message.from_user)
    await db.read(pets.require, uid)
    owned = await db.read(inventory.potion_counts, uid)
    lines = ["🧪 ЗЕЛЬЯ (инвентарь)", "————————————"]
    lines += [f"{i['icon']} {i['title']}: {owned.get(k, 0)} шт.\n   {i['desc']}"
              for k, i in C.POTIONS.items()]
    lines += ["", "Бот сам предложит нужное зелье перед походом, боем или на костре."]
    await reply(message, "\n".join(lines), kb([btn("🏪 В магазин зелий", uid, "shop_potions")],
                                             [btn("🐾 К питомцу", uid, "pet")]))


@router.callback_query(Act("shop"))
async def cb_shop(callback: CallbackQuery):
    await respond(callback, SHOP_TITLE, main_kb(callback.from_user.id))


@router.callback_query(Act("closed"))
async def cb_closed(callback: CallbackQuery):
    await alert(callback, CLOSED)


@router.callback_query(Act("shop_potions"))
async def cb_potions(callback: CallbackQuery):
    await respond(callback, *await potions_screen(callback.from_user.id))


@router.callback_query(Act("buy_potion"))
async def cb_buy_potion(callback: CallbackQuery, args: list):
    uid = callback.from_user.id
    popup = await db.write(uid, inventory.buy_potion, uid, args[0])
    text, markup = await potions_screen(uid)
    await respond(callback, text, markup, popup=popup)


@router.callback_query(Act("shop_skins"))
async def cb_skins(callback: CallbackQuery):
    await respond(callback, *await skins_screen(callback.from_user.id))


@router.callback_query(Act("buy_skin"))
async def cb_buy_skin(callback: CallbackQuery, args: list):
    uid = callback.from_user.id
    popup = await db.write(uid, inventory.wear_or_buy_skin, uid, inventory.skin_by_id(args[0]))
    text, markup = await skins_screen(uid)
    await respond(callback, text, markup, popup=popup)


@router.callback_query(Act("shop_rings"))
async def cb_rings(callback: CallbackQuery):
    uid = callback.from_user.id
    await respond(callback, "💍 Кольца нужны для брака (ответьте «пожениться» на сообщение игрока).",
                  kb([btn(f"💍 Купить кольцо — {C.RING_COST_DOLLARS}💵", uid, "buy_ring")], back(uid)))


@router.callback_query(Act("buy_ring"))
async def cb_buy_ring(callback: CallbackQuery):
    uid = callback.from_user.id
    await alert(callback, await db.write(uid, inventory.buy_ring, uid))
