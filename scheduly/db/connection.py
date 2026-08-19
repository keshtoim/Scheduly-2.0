"""Подключение к SQLite-базе Scheduly: инициализация схемы и примитивы доступа."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Sequence

SQL_DIR = Path(__file__).parent / "sql"
SCHEMA_SQL = SQL_DIR / "schema.sql"
SEED_SQL = SQL_DIR / "seed.sql"

# База лежит в корне проекта, рядом с main.py — как SchoolTimetable.db
# лежал рядом с .exe в оригинальном приложении.
DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "scheduly.db"


class Database:
    """Обёртка над sqlite3-соединением: внешние ключи включены на каждом
    подключении, инициализация из schema.sql/seed.sql при первом запуске."""

    def __init__(self, path: Path | str = DEFAULT_DB_PATH) -> None:
        self.path = Path(path)

    def ensure_created(self) -> None:
        """Создаёт файл БД из schema.sql + seed.sql, если он ещё не существует."""
        if self.path.exists():
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with self._raw_connection() as conn:
                conn.executescript(SCHEMA_SQL.read_text(encoding="utf-8"))
                conn.executescript(SEED_SQL.read_text(encoding="utf-8"))
        except Exception:
            self.path.unlink(missing_ok=True)
            raise

    def _raw_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Одиночное соединение для одного запроса/команды."""
        conn = self._raw_connection()
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Соединение для нескольких операций как одной атомарной транзакции:
        commit при успешном выходе из блока, rollback при исключении."""
        conn = self._raw_connection()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def query(self, sql: str, params: Sequence[Any] = ()) -> list[sqlite3.Row]:
        """Выполняет SELECT и возвращает все строки."""
        with self.connect() as conn:
            return conn.execute(sql, params).fetchall()

    def query_one(self, sql: str, params: Sequence[Any] = ()) -> sqlite3.Row | None:
        """Выполняет SELECT и возвращает первую строку или None."""
        with self.connect() as conn:
            return conn.execute(sql, params).fetchone()

    def execute(self, sql: str, params: Sequence[Any] = ()) -> int:
        """Выполняет INSERT/UPDATE/DELETE, возвращает число затронутых строк."""
        with self.connect() as conn:
            cur = conn.execute(sql, params)
            conn.commit()
            return cur.rowcount

    def insert(self, sql: str, params: Sequence[Any] = ()) -> int:
        """Выполняет одиночный INSERT, возвращает id новой строки (lastrowid)."""
        with self.connect() as conn:
            cur = conn.execute(sql, params)
            conn.commit()
            return cur.lastrowid

    def scalar(self, sql: str, params: Sequence[Any] = ()) -> Any:
        """Возвращает первое значение первой строки результата."""
        row = self.query_one(sql, params)
        return row[0] if row is not None else None

    def exists(self, sql: str, params: Sequence[Any] = ()) -> bool:
        """True, если скалярный результат запроса (напр. SELECT COUNT(*) ...) больше нуля."""
        return bool(self.scalar(sql, params))


# Экземпляр по умолчанию для использования во всём приложении.
db = Database()
