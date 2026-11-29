"""Походы волка: отправка и возвращение с добычей."""
import random

from .. import content as C
from ..db import Tx
from ..util import GameError, fmt_time, iso_in, now, parse_time
from . import inventory, pets, quests, users

LOOT_NAMES = {"raw_meat": "Добыто плоти", "firewood": "Добыто дров", "bones": "Найдено косточек",
              "runes": "Найдено рун", "keys": "Найдено ключей", "larets": "Найден ларец"}
BOOSTED = ("raw_meat", "firewood", "bones")           # усиливаются зельем и совместным походом
HALVED = ("raw_meat", "firewood", "runes", "keys")    # теряются наполовину при бегстве от стаи
HUNGER_CUT = ("raw_meat", "firewood")                 # уменьшаются у голодного волка


def start(tx: Tx, user_id: int, key: str, potion: str | None = None, joint: bool = False) -> str:
    loc = C.LOCATIONS.get(key)
    if loc is None:
        raise GameError("Такого места нет")
    pet = pets.require_free(tx, user_id, "Питомец уже занят.")
    if pet["level"] < loc.min_level:
        raise GameError(f"🔒 {loc.title} открывается с {loc.min_level} уровня волка.")
    duration = loc.seconds
    extra = []
    if joint:
        duration = duration * (100 - C.JOINT_SPEED_BONUS_PERCENT) // 100
        extra.append(f"💞 Вместе: быстрее, +{C.JOINT_XP_BONUS_PERCENT}% опыта "
                     f"и +{C.JOINT_LOOT_BONUS_PERCENT}% добычи")
    if potion:
        inventory.take_potion(tx, user_id, potion)
        if potion == "speed":
            duration = duration * (100 - C.POTION_SPEED_BONUS_PERCENT) // 100
        extra.append(f"🧪 {C.POTIONS[potion]['title']} использовано")
    value, anchor = pets.satiety(pet)
    pets.update(tx, user_id, satiety=value, last_fed=anchor, busy_until=iso_in(duration),
                busy_activity=key, joint_activity_bonus=int(joint),
                pending_potion_loot=int(potion == "loot"))
    if key == "лес":
        quests.progress(tx, user_id, "send_forest")
    elif key == "охота":
        quests.progress(tx, user_id, "send_hunt")
        quests.progress(tx, user_id, "hunt_3_times")
    return "\n".join([f"{loc.icon} «{pet['name']}» отправился: {loc.title}",
                      f"Вернётся через {fmt_time(duration)}", *extra])


def check_pair(tx: Tx, user_id: int, spouse_id: int):
    user = users.ensure_user(tx, user_id)
    if user["spouse_id"] != spouse_id:
        raise GameError("Вы больше не состоите в браке друг с другом.")
    pets.require_free(tx, user_id, "Ваш питомец занят.", "У вас нет живого питомца.")
    pets.require_free(tx, spouse_id, "Питомец вашей пары сейчас занят.",
                      "У вашей пары нет живого питомца.")


def start_joint(tx: Tx, partner_id: int, proposer_id: int, key: str) -> str:
    check_pair(tx, partner_id, proposer_id)
    tx.notify(proposer_id, "💞 Партнёр согласился!\n" + start(tx, proposer_id, key, joint=True))
    return start(tx, partner_id, key, joint=True)


def _roll(loc: C.Location) -> dict:
    loot = {}
    for resource, (chance, low, high) in loc.loot.items():
        if random.random() >= chance:
            continue
        if resource == "firewood":
            loot[resource] = round(random.uniform(low, high), 2)
        else:
            loot[resource] = random.randint(int(low), int(high))
    return loot


def _scale(loot: dict, resources, factor: float):
    for r in resources:
        if r in loot:
            loot[r] = round(loot[r] * factor, 2) if r == "firewood" else round(loot[r] * factor)


