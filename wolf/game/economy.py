"""Передача ресурсов между игроками и административная выдача."""
from .. import content as C
from ..db import Tx
from ..util import GameError, tag
from . import inventory, pets, users


def transfer(tx: Tx, sender_id: int, target_id: int, resource: str, amount: int) -> str:
    sender = users.ensure_user(tx, sender_id)
    target = users.find_user(tx, target_id)
    if target is None:
        raise GameError("Этот игрок ещё не пользовался ботом.")
    if resource.startswith("potion:"):
        kind = resource.split(":")[1]
        label = f"{C.POTIONS[kind]['icon']} {C.POTIONS[kind]['title']}"
        inventory.take_potion(tx, sender_id, kind, amount, "❌ У вас недостаточно этого зелья.")
        inventory.add_potion(tx, target_id, kind, amount)
        what = f"{amount} × {label}"
    else:
        icon, name = C.RESOURCES[resource]
        error = f"❌ У вас недостаточно ресурса «{name}»."
        if resource in C.PET_RESOURCES:
            pet = pets.require(tx, sender_id, "❌ У вас нет живого питомца.")
            pets.require(tx, target_id, "❌ У получателя нет живого питомца.")
            if pet[resource] < amount:
                raise GameError(error)
            pets.add(tx, sender_id, **{resource: -amount})
            pets.add(tx, target_id, **{resource: amount})
        else:
            users.spend(tx, sender_id, error, **{resource: amount})
            users.give(tx, target_id, **{resource: amount})
        what = f"{amount} {icon} {name}"
    sender_tag = tag(sender["display_name"], sender["username"])
    tx.notify(target_id, f"🎁 {sender_tag} передал(а) вам {what}!")
    return f"✅ {sender_tag} передал(а) {what} игроку {tag(target['display_name'], target['username'])}."


def admin_grant(tx: Tx, target_id: int, spouse_id: int | None, resource: str, amount: int) -> str:
    target = users.ensure_user(tx, target_id)
    icon, name = C.RESOURCES[resource]
    if resource in C.PET_RESOURCES:
        pets.require(tx, target_id, "❌ У игрока нет живого питомца.")
        pets.add(tx, target_id, **{resource: amount})
    elif resource == "marriage_xp":
        users.give(tx, target_id, marriage_xp=amount)
        if spouse_id and target["spouse_id"] == spouse_id:
            users.give(tx, spouse_id, marriage_xp=amount)
    else:
        users.give(tx, target_id, **{resource: amount})
        if resource == "xp":
            pets.grant_xp(tx, target_id, amount)  # опыт получает и волк
    tx.notify(target_id, f"🎁 Администратор изменил ваш баланс: {amount:+d} {icon} {name}")
    username = f"@{target['username']}" if target["username"] else "—"
    return (f"✅ ВЫДАЧА ВЫПОЛНЕНА\n————————————\n👤 Игрок: {username}\n🆔 ID: {target_id}\n"
            f"📦 Ресурс: {icon} {name}\n➕ Количество: {amount}")


def admin_grant_skin(tx: Tx, target_id: int, skin: str) -> str:
    users.ensure_user(tx, target_id)
    pets.require(tx, target_id, "У игрока нет живого питомца.")
    inventory.grant_skin(tx, target_id, skin)
    pets.update(tx, target_id, skin=skin)
    tx.notify(target_id, f"🎭 Администратор выдал вам скин «{skin}»!")
    return f"✅ Установлен скин «{skin}» игроку {target_id} (в собственность навсегда)"
