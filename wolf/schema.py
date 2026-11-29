"""Таблицы, индексы и обновление старой базы без потери данных."""
from .db import Tx

TABLES = (
    """CREATE TABLE IF NOT EXISTS users (
        user_id BIGINT PRIMARY KEY, username TEXT, display_name TEXT, registered_at TEXT,
        dollars INTEGER DEFAULT 0, keys INTEGER DEFAULT 0, runes INTEGER DEFAULT 0,
        xp INTEGER DEFAULT 0, rings INTEGER DEFAULT 0, last_bonus TEXT,
        pending_action TEXT, spouse_id BIGINT)""",
    """CREATE TABLE IF NOT EXISTS pets (
        user_id BIGINT PRIMARY KEY, name TEXT, alive INTEGER DEFAULT 0, level INTEGER DEFAULT 1,
        pet_xp INTEGER DEFAULT 0, weight REAL DEFAULT 20.0, satiety INTEGER DEFAULT 100,
        bones INTEGER DEFAULT 0, firewood REAL DEFAULT 0, raw_meat INTEGER DEFAULT 0,
        cooked_meat INTEGER DEFAULT 0, last_fed TEXT, starved_since TEXT, busy_until TEXT,
        busy_activity TEXT, cooking_until TEXT)""",
    """CREATE TABLE IF NOT EXISTS quests (
        user_id BIGINT, quest_id TEXT, period_start TEXT, progress REAL DEFAULT 0,
        completed INTEGER DEFAULT 0, PRIMARY KEY (user_id, quest_id))""",
    """CREATE TABLE IF NOT EXISTS daily_quests (
        user_id BIGINT PRIMARY KEY, quest_ids TEXT, assigned_at TEXT)""",
    """CREATE TABLE IF NOT EXISTS admins (
        user_id BIGINT PRIMARY KEY, added_at TEXT, added_by BIGINT)""",
    """CREATE TABLE IF NOT EXISTS owned_skins (
        user_id BIGINT, skin_name TEXT, PRIMARY KEY (user_id, skin_name))""",
    """CREATE TABLE IF NOT EXISTS custom_skins (
        name TEXT PRIMARY KEY, sticker_id TEXT, created_by BIGINT, created_at TEXT)""",
    """CREATE TABLE IF NOT EXISTS marriage_action_cooldowns (
        user_id BIGINT, action_id TEXT, available_at TEXT, PRIMARY KEY (user_id, action_id))""",
    """CREATE TABLE IF NOT EXISTS potions (
        user_id BIGINT, potion_type TEXT, count INTEGER DEFAULT 0,
        PRIMARY KEY (user_id, potion_type))""",
    """CREATE TABLE IF NOT EXISTS known_chats (
        chat_id BIGINT PRIMARY KEY, chat_type TEXT, title TEXT, last_seen TEXT)""",
)

# колонки, добавленные позже: докидываются в существующую базу
COLUMNS = {
    "users": {
        "spouse_id": "BIGINT", "maze_active": "INTEGER DEFAULT 0", "maze_progress": "INTEGER DEFAULT 0",
        "maze_mistakes": "INTEGER DEFAULT 0", "maze_correct": "TEXT", "pending_marriage_from": "BIGINT",
        "marriage_xp": "INTEGER DEFAULT 0", "pending_msg_id": "INTEGER", "pending_name": "TEXT",
        "pending_chat_id": "BIGINT", "larets": "INTEGER DEFAULT 0", "larets_pending": "INTEGER DEFAULT 0",
    },
    "pets": {
        "skin": "TEXT DEFAULT 'Wolf'", "fight_opponent_id": "BIGINT",
        "fight_is_attacker": "INTEGER DEFAULT 0", "joint_activity_bonus": "INTEGER DEFAULT 0",
        "in_arena": "INTEGER DEFAULT 0", "pending_potion_strength": "INTEGER DEFAULT 0",
        "pending_potion_loot": "INTEGER DEFAULT 0",
    },
}

# колонки с Telegram id: в очень старых Postgres-базах были INTEGER
BIGINT_COLUMNS = (
    ("users", "user_id"), ("users", "spouse_id"), ("users", "pending_marriage_from"),
    ("users", "pending_chat_id"), ("pets", "user_id"), ("pets", "fight_opponent_id"),
    ("quests", "user_id"), ("daily_quests", "user_id"), ("admins", "user_id"), ("admins", "added_by"),
    ("owned_skins", "user_id"), ("custom_skins", "created_by"),
    ("marriage_action_cooldowns", "user_id"), ("potions", "user_id"), ("known_chats", "chat_id"),
)

INDEXES = (
    "CREATE INDEX IF NOT EXISTS idx_pets_busy ON pets(busy_until)",
    "CREATE INDEX IF NOT EXISTS idx_pets_cooking ON pets(cooking_until)",
    "CREATE INDEX IF NOT EXISTS idx_pets_arena ON pets(in_arena, alive, busy_until)",
    "CREATE INDEX IF NOT EXISTS idx_pets_starved ON pets(starved_since)",
    "CREATE INDEX IF NOT EXISTS idx_users_username_lower ON users(LOWER(username))",
    "CREATE INDEX IF NOT EXISTS idx_users_proposal ON users(pending_marriage_from)",
)


def _columns(tx: Tx, table: str) -> dict[str, str]:
    if tx.is_postgres:
        rows = tx.all(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_schema=current_schema() AND table_name=?", (table,))
        return {r["column_name"]: r["data_type"] for r in rows}
    return {r["name"]: r["type"] for r in tx.all(f"PRAGMA table_info({table})")}


def init(tx: Tx):
    for sql in TABLES:
        tx.execute(sql)
    for table, wanted in COLUMNS.items():
        existing = _columns(tx, table)
        for column, declaration in wanted.items():
            if column not in existing:
                tx.execute(f"ALTER TABLE {table} ADD COLUMN {column} {declaration}")
    if tx.is_postgres:
        for table, column in BIGINT_COLUMNS:
            if _columns(tx, table).get(column) == "integer":
                tx.execute(f"ALTER TABLE {table} ALTER COLUMN {column} TYPE BIGINT")
    for sql in INDEXES:
        tx.execute(sql)
