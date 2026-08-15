"""Учителя и учётные записи пользователей."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from enum import IntEnum


class RoleId(IntEnum):
    """Хорошо известные роли — значения совпадают с id в таблице roles
    (см. seed.sql: 1=Администратор, 2=Заместитель директора, 3=Учитель)."""

    ADMIN = 1
    DEPUTY_DIRECTOR = 2
    TEACHER = 3


@dataclass(frozen=True, slots=True)
class Role:
    """Роль пользователя системы."""

    id: int
    name: str

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Role":
        return cls(id=row["id"], name=row["name"])


@dataclass(frozen=True, slots=True)
class Teacher:
    """Учитель: ФИО и ставка."""

    id: int
    last_name: str
    first_name: str
    patronymic: str
    rate: float | None

    @property
    def full_name(self) -> str:
        return f"{self.last_name} {self.first_name} {self.patronymic}"

    @property
    def short_name(self) -> str:
        """Фамилия с инициалами, например «Иванов И.И.»."""
        return f"{self.last_name} {self.first_name[:1]}.{self.patronymic[:1]}."

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Teacher":
        return cls(
            id=row["id"],
            last_name=row["last_name"],
            first_name=row["first_name"],
            patronymic=row["patronymic"],
            rate=row["rate"],
        )


@dataclass(frozen=True, slots=True)
class User:
    """Учётная запись пользователя системы."""

    id: int
    username: str
    password: str
    display_name: str
    role_id: int
    is_active: bool

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "User":
        return cls(
            id=row["id"],
            username=row["username"],
            password=row["password"],
            display_name=row["display_name"],
            role_id=row["role_id"],
            is_active=bool(row["is_active"]),
        )
