"""Брак: предложения, развод, совместные действия."""
from .. import content as C
from ..db import Tx
from ..util import GameError, fmt_time, iso_in, normalize, now, parse_time, tag
from . import pets, quests, users

ACTIONS_BY_TITLE = {normalize(a[1]): a for a in C.MARRIAGE_ACTIONS}


def level_for(xp: int) -> int:
    return 1 + xp // C.MARRIAGE_XP_PER_LEVEL


def _multiplier(level: int) -> float:
    return 1 + (level - 1) * C.MARRIAGE_ACTION_LEVEL_GROWTH_PERCENT / 100


def require_married(tx: Tx, user_id: int) -> dict:
    user = users.ensure_user(tx, user_id)
    if not user["spouse_id"]:
        raise GameError("Вы не состоите в браке.")
    return user


def info(tx: Tx, user_id: int) -> tuple[dict, str]:
    user = require_married(tx, user_id)
    spouse = users.find_user(tx, user["spouse_id"])
    return user, (spouse and spouse["display_name"]) or "—"


def cooldowns(tx: Tx, user_id: int) -> tuple[dict, dict]:
    user = require_married(tx, user_id)
    rows = tx.all("SELECT action_id, available_at FROM marriage_action_cooldowns WHERE user_id=?",
                  (user_id,))
    return user, {r["action_id"]: parse_time(r["available_at"]) for r in rows}


def _refund(tx: Tx, proposer_id: int, target_id: int):
    users.set_user(tx, target_id, pending_marriage_from=None)
    users.give(tx, proposer_id, rings=1)


def propose(tx: Tx, proposer_id: int, target_id: int):
    proposer = users.ensure_user(tx, proposer_id)
    target = users.ensure_user(tx, target_id)
    if proposer["spouse_id"]:
        raise GameError("Вы уже состоите в браке 💍 Сначала напишите «развод».")
    if proposer_id == target_id:
        raise GameError("Нельзя жениться на себе 😅")
    if target["spouse_id"]:
        raise GameError("Этот игрок уже состоит в браке 💔")
    previous = target["pending_marriage_from"]
    if previous == proposer_id:
        raise GameError("Вы уже сделали предложение этому игроку. Ожидайте ответа.")
    users.spend(tx, proposer_id, "Нужно хотя бы 1 💍 кольцо. Купите его в магазине.", rings=1)
    if previous:
        _refund(tx, previous, target_id)
        tx.notify(previous, "💍 Ваше предложение перебил другой игрок. Кольцо возвращено.")
    users.set_user(tx, target_id, pending_marriage_from=proposer_id)
    return proposer


def decline(tx: Tx, target_id: int, proposer_id: int, notify: bool = True):
    if users.ensure_user(tx, target_id)["pending_marriage_from"] != proposer_id:
        raise GameError("Это предложение уже неактуально.")
    _refund(tx, proposer_id, target_id)
    if notify:
        tx.notify(proposer_id, "💔 Ваше предложение отклонено. Кольцо возвращено.")


def accept(tx: Tx, target_id: int, proposer_id: int) -> str:
    target = users.ensure_user(tx, target_id)
    proposer = users.ensure_user(tx, proposer_id)
    if target["pending_marriage_from"] != proposer_id:
        raise GameError("Это предложение уже неактуально.")
    if target["spouse_id"] or proposer["spouse_id"]:
        _refund(tx, proposer_id, target_id)
        return "Один из вас уже в браке 💔 Кольцо возвращено."
    users.set_user(tx, proposer_id, spouse_id=target_id)
    users.set_user(tx, target_id, spouse_id=proposer_id, pending_marriage_from=None)
    # остальные предложения этой пары теряют смысл — кольца возвращаются
    stale = tx.all(
        "SELECT user_id, pending_marriage_from AS sender FROM users "
        "WHERE pending_marriage_from IN (?,?) OR (user_id=? AND pending_marriage_from IS NOT NULL)",
        (proposer_id, target_id, proposer_id))
    for row in stale:
        _refund(tx, row["sender"], row["user_id"])
    tx.notify(proposer_id, f"💍 «{target['display_name']}» принял(а) ваше предложение! Теперь вы в браке 🎉")
    return f"💍 Брак заключён между вами и «{proposer['display_name']}»! Поздравляем!"


def divorce(tx: Tx, user_id: int, spouse_id: int):
    user = require_married(tx, user_id)
    if user["spouse_id"] != spouse_id:
        raise GameError("Попробуйте ещё раз.")
    users.set_user(tx, user_id, spouse_id=None)
    users.set_user(tx, spouse_id, spouse_id=None)
    tx.notify(spouse_id, f"💔 «{user['display_name']}» инициировал(а) развод. Вы больше не в браке.")


def feed_partner(tx: Tx, user_id: int, spouse_id: int):
    user = require_married(tx, user_id)
    if user["spouse_id"] != spouse_id:
        raise GameError("Попробуйте ещё раз.")
    cost = C.FEED_COOKED_MEAT_COST
    pet = pets.require(tx, user_id)
    if pet["cooked_meat"] < cost:
        raise GameError(f"Нужно {cost} 🍖 готового мяса у вашего волка.")
    other = pets.require(tx, spouse_id, "У вашей пары нет живого питомца.")
    value, _ = pets.satiety(other)
    if value >= C.PARTNER_FEED_MAX_SATIETY:
        raise GameError(f"Питомец вашей пары не голоден (сытость {value}%) — кормить можно "
                        f"при сытости меньше {C.PARTNER_FEED_MAX_SATIETY}%.")
    full = min(100, value + C.FEED_SATIETY_GAIN)
    pets.add(tx, user_id, cooked_meat=-cost)
    pets.update(tx, spouse_id, satiety=full, last_fed=now().isoformat(), starved_since=None)
    quests.progress(tx, user_id, "feed_pet")
    tx.notify(spouse_id, f"💞 «{user['display_name']}» покормил(а) вашего питомца! Сытость {full}%")
    return full


def perform(tx: Tx, user_id: int, spouse_id: int, title: str) -> str:
    action_id, name, xp, cooldown, unlock = ACTIONS_BY_TITLE[title]
    user = require_married(tx, user_id)
    if user["spouse_id"] != spouse_id:
        raise GameError("Попробуйте ещё раз.")
    level = level_for(user["marriage_xp"])
    if level < unlock:
        raise GameError(f"🔒 Действие «{name}» ещё не открыто — нужен {unlock} уровень брака (сейчас {level}).")
    row = tx.one("SELECT available_at FROM marriage_action_cooldowns WHERE user_id=? AND action_id=?",
                 (user_id, action_id))
    if row and parse_time(row["available_at"]) > now():
        left = (parse_time(row["available_at"]) - now()).total_seconds()
        raise GameError(f"⏳ «{name}» уже недавно выполнялось. Доступно через {fmt_time(left)}.")
    gain = round(xp * _multiplier(level))
    users.give(tx, user_id, marriage_xp=gain)
    users.give(tx, spouse_id, marriage_xp=gain)
    tx.execute(
        "INSERT INTO marriage_action_cooldowns (user_id, action_id, available_at) VALUES (?,?,?) "
        "ON CONFLICT (user_id, action_id) DO UPDATE SET available_at=excluded.available_at",
        (user_id, action_id, iso_in(cooldown)))
    total = user["marriage_xp"] + gain
    tx.notify(spouse_id, f"💞 «{tag(user['display_name'], user['username'])}» выполнил(а) с вами действие "
                         f"«{name}»! +{gain} опыта брака.")
    return f"💞 «{name}»! +{gain} опыта брака (теперь {total} XP, уровень {level_for(total)})."
