"""Ежедневные задания."""
import random
from datetime import timedelta

from .. import content as C
from ..db import Tx
from ..util import now, parse_time
from . import users

PERIOD = timedelta(hours=24)


def daily_ids(tx: Tx, user_id: int) -> list[str]:
    row = tx.one("SELECT * FROM daily_quests WHERE user_id=?", (user_id,))
    if row and now() - parse_time(row["assigned_at"]) < PERIOD:
        return [q for q in (row["quest_ids"] or "").split(",") if q in C.QUESTS]
    chosen = random.sample(list(C.QUESTS), k=C.DAILY_QUEST_COUNT)
    tx.execute(
        "INSERT INTO daily_quests (user_id, quest_ids, assigned_at) VALUES (?,?,?) "
        "ON CONFLICT (user_id) DO UPDATE SET quest_ids=excluded.quest_ids, assigned_at=excluded.assigned_at",
        (user_id, ",".join(chosen), now().isoformat()),
    )
    tx.execute("DELETE FROM quests WHERE user_id=?", (user_id,))
    return chosen


def reward_str(reward: dict) -> str:
    return " ".join(f"+{v}{C.RESOURCES[k][0]}" for k, v in reward.items() if v)


def progress(tx: Tx, user_id: int, quest_id: str, amount: float = 1):
    if quest_id not in daily_ids(tx, user_id):
        return
    quest = C.QUESTS[quest_id]
    row = tx.one("SELECT * FROM quests WHERE user_id=? AND quest_id=?", (user_id, quest_id))
    if row and row["completed"]:
        return
    value = (row["progress"] if row else 0) + amount
    done = value >= quest["target"]
    tx.execute(
        "INSERT INTO quests (user_id, quest_id, period_start, progress, completed) VALUES (?,?,?,?,?) "
        "ON CONFLICT (user_id, quest_id) DO UPDATE SET progress=excluded.progress, completed=excluded.completed",
        (user_id, quest_id, now().isoformat(), value, int(done)),
    )
    if done:
        users.give(tx, user_id, **quest["reward"])
        tx.notify(user_id, f"✅ Задание выполнено: «{quest['title']}»!\n"
                           f"Награда: {reward_str(quest['reward'])}")


def overview(tx: Tx, user_id: int) -> list[tuple[dict, float, bool]]:
    ids = daily_ids(tx, user_id)
    rows = {r["quest_id"]: r for r in tx.all("SELECT * FROM quests WHERE user_id=?", (user_id,))}
    result = []
    for quest_id in ids:
        row = rows.get(quest_id)
        result.append((C.QUESTS[quest_id], row["progress"] if row else 0, bool(row and row["completed"])))
    return result
