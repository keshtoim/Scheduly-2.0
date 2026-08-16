"""Операции со справочниками: перенос sp_AddTeacher / sp_AddClassroom
из StoredProcedures.cs."""

from __future__ import annotations

from scheduly.db.connection import Database
from scheduly.services.errors import SchedulyError

_INVALID_RATE_MESSAGE = "Ставка должна быть положительным числом!"
_DUPLICATE_CLASSROOM_NUMBER_MESSAGE = "Кабинет с таким номером уже существует!"


def add_teacher(
    db: Database,
    *,
    last_name: str,
    first_name: str,
    patronymic: str,
    rate: float,
) -> int:
    """Добавляет учителя, возвращает id новой записи.

    Raises:
        SchedulyError: ставка не положительна.
    """
    if rate <= 0:
        raise SchedulyError(_INVALID_RATE_MESSAGE)

    with db.transaction() as conn:
        cur = conn.execute(
            "INSERT INTO teachers (last_name, first_name, patronymic, rate) VALUES (?, ?, ?, ?)",
            (last_name, first_name, patronymic, rate),
        )
        return cur.lastrowid


def add_classroom(
    db: Database,
    *,
    number: int,
    capacity: int,
    classroom_type_id: int,
) -> int:
    """Добавляет кабинет, возвращает id новой записи.

    Raises:
        SchedulyError: кабинет с таким номером уже существует.
    """
    with db.transaction() as conn:
        duplicate = conn.execute(
            "SELECT COUNT(*) FROM classrooms WHERE number = ?", (number,)
        ).fetchone()[0]
        if duplicate > 0:
            raise SchedulyError(_DUPLICATE_CLASSROOM_NUMBER_MESSAGE)

        cur = conn.execute(
            "INSERT INTO classrooms (number, capacity, classroom_type_id) VALUES (?, ?, ?)",
            (number, capacity, classroom_type_id),
        )
        return cur.lastrowid
