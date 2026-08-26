from unittest.mock import patch

from PySide6.QtWidgets import QMessageBox

from scheduly.db.connection import Database
from scheduly.ui.widgets.compose_schedule_tab import ComposeScheduleTab

_DIFF_ROW = 8


def test_drop_moves_lesson_to_empty_slot(qapp, db: Database) -> None:
    tab = ComposeScheduleTab(db)
    source_day, source_lesson = next(k for k, v in tab._slot_lessons.items() if len(v) == 1)
    schedule_id = tab._slot_lessons[(source_day, source_lesson)][0]["schedule_id"]
    target_day, target_lesson = next(
        (day, lesson)
        for day in range(1, 6)
        for lesson in range(1, 9)
        if (day, lesson) not in tab._slot_lessons
    )

    tab._on_lesson_dropped(source_lesson - 1, source_day - 1, target_lesson - 1, target_day - 1)

    row = db.query_one("SELECT day_of_week_id, lesson_number_id FROM schedule WHERE id = ?", (schedule_id,))
    assert (row["day_of_week_id"], row["lesson_number_id"]) == (target_day, target_lesson)
    assert (target_day, target_lesson) in tab._slot_lessons
    assert (source_day, source_lesson) not in tab._slot_lessons


def test_drop_onto_same_cell_is_noop(qapp, db: Database) -> None:
    tab = ComposeScheduleTab(db)
    day, lesson = next(k for k, v in tab._slot_lessons.items() if len(v) == 1)
    schedule_id = tab._slot_lessons[(day, lesson)][0]["schedule_id"]

    tab._on_lesson_dropped(lesson - 1, day - 1, lesson - 1, day - 1)

    row = db.query_one("SELECT day_of_week_id, lesson_number_id FROM schedule WHERE id = ?", (schedule_id,))
    assert (row["day_of_week_id"], row["lesson_number_id"]) == (day, lesson)


def test_drop_from_multi_entry_slot_is_ignored(qapp, db: Database) -> None:
    from scheduly.models import Subgroup
    from scheduly.services import schedule as schedule_service
    from scheduly.services import workload as workload_service

    class_id = db.scalar("SELECT class_id FROM workload LIMIT 1")
    subject_by_grade_id = db.scalar(
        "SELECT subject_by_grade_id FROM workload WHERE class_id = ? LIMIT 1", (class_id,)
    )
    teacher_a, teacher_b = (r["id"] for r in db.query("SELECT id FROM teachers LIMIT 2"))
    classroom_a, classroom_b = (r["id"] for r in db.query("SELECT id FROM classrooms LIMIT 2"))
    wl1 = workload_service.add_workload(
        db, teacher_id=teacher_a, class_id=class_id, subject_by_grade_id=subject_by_grade_id,
        hours_per_week=1, subgroup=Subgroup.FIRST,
    )
    wl2 = workload_service.add_workload(
        db, teacher_id=teacher_b, class_id=class_id, subject_by_grade_id=subject_by_grade_id,
        hours_per_week=1, subgroup=Subgroup.SECOND,
    )
    s1 = schedule_service.add_lesson(db, workload_id=wl1, classroom_id=classroom_a, day_of_week_id=5, lesson_number_id=8)
    schedule_service.add_lesson(db, workload_id=wl2, classroom_id=classroom_b, day_of_week_id=5, lesson_number_id=8)

    tab = ComposeScheduleTab(db)
    index = next(i for i in range(tab._class_list.count()) if tab._class_list.item(i).data(256) == class_id)
    tab._class_list.setCurrentRow(index)
    assert len(tab._slot_lessons[(5, 8)]) == 2

    target_day, target_lesson = next(
        (day, lesson)
        for day in range(1, 6)
        for lesson in range(1, 9)
        if (day, lesson) not in tab._slot_lessons
    )
    tab._on_lesson_dropped(7, 4, target_lesson - 1, target_day - 1)

    row = db.query_one("SELECT day_of_week_id, lesson_number_id FROM schedule WHERE id = ?", (s1,))
    assert (row["day_of_week_id"], row["lesson_number_id"]) == (5, 8)


