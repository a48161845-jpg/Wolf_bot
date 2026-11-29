"""Игроки и их балансы."""
from .. import content as C
from ..db import Tx
from ..util import GameError, now


def ensure_user(tx: Tx, user_id: int, username: str = "", name: str = "") -> dict:
    """Возвращает игрока, создаёт при первой встрече и обновляет имя/@username."""
    user = tx.one("SELECT * FROM users WHERE user_id=?", (user_id,))
    if user is None:
        tx.execute(
            "INSERT INTO users (user_id, username, display_name, registered_at) VALUES (?,?,?,?) "
            "ON CONFLICT (user_id) DO NOTHING",
            (user_id, username, name, now().strftime("%d.%m.%Y")),
        )
        return tx.one("SELECT * FROM users WHERE user_id=?", (user_id,))
    if name and (user["display_name"] != name or (user["username"] or "") != username):
        set_user(tx, user_id, username=username, display_name=name)
        user.update(username=username, display_name=name)
    return user


def find_user(tx: Tx, user_id: int) -> dict | None:
    return tx.one("SELECT * FROM users WHERE user_id=?", (user_id,))


def find_by_username(tx: Tx, username: str) -> dict | None:
    username = username.lstrip("@").strip().lower()
    if not username:
        return None
    return tx.one("SELECT * FROM users WHERE LOWER(username)=?", (username,))


def set_user(tx: Tx, user_id: int, **fields):
    sets = ", ".join(f"{k}=?" for k in fields)
    tx.execute(f"UPDATE users SET {sets} WHERE user_id=?", (*fields.values(), user_id))


def give(tx: Tx, user_id: int, **amounts):
    """Начисляет (или при отрицательном значении снимает, не ниже нуля) ресурсы."""
    for column, amount in amounts.items():
        assert column in C.USER_RESOURCES or column in ("marriage_xp", "larets_pending")
        tx.execute(
            f"UPDATE users SET {column}=CASE WHEN COALESCE({column},0)+? < 0 THEN 0 "
            f"ELSE COALESCE({column},0)+? END WHERE user_id=?",
            (amount, amount, user_id),
        )


def spend(tx: Tx, user_id: int, error: str, **costs):
    """Списывает ресурсы только если хватает всего сразу."""
    sets = ", ".join(f"{c}={c}-?" for c in costs)
    conditions = " AND ".join(f"{c}>=?" for c in costs)
    cur = tx.execute(
        f"UPDATE users SET {sets} WHERE user_id=? AND {conditions}",
        (*costs.values(), user_id, *costs.values()),
    )
    if cur.rowcount != 1:
        raise GameError(error)
