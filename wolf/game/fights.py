"""Арена и бои: вызов -> согласие -> бой 30 минут -> результат."""
import random

from .. import content as C
from ..db import Tx
from ..util import GameError, fmt_time, iso_in, now, parse_time
from . import inventory, pets, quests

RELEASE = dict(busy_until=None, busy_activity=None, fight_opponent_id=None,
               fight_is_attacker=0, pending_potion_strength=0)


def opponents(tx: Tx, user_id: int) -> tuple[dict, list[dict]]:
    pet = pets.require_free(tx, user_id, "Питомец занят.")
    rows = tx.all(
        "SELECT p.user_id, p.name, p.level, u.display_name FROM pets p "
        "JOIN users u ON u.user_id = p.user_id "
        "WHERE p.alive=1 AND p.in_arena=1 AND p.user_id != ? AND p.busy_until IS NULL "
        "ORDER BY RANDOM() LIMIT 8", (user_id,))
    return pet, rows


def toggle_arena(tx: Tx, user_id: int) -> bool:
    pet = pets.require(tx, user_id, "Сначала приручите волка")
    state = not pet["in_arena"]
    pets.update(tx, user_id, in_arena=int(state))
    return state


def challenge(tx: Tx, attacker_id: int, defender_id: int, potion: bool = False) -> tuple[dict, dict]:
    if attacker_id == defender_id:
        raise GameError("Нельзя биться со своим же волком 😅")
    attacker = pets.require_free(tx, attacker_id)
    defender = pets.require_free(tx, defender_id, "Питомец соперника сейчас занят.",
                                 "У соперника нет живого питомца.")
    if potion:
        inventory.take_potion(tx, attacker_id, "strength")
    until = iso_in(C.FIGHT_CHALLENGE_TIMEOUT_SECONDS)
    for me, other, is_attacker in ((attacker_id, defender_id, 1), (defender_id, attacker_id, 0)):
        pets.update(tx, me, busy_until=until, busy_activity=C.FIGHT_CHALLENGE_ACTIVITY,
                    fight_opponent_id=other, fight_is_attacker=is_attacker,
                    pending_potion_strength=int(potion and is_attacker))
    return attacker, defender


def _pending(tx: Tx, attacker_id: int, defender_id: int) -> tuple[dict, dict]:
    attacker, defender = pets.get(tx, attacker_id), pets.get(tx, defender_id)
    for me, other in ((attacker, defender_id), (defender, attacker_id)):
        if (not me or not me["alive"] or me["busy_activity"] != C.FIGHT_CHALLENGE_ACTIVITY
                or me["fight_opponent_id"] != other or parse_time(me["busy_until"]) <= now()):
            raise GameError("Этот вызов уже неактуален.")
    return attacker, defender


def accept(tx: Tx, attacker_id: int, defender_id: int):
    _, defender = _pending(tx, attacker_id, defender_id)
    until = iso_in(C.FIGHT_DURATION_SECONDS)
    for user_id in (attacker_id, defender_id):
        pets.update(tx, user_id, busy_until=until, busy_activity=C.FIGHT_ACTIVITY)
    tx.notify(attacker_id, f"⚔️ «{defender['name']}» принял ваш вызов! Итог будет известен через "
                           f"{fmt_time(C.FIGHT_DURATION_SECONDS)}.")


def cancel(tx: Tx, attacker_id: int, defender_id: int, attacker_text: str | None = None):
    """Снимает несостоявшийся вызов и возвращает зелье силы."""
    attacker = pets.get(tx, attacker_id)
    if not attacker or attacker["fight_opponent_id"] != defender_id \
            or attacker["busy_activity"] != C.FIGHT_CHALLENGE_ACTIVITY:
        raise GameError("Этот вызов уже неактуален.")
    if attacker["pending_potion_strength"]:
        inventory.add_potion(tx, attacker_id, "strength")
    pets.update(tx, attacker_id, **RELEASE)
    defender = pets.get(tx, defender_id)
    if defender and defender["fight_opponent_id"] == attacker_id:
        pets.update(tx, defender_id, **RELEASE)
    if attacker_text:
        tx.notify(attacker_id, attacker_text)


def _power(pet: dict) -> float:
    power = pet["weight"] * 1.5 + pets.satiety(pet)[0] * 0.3 + pet["level"] * 8 + random.uniform(0, 10)
    if pet["pending_potion_strength"]:
        power *= 1 + C.POTION_STRENGTH_BONUS_PERCENT / 100
    return power


def finish(tx: Tx, user_id: int, opponent_id: int | None):
    """Закрывает истёкший вызов или бой (фоновая задача)."""
    pet = pets.get(tx, user_id)
    if not pet or not pet["busy_until"] or parse_time(pet["busy_until"]) > now() \
            or pet["fight_opponent_id"] != opponent_id:
        return
    activity = pet["busy_activity"]
    other = pets.get(tx, opponent_id) if opponent_id else None
    linked = bool(other and other["fight_opponent_id"] == user_id and other["busy_activity"] == activity)
    if not pet["fight_is_attacker"]:
        # защитника освобождает запись атакующего; здесь только страховка
        if not linked:
            pets.update(tx, user_id, **RELEASE)
        return
    if activity == C.FIGHT_CHALLENGE_ACTIVITY:
        cancel(tx, user_id, opponent_id, "⏰ Соперник не ответил на вызов вовремя — бой отменён.")
        return
    if not linked or not pet["alive"] or not other["alive"]:
        pets.update(tx, user_id, **RELEASE)
        if linked:
            pets.update(tx, opponent_id, **RELEASE)
        for uid in (user_id, opponent_id):
            tx.notify(uid, "⚔️ Соперник выбыл — бой отменён.")
        return

    power_a, power_b = _power(pet), _power(other)
    attacker_wins = random.random() < power_a / (power_a + power_b)
    loser_loss = 0
    for fighter, uid, won in ((pet, user_id, attacker_wins), (other, opponent_id, not attacker_wins)):
        loss = random.randint(5, 12)
        loser_loss = loser_loss if won else loss
        value, anchor = pets.satiety(fighter)
        pets.update(tx, uid, satiety=max(0, value - loss), last_fed=anchor, in_arena=0, **RELEASE)

    if attacker_wins:
        bones, xp = random.randint(2, 6), random.randint(10, 25)
        pets.add(tx, user_id, bones=bones)
        tx.notify(user_id, f"🏆 Победа! «{pet['name']}» одолел «{other['name']}»!\n"
                           f"+{bones} 🦴, +{xp} ✨ опыта питомцу")
        tx.notify(opponent_id, f"💔 «{other['name']}» проиграл бой волку «{pet['name']}». "
                               f"Сытость -{loser_loss}%")
        pets.grant_xp(tx, user_id, xp)
        quests.progress(tx, user_id, "win_fight")
    else:
        tx.notify(opponent_id, f"🏆 «{other['name']}» отбился от волка «{pet['name']}» и победил!")
        tx.notify(user_id, f"💔 Поражение... «{other['name']}» оказался сильнее. Сытость -{loser_loss}%")
        quests.progress(tx, opponent_id, "win_fight")
