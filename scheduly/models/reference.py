"""Справочные сущности: параллели, буквы классов, классы, дни недели, номера уроков."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class GradeLevel:
    """Параллель классов (1-11)."""

    id: int
    grade: int

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "GradeLevel":
        return cls(id=row["id"], grade=row["grade"])


@dataclass(frozen=True, slots=True)
class ClassLetter:
    """Буква класса (А, Б, ...)."""

    id: int
    letter: str

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "ClassLetter":
        return cls(id=row["id"], letter=row["letter"])


@dataclass(frozen=True, slots=True)
class SchoolClass:
    """Класс — комбинация параллели и буквы (например, 5А)."""

    id: int
    grade_level_id: int
    letter_id: int

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "SchoolClass":
        return cls(id=row["id"], grade_level_id=row["grade_level_id"], letter_id=row["letter_id"])


@dataclass(frozen=True, slots=True)
class Difficulty:
    """Балл сложности предмета по СанПиН (1-13)."""

    id: int
    value: int

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Difficulty":
        return cls(id=row["id"], value=row["value"])


@dataclass(frozen=True, slots=True)
class ClassroomType:
    """Тип кабинета (обычный, компьютерный класс, спортзал...)."""

    id: int
    name: str

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "ClassroomType":
        return cls(id=row["id"], name=row["name"])


@dataclass(frozen=True, slots=True)
class DayOfWeek:
    """День недели."""

    id: int
    name: str

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "DayOfWeek":
        return cls(id=row["id"], name=row["name"])


@dataclass(frozen=True, slots=True)
class LessonNumber:
    """Номер урока в расписании (1-8)."""

    id: int
    number: int

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "LessonNumber":
        return cls(id=row["id"], number=row["number"])