def finish(tx: Tx, user_id: int):
    """Закрывает завершившийся поход: добыча, вес, сытость и освобождение — одной транзакцией."""
    pet = pets.get(tx, user_id)
    if not pet or not pet["busy_until"] or parse_time(pet["busy_until"]) > now():
        return
    if pet["busy_activity"] in (C.FIGHT_ACTIVITY, C.FIGHT_CHALLENGE_ACTIVITY):
        return
    if not pet["alive"]:
        pets.update(tx, user_id, **pets.FREE)
        return
    loc = C.LOCATIONS.get(pet["busy_activity"]) or C.LOCATIONS["лес"]
    value, anchor = pets.satiety(pet)
    loot = _roll(loc)
    xp = random.randint(*loc.xp)
    if pet["joint_activity_bonus"]:
        xp = int(xp * (1 + C.JOINT_XP_BONUS_PERCENT / 100))
        _scale(loot, BOOSTED, 1 + C.JOINT_LOOT_BONUS_PERCENT / 100)
    if pet["pending_potion_loot"]:
        _scale(loot, BOOSTED, 1 + C.POTION_LOOT_BONUS_PERCENT / 100)
    hungry = value < C.LOW_SATIETY_THRESHOLD
    if hungry:
        _scale(loot, HUNGER_CUT, 1 - C.LOW_SATIETY_PENALTY_PERCENT / 100)
    weight_loss = random.uniform(*loc.weight_loss)
    new_satiety = max(0, value - random.randint(5, 15))
    ambush, bones_spent = "", 0
    if random.random() < loc.ambush:
        if pet["bones"] >= C.AMBUSH_BONES_COST:
            bones_spent = C.AMBUSH_BONES_COST
            weight_loss += C.AMBUSH_EXTRA_WEIGHT_LOSS_DEFENDED
            ambush = (f"\n\n🐺 На обратном пути напала стая! Питомец потратил {bones_spent} 🦴, "
                      "отбился и сохранил всю добычу.")
        else:
            _scale(loot, HALVED, 0.5)
            new_satiety = max(0, new_satiety - 10)
            weight_loss += C.AMBUSH_EXTRA_WEIGHT_LOSS_FLED
            ambush = ("\n\n🐺 На обратном пути напала стая! Косточек не хватило — часть добычи "
                      "потеряна, а бегство отняло силы.")
            if random.random() < C.AMBUSH_DEATH_CHANCE_IF_FAIL:
                pets.update(tx, user_id, alive=0, in_arena=0, **pets.FREE)
                tx.notify(user_id, f"💔 Ваш питомец «{pet['name']}» погиб в стычке со стаей.\n\n"
                          f"Вы можете воскресить его за {C.REVIVE_COST_RUNES} 🀄 рун.", revive=True)
                return

    pets.update(tx, user_id, satiety=new_satiety, last_fed=anchor, **pets.FREE)
    pets.add(tx, user_id, weight=-round(weight_loss, 2), firewood=loot.get("firewood", 0),
             raw_meat=loot.get("raw_meat", 0), bones=loot.get("bones", 0) - bones_spent)
    for resource in ("runes", "keys", "larets"):
        if loot.get(resource):
            users.give(tx, user_id, **{resource: loot[resource]})
    lines = [f"🐺 Ваш «{pet['name']}» вернулся {loc.back}!"]
    for resource, amount in loot.items():
        if not amount:
            continue
        if resource == "potion":
            kind = random.choice(list(C.POTIONS))
            inventory.add_potion(tx, user_id, kind, amount)
            lines.append(f"Найдено: 🧪 {C.POTIONS[kind]['title']}")
        else:
            lines.append(f"{LOOT_NAMES[resource]}: {amount:g} {C.RESOURCES[resource][0]}")
    lines.append(f"Опыт питомца: +{xp} ✨")
    if pet["pending_potion_loot"]:
        lines.append(f"🧪🎒 Зелье добычи сработало (+{C.POTION_LOOT_BONUS_PERCENT}%)")
    if hungry:
        lines.append(f"⚠️ Низкая сытость — мяса и дров меньше на {C.LOW_SATIETY_PENALTY_PERCENT}%")
    lines.append(f"Потеря веса: -{weight_loss:.2f} кг ⚖️")
    tx.notify(user_id, "\n".join(lines) + ambush)
    pets.grant_xp(tx, user_id, xp)
    if loot.get("bones"):
        quests.progress(tx, user_id, "collect_bones_5", loot["bones"])
