"""Операции с расписанием: перенос sp_AddLesson / sp_UpdateLesson /
sp_DeleteLesson / sp_GetClassSchedule / sp_GetClassConflicts из
StoredProcedures.cs.

Двойное бронирование кабинета отлавливается триггером БД
trg_prevent_double_booking (см. schema.sql) — здесь его IntegrityError
превращается в SchedulyError с тем же текстом, что и в оригинале.
Занятость учителя проверяется explicit-запросом до INSERT/UPDATE,
как и в C#-версии, потому что для неё в БД триггера нет.
"""

from __future__ import annotations

import sqlite3

from scheduly.db.connection import Database
from scheduly.models import WeekParity
from scheduly.services.errors import SchedulyError

_TEACHER_BUSY_MESSAGE = "Учитель уже ведёт другой урок в это время!"

_TEACHER_BUSY_SQL = """
    SELECT COUNT(*)
    FROM schedule s
    JOIN workload w  ON s.workload_id = w.id
    JOIN workload w2 ON w2.id = ?
    WHERE s.day_of_week_id   = ?
      AND s.lesson_number_id = ?
      AND w.teacher_id       = w2.teacher_id
      AND s.id               <> ?
      AND (s.week_parity = 0 OR ? = 0 OR s.week_parity = ?)
"""


def _teacher_is_busy(
    conn: sqlite3.Connection,
    *,
    workload_id: int,
    day_of_week_id: int,
    lesson_number_id: int,
    week_parity: WeekParity,
    exclude_schedule_id: int = -1,
) -> bool:
    count = conn.execute(
        _TEACHER_BUSY_SQL,
        (workload_id, day_of_week_id, lesson_number_id, exclude_schedule_id, int(week_parity), int(week_parity)),
    ).fetchone()[0]
    return count > 0


def add_lesson(
    db: Database,
    *,
    workload_id: int,
    classroom_id: int,
    day_of_week_id: int,
    lesson_number_id: int,
    week_parity: WeekParity = WeekParity.EVERY,
) -> int:
    """Добавляет урок в расписание, возвращает id новой записи.

    Raises:
        SchedulyError: учитель уже занят в это время, либо кабинет уже
            занят (перехват trg_prevent_double_booking).
    """
    with db.transaction() as conn:
        if _teacher_is_busy(
            conn,
            workload_id=workload_id,
            day_of_week_id=day_of_week_id,
            lesson_number_id=lesson_number_id,
            week_parity=week_parity,
        ):
            raise SchedulyError(_TEACHER_BUSY_MESSAGE)

        try:
            cur = conn.execute(
                """
                INSERT INTO schedule (workload_id, classroom_id, day_of_week_id, lesson_number_id, week_parity)
                VALUES (?, ?, ?, ?, ?)
                """,
                (workload_id, classroom_id, day_of_week_id, lesson_number_id, int(week_parity)),
            )
        except sqlite3.IntegrityError as exc:
            raise SchedulyError(str(exc)) from exc

        return cur.lastrowid


def update_lesson(
    db: Database,
    *,
    schedule_id: int,
    workload_id: int,
    classroom_id: int,
    week_parity: WeekParity = WeekParity.EVERY,
) -> bool:
    """Обновляет нагрузку/кабинет/чётность существующего урока.

    День и номер урока не меняются — они не были частью формы
    редактирования и в оригинале (CellEditForm правит только
    предмет/учителя/кабинет/чётность для той же ячейки сетки).

    Raises:
        SchedulyError: учитель уже занят в это время (без учёта самого
            редактируемого урока), либо конфликт кабинета.
    """
    with db.transaction() as conn:
        row = conn.execute(
            "SELECT day_of_week_id, lesson_number_id FROM schedule WHERE id = ?",
            (schedule_id,),
        ).fetchone()
        if row is None:
            return False
        day_of_week_id, lesson_number_id = row["day_of_week_id"], row["lesson_number_id"]

        if _teacher_is_busy(
            conn,
            workload_id=workload_id,
            day_of_week_id=day_of_week_id,
            lesson_number_id=lesson_number_id,
            week_parity=week_parity,
            exclude_schedule_id=schedule_id,
        ):
            raise SchedulyError(_TEACHER_BUSY_MESSAGE)

        try:
            cur = conn.execute(
                """
                UPDATE schedule
                SET workload_id = ?, classroom_id = ?, week_parity = ?
                WHERE id = ?
                """,
                (workload_id, classroom_id, int(week_parity), schedule_id),
            )
        except sqlite3.IntegrityError as exc:
            raise SchedulyError(str(exc)) from exc

        return cur.rowcount > 0


