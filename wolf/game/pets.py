"""Волк: сытость, опыт, кормление, смерть и воскрешение."""
import random
from datetime import timedelta

from .. import content as C
from ..db import Tx
from ..util import GameError, now, parse_time
from . import quests, users

NO_PET = "Сначала приручите волка (команда «волк»)."

# поля, освобождающие волка от любых занятий
FREE = dict(busy_until=None, busy_activity=None, joint_activity_bonus=0, pending_potion_loot=0,
            fight_opponent_id=None, fight_is_attacker=0, pending_potion_strength=0)


def get(tx: Tx, user_id: int) -> dict | None:
    return tx.one("SELECT * FROM pets WHERE user_id=?", (user_id,))


def require(tx: Tx, user_id: int, error: str = NO_PET) -> dict:
    pet = get(tx, user_id)
    if pet is None or not pet["alive"]:
        raise GameError(error)
    return pet


def require_free(tx: Tx, user_id: int, busy_error: str = "Ваш питомец сейчас занят.",
                 no_pet_error: str = NO_PET) -> dict:
    pet = require(tx, user_id, no_pet_error)
    if pet["busy_until"]:
        raise GameError(busy_error)
    return pet


def update(tx: Tx, user_id: int, **fields):
    sets = ", ".join(f"{k}=?" for k in fields)
    tx.execute(f"UPDATE pets SET {sets} WHERE user_id=?", (*fields.values(), user_id))


def add(tx: Tx, user_id: int, **deltas):
    """Меняет ресурсы волка на указанные величины."""
    for column, delta in deltas.items():
        assert column in C.PET_RESOURCES
        if not delta:
            continue
        floor = 1 if column == "weight" else 0
        expr = f"COALESCE({column},0)+?"
        if column in ("firewood", "weight"):
            expr = f"ROUND(CAST({expr} AS NUMERIC), 2)"
        tx.execute(
            f"UPDATE pets SET {column}=CASE WHEN {expr} < {floor} THEN {floor} ELSE {expr} END "
            "WHERE user_id=?", (delta, delta, user_id))


def satiety(pet: dict) -> tuple[int, str]:
    """(сытость сейчас, новая точка отсчёта) — записывать в базу нужно вместе."""
    current = now()
    if not pet["last_fed"]:
        return pet["satiety"], current.isoformat()
    last = parse_time(pet["last_fed"])
    decay = int(max(0.0, (current - last).total_seconds() / 3600) * C.SATIETY_DECAY_PER_HOUR)
    if decay <= 0:
        return pet["satiety"], pet["last_fed"]
    anchor = last + timedelta(hours=decay / C.SATIETY_DECAY_PER_HOUR)
    return max(0, pet["satiety"] - decay), anchor.isoformat()


def xp_needed(level: int) -> int:
    return level * C.XP_PER_LEVEL


def grant_xp(tx: Tx, user_id: int, amount: int):
    pet = get(tx, user_id)
    if pet is None or not pet["alive"] or pet["level"] >= C.PET_MAX_LEVEL or amount <= 0:
        return
    xp, level = pet["pet_xp"] + amount, pet["level"]
    while level < C.PET_MAX_LEVEL and xp >= xp_needed(level):
        xp -= xp_needed(level)
        level += 1
    if level >= C.PET_MAX_LEVEL:
        xp = 0
    update(tx, user_id, pet_xp=xp, level=level)
    if level > pet["level"]:
        quests.progress(tx, user_id, "pet_level_up", level - pet["level"])


def create(tx: Tx, user_id: int, name: str):
    fields = dict(
        name=name, alive=1, level=1, pet_xp=0, weight=C.PET_DEFAULT_WEIGHT, satiety=100, bones=0,
        firewood=0, raw_meat=0, cooked_meat=0, last_fed=now().isoformat(), starved_since=None,
        cooking_until=None, in_arena=0, **FREE)
    columns = ", ".join(["user_id", *fields])
    marks = ", ".join("?" * (len(fields) + 1))
    updates = ", ".join(f"{c}=excluded.{c}" for c in fields)
    tx.execute(f"INSERT INTO pets ({columns}) VALUES ({marks}) "
               f"ON CONFLICT (user_id) DO UPDATE SET {updates}", (user_id, *fields.values()))


