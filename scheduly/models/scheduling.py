"""Кабинеты и записи расписания."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from enum import IntEnum


@dataclass(frozen=True, slots=True)
class Classroom:
    """Учебный кабинет."""

    id: int
    number: int
    capacity: int | None
    classroom_type_id: int

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Classroom":
        return cls(
            id=row["id"],
            number=row["number"],
            capacity=row["capacity"],
            classroom_type_id=row["classroom_type_id"],
        )


class WeekParity(IntEnum):
    """Чётность недели для предметов, идущих раз в две недели."""

    EVERY = 0
    ODD = 1
    EVEN = 2


@dataclass(frozen=True, slots=True)
class ScheduleEntry:
    """Урок, поставленный в конкретный день / номер урока / кабинет."""

    id: int
    workload_id: int
    classroom_id: int
    day_of_week_id: int
    lesson_number_id: int
    week_parity: WeekParity

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "ScheduleEntry":
        return cls(
            id=row["id"],
            workload_id=row["workload_id"],
            classroom_id=row["classroom_id"],
            day_of_week_id=row["day_of_week_id"],
            lesson_number_id=row["lesson_number_id"],
            week_parity=WeekParity(row["week_parity"]),
        )
