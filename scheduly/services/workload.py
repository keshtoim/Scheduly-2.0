"""Операции с нагрузкой: перенос sp_AddWorkload / sp_DeleteWorkload
из StoredProcedures.cs.
"""

from __future__ import annotations

import sqlite3

from scheduly.db.connection import Database
from scheduly.models import Subgroup, Teacher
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


def list_subjects_for_class(db: Database, class_id: int) -> list[sqlite3.Row]:
    """Предметы (subject_by_grade_id + название), по которым у класса уже
    есть нагрузка — перенос LoadSubjects из CellEditForm.cs: в сетку
    расписания можно поставить только то, что уже заведено в нагрузке."""
    return db.query(
        """
        SELECT DISTINCT sbg.id AS subject_by_grade_id, sub.name AS subject_name
        FROM workload w
        JOIN subjects_by_grade sbg ON w.subject_by_grade_id = sbg.id
        JOIN subjects sub ON sbg.subject_id = sub.id
        WHERE w.class_id = ?
        ORDER BY sub.name
        """,
        (class_id,),
    )


def list_teachers_for_class(db: Database, class_id: int) -> list[Teacher]:
    """Учителя, у которых уже есть нагрузка в этом классе — перенос
    LoadTeachers (без пометки занятости, это отдельно в schedule.py)."""
    rows = db.query(
        """
        SELECT * FROM teachers
        WHERE id IN (SELECT DISTINCT teacher_id FROM workload WHERE class_id = ?)
        ORDER BY last_name, first_name
        """,
        (class_id,),
    )
    return [Teacher.from_row(row) for row in rows]


def resolve_workload_id(
    db: Database,
    *,
    class_id: int,
    subject_by_grade_id: int,
    teacher_id: int,
    subgroup: Subgroup | None = None,
) -> int:
    """Находит существующую нагрузку под эту комбинацию или создаёт новую
    с часами по умолчанию (1/нед) — перенос ResolveWorkloadId из
    CellEditForm.cs. Часы можно уточнить позже во вкладке «Нагрузка»."""
    row = db.query_one(
        """
        SELECT id FROM workload
        WHERE class_id = ? AND subject_by_grade_id = ? AND teacher_id = ? AND subgroup IS ?
        """,
        (class_id, subject_by_grade_id, teacher_id, int(subgroup) if subgroup is not None else None),
    )
    if row is not None:
        return row["id"]
    return add_workload(
        db,
        teacher_id=teacher_id,
        class_id=class_id,
        subject_by_grade_id=subject_by_grade_id,
        hours_per_week=1,
        subgroup=subgroup,
    )