def feed(tx: Tx, user_id: int) -> str:
    pet = require(tx, user_id, "Питомца нет")
    if pet["cooked_meat"] < C.FEED_COOKED_MEAT_COST:
        raise GameError("Нет готового мяса! Разведите костёр 🔥 и приготовьте еду.")
    current, _ = satiety(pet)
    if current >= C.FEED_MAX_SATIETY:
        raise GameError(f"Питомец не голоден (сытость {current}%) — кормить можно только "
                        f"при сытости меньше {C.FEED_MAX_SATIETY}%.")
    full = min(100, current + C.FEED_SATIETY_GAIN)
    gain = round(random.uniform(*C.FEED_WEIGHT_GAIN), 2)
    add(tx, user_id, cooked_meat=-C.FEED_COOKED_MEAT_COST, weight=gain)
    update(tx, user_id, satiety=full, last_fed=now().isoformat(), starved_since=None)
    quests.progress(tx, user_id, "feed_pet")
    return f"🍖 Сытость восстановлена до {full}%! Вес +{gain} кг"


def revive(tx: Tx, user_id: int) -> str:
    users.ensure_user(tx, user_id)
    pet = get(tx, user_id)
    if pet is None or not pet["name"]:
        raise GameError("Воскрешать некого. Напишите «волк».")
    if pet["alive"]:
        raise GameError("Питомец уже жив")
    users.spend(tx, user_id, f"Недостаточно рун ({C.REVIVE_COST_RUNES}🀄 нужно)",
                runes=C.REVIVE_COST_RUNES)
    update(tx, user_id, alive=1, satiety=50, weight=C.PET_DEFAULT_WEIGHT, starved_since=None,
           last_fed=now().isoformat(), cooking_until=None, in_arena=0, **FREE)
    return (f"✨ «{pet['name']}» восстал из мёртвых и снова с вами! "
            f"Вес восстановлен до {C.PET_DEFAULT_WEIGHT:.1f} кг.")


def decline_revive(tx: Tx, user_id: int) -> str:
    pet = get(tx, user_id)
    if pet is None or pet["alive"] or not pet["name"]:
        raise GameError("Эта кнопка уже неактуальна. Напишите «волк».")
    update(tx, user_id, name=None)
    return pet["name"]


# ---------- голод (вызывается фоном) ----------

def mark_starving(tx: Tx, user_id: int):
    pet = get(tx, user_id)
    if not pet or not pet["alive"] or pet["starved_since"] or satiety(pet)[0] > 0:
        return
    update(tx, user_id, starved_since=now().isoformat())
    tx.notify(user_id, f"⚠️ «{pet['name']}» голодает! Покормите его в течение "
                       f"{C.STARVE_GRACE_MIN_SEC // 3600} часов, иначе он может погибнуть.")


def check_death(tx: Tx, user_id: int):
    pet = get(tx, user_id)
    if not pet or not pet["alive"] or not pet["starved_since"]:
        return
    if satiety(pet)[0] > 0:
        update(tx, user_id, starved_since=None)
        return
    # срок для одной голодовки всегда один и тот же
    grace = random.Random(f"{user_id}|{pet['starved_since']}").randint(
        C.STARVE_GRACE_MIN_SEC, C.STARVE_GRACE_MAX_SEC)
    if (now() - parse_time(pet["starved_since"])).total_seconds() < grace:
        return
    fields = dict(alive=0, in_arena=0)
    # бой закроет фоновая задача и освободит соперника
    if pet["busy_activity"] not in (C.FIGHT_ACTIVITY, C.FIGHT_CHALLENGE_ACTIVITY):
        fields.update(FREE)
    update(tx, user_id, **fields)
    tx.notify(user_id, f"Ваш питомец «{pet['name']}» погиб от голода... 💔\n"
                       f"Желаете воскресить его?\nСтоимость: {C.REVIVE_COST_RUNES} рун 🀄", revive=True)
