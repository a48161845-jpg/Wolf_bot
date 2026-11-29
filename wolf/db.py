"""Работа с базой (SQLite или PostgreSQL).

Все запросы выполняются в отдельных потоках, поэтому медленная база не
замораживает бота. Игровая функция получает объект Tx и выполняется целиком:
    await db.read(func, ...)            — только чтение
    await db.write(user_ids, func, ...) — транзакция с блокировкой игроков
Исключение внутри функции откатывает всё, поэтому двойные нажатия не могут
списать или выдать ресурсы дважды.
"""
import asyncio
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

PG_WORKERS = 8


@dataclass
class Note:
    """Сообщение игроку, которое отправляется только после успешного commit."""
    user_id: int
    text: str
    revive: bool = False  # добавить кнопки воскрешения


class Tx:
    def __init__(self, execute, is_postgres: bool):
        self.execute = execute
        self.is_postgres = is_postgres
        self.notes: list[Note] = []

    def one(self, sql: str, params=()) -> dict | None:
        row = self.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    def all(self, sql: str, params=()) -> list[dict]:
        return [dict(r) for r in self.execute(sql, params).fetchall()]

    def notify(self, user_id: int, text: str, revive: bool = False):
        self.notes.append(Note(user_id, text, revive))


class SqliteBackend:
    workers = 1  # один поток: запросы идут по очереди, без "database is locked"
    is_postgres = False

    def __init__(self, path: str):
        self.path = path
        self._local = threading.local()

    def _conn(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(self.path, timeout=15, isolation_level=None)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            self._local.conn = conn
        return conn

    def run(self, lock, fn, args):
        conn = self._conn()
        tx = Tx(conn.execute, False)
        if lock is None:
            return fn(tx, *args), tx.notes
        conn.execute("BEGIN IMMEDIATE")
        try:
            result = fn(tx, *args)
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        return result, tx.notes


class PostgresBackend:
    workers = PG_WORKERS
    is_postgres = True

    def __init__(self, url: str):
        import psycopg2
        import psycopg2.extras
        import psycopg2.pool

        self._errors = (psycopg2.OperationalError, psycopg2.InterfaceError)
        self._cursor_factory = psycopg2.extras.RealDictCursor
        self._pool = psycopg2.pool.ThreadedConnectionPool(
            PG_WORKERS, PG_WORKERS, url,  # все соединения держим открытыми
            keepalives=1, keepalives_idle=30, keepalives_interval=10, keepalives_count=3,
        )

    def run(self, lock, fn, args):
        attempts = PG_WORKERS + 1  # после перезапуска сервера «мёртвыми» могут быть все
        for attempt in range(1, attempts + 1):
            conn = self._pool.getconn()
            broken = False
            started = False
            try:
                conn.autocommit = lock is None
                cur = conn.cursor(cursor_factory=self._cursor_factory)

                def execute(sql, params=(), cur=cur):
                    cur.execute(sql.replace("%", "%%").replace("?", "%s"), tuple(params))
                    return cur

                if lock:
                    # блокировка игроков до конца транзакции (в фиксированном порядке)
                    execute("SELECT " + ", ".join(["pg_advisory_xact_lock(?)"] * len(lock)), lock)
                started = lock is not None
                tx = Tx(execute, True)
                result = fn(tx, *args)
                if lock is not None:
                    conn.commit()
                return result, tx.notes
            except self._errors:
                broken = True
                # повторяем, только если ничего не могло записаться
                if attempt == attempts or started:
                    raise
            finally:
                if not broken and not conn.closed and not conn.autocommit:
                    conn.rollback()
                self._pool.putconn(conn, close=broken or bool(conn.closed))


class Database:
    def __init__(self):
        self._backend = None
        self._executor = None
        self.on_notes = None  # функция доставки уведомлений

    def open(self, url: str, path: str):
        self._backend = PostgresBackend(url) if url else SqliteBackend(path)
        self._executor = ThreadPoolExecutor(self._backend.workers, thread_name_prefix="db")

    async def _run(self, lock, fn, args):
        loop = asyncio.get_running_loop()
        result, notes = await loop.run_in_executor(self._executor, self._backend.run, lock, fn, args)
        if notes and self.on_notes:
            self.on_notes(notes)
        return result

    async def read(self, fn, *args):
        return await self._run(None, fn, args)

    async def write(self, lock, fn, *args):
        ids = (lock,) if isinstance(lock, int) else tuple(lock)
        return await self._run(tuple(sorted({i for i in ids if i})), fn, args)


db = Database()
