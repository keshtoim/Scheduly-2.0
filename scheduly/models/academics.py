"""Предметы, привязка предмета к параллели, нагрузка учителей."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from enum import IntEnum


@dataclass(frozen=True, slots=True)
class Subject:
    """Название предмета."""

    id: int
    name: str

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Subject":
        return cls(id=row["id"], name=row["name"])


@dataclass(frozen=True, slots=True)
class SubjectByGrade:
    """Предмет, привязанный к параллели, со своим баллом сложности.

    Нагрузку нельзя завести, пока для пары (предмет, параллель) нет
    такой записи — см. описание вкладки «Справочники» в README.
    """

    id: int
    difficulty_id: int
    grade_level_id: int
    subject_id: int

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "SubjectByGrade":
        return cls(
            id=row["id"],
            difficulty_id=row["difficulty_id"],
            grade_level_id=row["grade_level_id"],
            subject_id=row["subject_id"],
        )


class Subgroup(IntEnum):
    """Деление класса на подгруппы при вводе нагрузки."""

    FIRST = 1
    SECOND = 2


@dataclass(frozen=True, slots=True)
class Workload:
    """Нагрузка: сколько часов предмета учитель ведёт у класса в неделю.

    subgroup=None означает нагрузку на весь класс целиком.
    """

    id: int
    teacher_id: int
    class_id: int
    hours_per_week: int | None
    subject_by_grade_id: int
    subgroup: Subgroup | None

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Workload":
        subgroup = row["subgroup"]
        return cls(
            id=row["id"],
            teacher_id=row["teacher_id"],
            class_id=row["class_id"],
            hours_per_week=row["hours_per_week"],
            subject_by_grade_id=row["subject_by_grade_id"],
            subgroup=Subgroup(subgroup) if subgroup is not None else None,
        )