def move_lesson(
    db: Database,
    *,
    schedule_id: int,
    day_of_week_id: int,
    lesson_number_id: int,
) -> bool:
    """Переносит существующий урок в другой слот (день/номер урока) —
    предмет/учитель/кабинет/чётность не меняются. Новая возможность
    (перетаскивание ячейки в Составлении), которой в оригинале не
    было — там перенести урок можно было только удалением и повторным
    добавлением через CellEditForm.

    Raises:
        SchedulyError: в целевом слоте уже занят тот же учитель (без
            учёта самого переносимого урока). Конфликт кабинета здесь
            не блокируется жёстко — так же, как и в update_lesson,
            триггер БД проверяет только INSERT; он остаётся видимым
            как обычный конфликт (conflicts_view) после переноса.
    """
    with db.transaction() as conn:
        row = conn.execute(
            "SELECT workload_id, week_parity FROM schedule WHERE id = ?",
            (schedule_id,),
        ).fetchone()
        if row is None:
            return False
        workload_id, week_parity = row["workload_id"], row["week_parity"]

        if _teacher_is_busy(
            conn,
            workload_id=workload_id,
            day_of_week_id=day_of_week_id,
            lesson_number_id=lesson_number_id,
            week_parity=WeekParity(week_parity),
            exclude_schedule_id=schedule_id,
        ):
            raise SchedulyError(_TEACHER_BUSY_MESSAGE)

        cur = conn.execute(
            "UPDATE schedule SET day_of_week_id = ?, lesson_number_id = ? WHERE id = ?",
            (day_of_week_id, lesson_number_id, schedule_id),
        )
        return cur.rowcount > 0


def delete_lesson(db: Database, schedule_id: int) -> bool:
    """Удаляет урок из расписания."""
    return db.execute("DELETE FROM schedule WHERE id = ?", (schedule_id,)) > 0


def get_class_schedule(db: Database, class_id: int) -> list[sqlite3.Row]:
    """Полное расписание класса (schedule_view), по дням/урокам."""
    return db.query(
        "SELECT * FROM schedule_view WHERE class_id = ? ORDER BY day_of_week_id, lesson_number",
        (class_id,),
    )


def get_class_conflicts(db: Database, class_id: int) -> list[sqlite3.Row]:
    """Конфликты расписания, затрагивающие уроки данного класса."""
    return db.query(
        """
        SELECT * FROM conflicts_view
        WHERE schedule_id_1 IN (
            SELECT s.id FROM schedule s
            JOIN workload w ON s.workload_id = w.id
            WHERE w.class_id = ?
        )
        ORDER BY day_of_week_id, lesson_number
        """,
        (class_id,),
    )


def get_all_conflict_slots(db: Database) -> set[tuple[int, int]]:
    """Все (день, урок) слоты, где есть хоть один конфликт — перенос
    GetAllConflicts из ViewScheduleControl.cs. В отличие от
    get_class_conflicts не привязан к одному классу — нужен режиму
    «Все классы», где подсвечивать нужно конфликты сразу всех."""
    rows = db.query("SELECT DISTINCT day_of_week_id, lesson_number FROM conflicts_view")
    return {(row["day_of_week_id"], row["lesson_number"]) for row in rows}


def busy_teacher_ids(
    db: Database, day_of_week_id: int, lesson_number: int, exclude_schedule_id: int | None = None
) -> set[int]:
    """Учителя, уже занятые в этот день/урок (без учёта чётности недели —
    как в LoadTeachers из CellEditForm.cs, простое совпадение слота)."""
    rows = db.query(
        """
        SELECT DISTINCT teacher_id FROM schedule_view
        WHERE day_of_week_id = ? AND lesson_number = ? AND schedule_id <> ?
        """,
        (day_of_week_id, lesson_number, exclude_schedule_id or -1),
    )
    return {row["teacher_id"] for row in rows}


def busy_classroom_ids(
    db: Database, day_of_week_id: int, lesson_number_id: int, exclude_schedule_id: int | None = None
) -> set[int]:
    """Кабинеты, уже занятые в этот день/урок — перенос LoadClassrooms."""
    rows = db.query(
        """
        SELECT DISTINCT classroom_id FROM schedule
        WHERE day_of_week_id = ? AND lesson_number_id = ? AND id <> ?
        """,
        (day_of_week_id, lesson_number_id, exclude_schedule_id or -1),
    )
    return {row["classroom_id"] for row in rows}