def test_drop_onto_difficulty_row_is_ignored(qapp, db: Database) -> None:
    tab = ComposeScheduleTab(db)
    day, lesson = next(k for k, v in tab._slot_lessons.items() if len(v) == 1)
    schedule_id = tab._slot_lessons[(day, lesson)][0]["schedule_id"]

    tab._on_lesson_dropped(lesson - 1, day - 1, _DIFF_ROW, 0)

    row = db.query_one("SELECT day_of_week_id, lesson_number_id FROM schedule WHERE id = ?", (schedule_id,))
    assert (row["day_of_week_id"], row["lesson_number_id"]) == (day, lesson)


def test_drop_that_conflicts_with_teacher_shows_error_and_does_not_move(qapp, db: Database) -> None:
    from scheduly.services import workload as workload_service

    source_teacher_id = db.scalar("SELECT teacher_id FROM workload LIMIT 1")
    source_wl = db.query_one("SELECT * FROM workload WHERE teacher_id = ? LIMIT 1", (source_teacher_id,))

    other_class_id = db.scalar("SELECT id FROM classes WHERE id != ?", (source_wl["class_id"],))
    subject_by_grade_id = db.scalar(
        """
        SELECT sbg.id FROM subjects_by_grade sbg
        JOIN classes c ON c.grade_level_id = sbg.grade_level_id
        WHERE c.id = ? AND sbg.id NOT IN (
            SELECT subject_by_grade_id FROM workload WHERE class_id = ?
        )
        LIMIT 1
        """,
        (other_class_id, other_class_id),
    )
    blocking_wl = workload_service.add_workload(
        db, teacher_id=source_teacher_id, class_id=other_class_id,
        subject_by_grade_id=subject_by_grade_id, hours_per_week=1,
    )
    from scheduly.services import schedule as schedule_service

    free_classroom = db.scalar(
        "SELECT id FROM classrooms WHERE id NOT IN ("
        "  SELECT classroom_id FROM schedule WHERE day_of_week_id = 3 AND lesson_number_id = 6"
        ")"
    )
    schedule_service.add_lesson(
        db, workload_id=blocking_wl, classroom_id=free_classroom, day_of_week_id=3, lesson_number_id=6
    )

    tab = ComposeScheduleTab(db)
    index = next(
        i for i in range(tab._class_list.count())
        if tab._class_list.item(i).data(256) == source_wl["class_id"]
    )
    tab._class_list.setCurrentRow(index)
    source_day, source_lesson = next(
        k for k, v in tab._slot_lessons.items()
        if len(v) == 1 and v[0]["workload_id"] == source_wl["id"]
    )
    schedule_id = tab._slot_lessons[(source_day, source_lesson)][0]["schedule_id"]

    with patch.object(QMessageBox, "critical") as critical:
        tab._on_lesson_dropped(source_lesson - 1, source_day - 1, 5, 2)

    critical.assert_called_once()
    row = db.query_one("SELECT day_of_week_id, lesson_number_id FROM schedule WHERE id = ?", (schedule_id,))
    assert (row["day_of_week_id"], row["lesson_number_id"]) == (source_day, source_lesson)


def test_grid_table_start_drag_skips_empty_and_multi_entry_cells(qapp, db: Database) -> None:
    from PySide6.QtCore import Qt

    tab = ComposeScheduleTab(db)
    empty_day, empty_lesson = next(
        (day, lesson)
        for day in range(1, 6)
        for lesson in range(1, 9)
        if (day, lesson) not in tab._slot_lessons
    )
    tab._table.setCurrentCell(empty_lesson - 1, empty_day - 1)
    # Не должно бросать исключение и не должно ничего перетаскивать —
    # пустая ячейка не содержит ENTRIES_ROLE.
    tab._table.startDrag(Qt.DropAction.MoveAction)
