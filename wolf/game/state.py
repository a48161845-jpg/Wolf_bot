"""Данные, которые держатся в памяти, чтобы не ходить в базу на каждое сообщение."""
from dataclasses import dataclass

from ..db import Tx
from ..util import now


@dataclass
class Pending:
    """Бот ждёт от игрока имя питомца."""
    action: str                    # "tame" | "rename"
    chat_id: int | None = None
    msg_id: int | None = None      # сообщение, на которое нужно ответить
    name: str | None = None        # имя, ожидающее подтверждения


PENDING: dict[int, Pending] = {}
EXTRA_ADMINS: set[int] = set()


def load(tx: Tx):
    # убираем незавершённые состояния от удалённых функций
    tx.execute("UPDATE users SET pending_action=NULL, pending_msg_id=NULL, pending_chat_id=NULL, "
               "pending_name=NULL WHERE pending_action NOT IN ('tame','rename')")
    PENDING.clear()
    for r in tx.all("SELECT * FROM users WHERE pending_action IS NOT NULL"):
        PENDING[r["user_id"]] = Pending(r["pending_action"], r["pending_chat_id"],
                                        r["pending_msg_id"], r["pending_name"])
    EXTRA_ADMINS.clear()
    EXTRA_ADMINS.update(r["user_id"] for r in tx.all("SELECT user_id FROM admins"))


def save_pending(tx: Tx, user_id: int, p: Pending | None):
    values = (p.action, p.chat_id, p.msg_id, p.name) if p else (None, None, None, None)
    tx.execute("UPDATE users SET pending_action=?, pending_chat_id=?, pending_msg_id=?, "
               "pending_name=? WHERE user_id=?", (*values, user_id))


def add_admin(tx: Tx, user_id: int, added_by: int):
    tx.execute(
        "INSERT INTO admins (user_id, added_at, added_by) VALUES (?,?,?) "
        "ON CONFLICT (user_id) DO UPDATE SET added_at=excluded.added_at, added_by=excluded.added_by",
        (user_id, now().isoformat(), added_by))


def save_chat(tx: Tx, chat_id: int, chat_type: str, title: str):
    tx.execute(
        "INSERT INTO known_chats (chat_id, chat_type, title, last_seen) VALUES (?,?,?,?) "
        "ON CONFLICT (chat_id) DO UPDATE SET chat_type=excluded.chat_type, title=excluded.title, "
        "last_seen=excluded.last_seen", (chat_id, chat_type, title, now().isoformat()))


def chat_ids(tx: Tx) -> list[int]:
    return [r["chat_id"] for r in tx.all("SELECT chat_id FROM known_chats")]


def forget_chat(tx: Tx, chat_id: int):
    tx.execute("DELETE FROM known_chats WHERE chat_id=?", (chat_id,))
