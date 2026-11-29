"""Фоновые задачи: возвращение из походов, бои, костёр, голод."""
import asyncio
import logging
import time
from datetime import timedelta

from . import content as C
from .db import db
from .game import activities, campfire, fights, pets
from .util import now

log = logging.getLogger("wolf_bot")
TICK_SEC = 15
HUNGER_EVERY_SEC = 5 * 60


async def _safe(coro):
    """Ошибка в одной записи не должна останавливать остальные."""
    try:
        await coro
    except Exception:
        log.exception("Ошибка фоновой задачи")


# задачи выполняются по одной, чтобы запросы игроков не стояли в очереди за ними

async def finish_activities():
    rows = await db.read(lambda tx: tx.all(
        "SELECT user_id, busy_activity, fight_opponent_id FROM pets "
        "WHERE busy_until IS NOT NULL AND busy_until <= ?", (now().isoformat(),)))
    for r in rows:
        uid, other = r["user_id"], r["fight_opponent_id"]
        if r["busy_activity"] in (C.FIGHT_ACTIVITY, C.FIGHT_CHALLENGE_ACTIVITY):
            await _safe(db.write((uid, other), fights.finish, uid, other))
        else:
            await _safe(db.write(uid, activities.finish, uid))


async def finish_campfires():
    rows = await db.read(lambda tx: tx.all(
        "SELECT user_id FROM pets WHERE cooking_until IS NOT NULL AND cooking_until <= ?",
        (now().isoformat(),)))
    for r in rows:
        await _safe(db.write(r["user_id"], campfire.collect, r["user_id"], True))


async def check_hunger():
    healthy = await db.read(lambda tx: tx.all(
        "SELECT user_id, satiety, last_fed FROM pets WHERE alive=1 AND starved_since IS NULL"))
    for r in healthy:
        if pets.satiety(r)[0] <= 0:
            await _safe(db.write(r["user_id"], pets.mark_starving, r["user_id"]))
    limit = (now() - timedelta(seconds=C.STARVE_GRACE_MIN_SEC)).isoformat()
    starving = await db.read(lambda tx: tx.all(
        "SELECT user_id FROM pets WHERE alive=1 AND starved_since IS NOT NULL AND starved_since <= ?",
        (limit,)))
    for r in starving:
        await _safe(db.write(r["user_id"], pets.check_death, r["user_id"]))


async def run():
    next_hunger = 0.0
    while True:
        await _safe(finish_activities())
        await _safe(finish_campfires())
        if time.monotonic() >= next_hunger:
            next_hunger = time.monotonic() + HUNGER_EVERY_SEC
            await _safe(check_hunger())
        await asyncio.sleep(TICK_SEC)
