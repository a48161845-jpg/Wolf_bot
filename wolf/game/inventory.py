"""Зелья и скины."""
import zlib

from .. import content as C
from ..db import Tx
from ..util import GameError, now
from . import pets, users

CUSTOM_SKINS: dict[str, str | None] = {}  # копия таблицы custom_skins в памяти
BUILTIN_PRIZE_SKIN = "Счастливчик"


# ---------- зелья ----------

def potion_counts(tx: Tx, user_id: int) -> dict[str, int]:
    rows = tx.all("SELECT potion_type, count FROM potions WHERE user_id=?", (user_id,))
    return {r["potion_type"]: r["count"] for r in rows}


def add_potion(tx: Tx, user_id: int, kind: str, amount: int = 1):
    tx.execute(
        "INSERT INTO potions (user_id, potion_type, count) VALUES (?,?,?) "
        "ON CONFLICT (user_id, potion_type) DO UPDATE SET count = potions.count + excluded.count",
        (user_id, kind, amount))


def take_potion(tx: Tx, user_id: int, kind: str, amount: int = 1, error: str | None = None):
    cur = tx.execute(
        "UPDATE potions SET count=count-? WHERE user_id=? AND potion_type=? AND count>=?",
        (amount, user_id, kind, amount))
    if cur.rowcount != 1:
        raise GameError(error or f"{C.POTIONS[kind]['title']} закончилось")


def buy_potion(tx: Tx, user_id: int, kind: str) -> str:
    info = C.POTIONS.get(kind)
    if info is None:
        raise GameError("Зелье не найдено")
    users.spend(tx, user_id, "Недостаточно долларов 💵", dollars=info["price"])
    add_potion(tx, user_id, kind)
    return f"✅ Куплено: {info['icon']} {info['title']}!"


def buy_ring(tx: Tx, user_id: int) -> str:
    users.spend(tx, user_id, "Недостаточно долларов 💵", dollars=C.RING_COST_DOLLARS)
    users.give(tx, user_id, rings=1)
    return "💍 Кольцо куплено!"


# ---------- скины ----------

def load_skins(tx: Tx):
    tx.execute(
        "INSERT INTO custom_skins (name, sticker_id, created_by, created_at) VALUES (?, NULL, NULL, ?) "
        "ON CONFLICT (name) DO NOTHING", (BUILTIN_PRIZE_SKIN, now().isoformat()))
    CUSTOM_SKINS.clear()
    CUSTOM_SKINS.update({r["name"]: r["sticker_id"] for r in tx.all("SELECT * FROM custom_skins")})


def skin_id(name: str) -> str:
    """Короткий код скина для кнопок (в callback_data помещается мало байт)."""
    return f"{zlib.crc32(name.encode()):08x}"


def skin_by_id(code: str) -> str:
    for name in (*C.SKINS, *CUSTOM_SKINS):
        if skin_id(name) == code:
            return name
    raise GameError("Скин не найден")


def find_skin(name: str) -> str | None:
    wanted = name.strip().lower().replace("ё", "е")
    return next((s for s in (*C.SKINS, *CUSTOM_SKINS) if s.lower().replace("ё", "е") == wanted), None)


def sticker_for(name: str) -> str:
    return C.SKIN_STICKERS.get(name) or CUSTOM_SKINS.get(name) or C.SKIN_STICKERS["Wolf"]


def register_skin(tx: Tx, name: str, sticker_id: str, created_by: int):
    tx.execute(
        "INSERT INTO custom_skins (name, sticker_id, created_by, created_at) VALUES (?,?,?,?) "
        "ON CONFLICT (name) DO UPDATE SET sticker_id=excluded.sticker_id",
        (name, sticker_id, created_by, now().isoformat()))


def owned_skins(tx: Tx, user_id: int) -> set[str]:
    rows = tx.all("SELECT skin_name FROM owned_skins WHERE user_id=?", (user_id,))
    return {"Wolf"} | {r["skin_name"] for r in rows}


def grant_skin(tx: Tx, user_id: int, name: str):
    tx.execute("INSERT INTO owned_skins (user_id, skin_name) VALUES (?,?) "
               "ON CONFLICT (user_id, skin_name) DO NOTHING", (user_id, name))


def wear_or_buy_skin(tx: Tx, user_id: int, name: str) -> str:
    users.ensure_user(tx, user_id)
    pets.require(tx, user_id, "Сначала приручите волка")
    if name in owned_skins(tx, user_id):
        message = f"🐺 Скин «{name}» надет!"
    else:
        price = C.SKINS.get(name)
        if price is None:
            raise GameError("Этот скин можно получить только от администратора или из ларца.")
        users.spend(tx, user_id, "Недостаточно долларов 💵", dollars=price)
        grant_skin(tx, user_id, name)
        message = f"✅ Скин «{name}» куплен навсегда и надет!"
    pets.update(tx, user_id, skin=name)
    return message
