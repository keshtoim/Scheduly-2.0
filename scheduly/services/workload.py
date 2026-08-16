"""Операции с нагрузкой: перенос sp_AddWorkload / sp_DeleteWorkload
из StoredProcedures.cs.
"""

from __future__ import annotations

from scheduly.db.connection import Database
from scheduly.models import Subgroup
from scheduly.services.errors import SchedulyError

_DUPLICATE_MESSAGE = "Такая нагрузка уже существует!"


def add_workload(
    db: Database,
    *,
    teacher_id: int,
    class_id: int,
    subject_by_grade_id: int,
    hours_per_week: int,
    subgroup: Subgroup | None = None,
) -> int:
    """Добавляет нагрузку, возвращает id новой записи.

    Нельзя завести две записи нагрузки для одной и той же комбинации
    класс + предмет-по-параллели + подгруппа (включая NULL-подгруппу —
    «весь класс» тоже не должен дублироваться).

    Raises:
        SchedulyError: такая нагрузка уже существует.
    """
    with db.transaction() as conn:
        duplicate = conn.execute(
            """
            SELECT COUNT(*) FROM workload
            WHERE class_id = ? AND subject_by_grade_id = ? AND subgroup IS ?
            """,
            (class_id, subject_by_grade_id, int(subgroup) if subgroup is not None else None),
        ).fetchone()[0]
        if duplicate > 0:
            raise SchedulyError(_DUPLICATE_MESSAGE)

        cur = conn.execute(
            """
            INSERT INTO workload (teacher_id, class_id, subject_by_grade_id, hours_per_week, subgroup)
            VALUES (?, ?, ?, ?, ?)
            """,
            (teacher_id, class_id, subject_by_grade_id, hours_per_week,
             int(subgroup) if subgroup is not None else None),
        )
        return cur.lastrowid


def delete_workload(db: Database, workload_id: int) -> bool:
    """Атомарно удаляет нагрузку вместе со всеми уроками расписания,
    которые на неё ссылаются."""
    with db.transaction() as conn:
        conn.execute("DELETE FROM schedule WHERE workload_id = ?", (workload_id,))
        cur = conn.execute("DELETE FROM workload WHERE id = ?", (workload_id,))
        return cur.rowcount > 0