def teacher_conflict_description(
    db: Database,
    *,
    teacher_id: int,
    day_of_week_id: int,
    lesson_number: int,
    week_parity: WeekParity,
    exclude_schedule_id: int | None = None,
) -> str | None:
    """Мягкая проверка конфликта учителя при сохранении из CellEditForm
    (перенос CheckTeacherConflict): возвращает описание, если занят, иначе
    None. В отличие от add_lesson/update_lesson это не жёсткая блокировка —
    вызывающий код решает, предупредить пользователя и дать право
    продолжить, или отменить (как в оригинале)."""
    busy = db.exists(
        """
        SELECT COUNT(*) FROM schedule_view
        WHERE day_of_week_id = ? AND lesson_number = ? AND teacher_id = ?
          AND (week_parity = 0 OR ? = 0 OR week_parity = ?)
          AND schedule_id <> ?
        """,
        (day_of_week_id, lesson_number, teacher_id, int(week_parity), int(week_parity), exclude_schedule_id or -1),
    )
    return "Учитель уже ведёт другой урок в это время." if busy else None


def conflict_description(db: Database, schedule_id: int) -> str:
    """Человекочитаемое описание конфликта конкретного урока: перенос
    GetConflictDescription из ComposeScheduleControl.cs. Описывает
    отдельно конфликт по учителю и отдельно по кабинету — оба, если
    есть оба."""
    lesson = db.query_one("SELECT * FROM schedule_view WHERE schedule_id = ?", (schedule_id,))
    if lesson is None:
        return "Конфликт расписания."

    parts: list[str] = []

    teacher_conflict = db.query_one(
        """
        SELECT subject_name, teacher_full_name, class_name FROM schedule_view
        WHERE day_of_week_id = ? AND lesson_number = ? AND teacher_id = ? AND schedule_id <> ?
        """,
        (lesson["day_of_week_id"], lesson["lesson_number"], lesson["teacher_id"], schedule_id),
    )
    if teacher_conflict is not None:
        parts.append(
            f"Учитель «{teacher_conflict['teacher_full_name']}» ведёт "
            f"«{teacher_conflict['subject_name']}» у класса {teacher_conflict['class_name']}."
        )

    room_conflict = db.query_one(
        """
        SELECT subject_name, teacher_full_name, class_name, classroom_number FROM schedule_view
        WHERE day_of_week_id = ? AND lesson_number = ? AND classroom_id = ? AND schedule_id <> ?
        """,
        (lesson["day_of_week_id"], lesson["lesson_number"], lesson["classroom_id"], schedule_id),
    )
    if room_conflict is not None:
        parts.append(
            f"Кабинет «{room_conflict['classroom_number']}» занят — там идёт "
            f"«{room_conflict['subject_name']}» ({room_conflict['teacher_full_name']}) "
            f"у класса {room_conflict['class_name']}."
        )

    return "\n".join(parts) if parts else "Конфликт расписания."


def find_conflicting_lesson(db: Database, schedule_id: int) -> sqlite3.Row | None:
    """Первая запись, конфликтующая с данным уроком (тот же слот, тот же
    учитель или тот же кабинет) — перенос FindConflictingRow. Может
    принадлежать другому классу; в этом случае «изменить другой урок»
    в CellEditDialog всё равно откроется в контексте ТЕКУЩЕГО выбранного
    класса — так же, как и в оригинале (известное ограничение, не
    исправляем в рамках функционального переноса)."""
    lesson = db.query_one("SELECT * FROM schedule_view WHERE schedule_id = ?", (schedule_id,))
    if lesson is None:
        return None
    return db.query_one(
        """
        SELECT * FROM schedule_view
        WHERE day_of_week_id = ? AND lesson_number = ? AND schedule_id <> ?
          AND (teacher_id = ? OR classroom_id = ?)
        LIMIT 1
        """,
        (
            lesson["day_of_week_id"],
            lesson["lesson_number"],
            schedule_id,
            lesson["teacher_id"],
            lesson["classroom_id"],
        ),
    )


def count_lessons_on_day(db: Database, class_id: int, day_of_week_id: int, exclude_schedule_id: int | None = None) -> int:
    """Сколько уроков уже стоит у класса в этот день — для проверки лимита
    из CheckDayLimit (CellEditForm.cs)."""
    return db.scalar(
        """
        SELECT COUNT(*) FROM schedule s
        JOIN workload w ON s.workload_id = w.id
        WHERE w.class_id = ? AND s.day_of_week_id = ? AND s.id <> ?
        """,
        (class_id, day_of_week_id, exclude_schedule_id or -1),
    )
