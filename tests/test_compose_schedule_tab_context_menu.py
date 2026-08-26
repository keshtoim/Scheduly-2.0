from unittest.mock import MagicMock, patch

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QDialog, QMessageBox

from scheduly.db.connection import Database
from scheduly.ui.widgets.compose_schedule_tab import ComposeScheduleTab

_DIFF_ROW = 8


def _free_slot(tab: ComposeScheduleTab) -> tuple[int, int]:
    return next(
        (d, l) for d in range(1, 6) for l in range(1, 9) if (d, l) not in tab._slot_lessons
    )


def _single_entry_slot(tab: ComposeScheduleTab) -> tuple[int, int]:
    return next(k for k, v in tab._slot_lessons.items() if len(v) == 1)


def test_empty_cell_menu_has_only_add_action(qapp, db: Database) -> None:
    tab = ComposeScheduleTab(db)
    class_id = tab._current_class_id()
    day, lesson = _free_slot(tab)

    menu = tab._build_context_menu(class_id, day, lesson, [])

    assert [a.text() for a in menu.actions()] == ["➕ Добавить урок"]


def test_single_entry_menu_has_edit_delete_and_alternating_add(qapp, db: Database) -> None:
    tab = ComposeScheduleTab(db)
    class_id = tab._current_class_id()
    day, lesson = _single_entry_slot(tab)
    lessons = tab._slot_lessons[(day, lesson)]

    menu = tab._build_context_menu(class_id, day, lesson, lessons)
    actions = menu.actions()

    assert actions[0].text().startswith("✎ Изменить:")
    assert actions[1].text().startswith("🗑 Удалить:")
    assert actions[2].isSeparator()
    assert actions[3].text() == "➕ Добавить чередующийся предмет"
    assert len(actions) == 4  # без конфликта — без пункта «Показать конфликт»


def test_conflict_action_shown_only_when_slot_conflicting(qapp, db: Database) -> None:
    from scheduly.services import workload as workload_service

    teacher_id = db.scalar("SELECT teacher_id FROM workload LIMIT 1")
    wl_a = db.query_one("SELECT * FROM workload WHERE teacher_id = ? LIMIT 1", (teacher_id,))
    other_class_id = db.scalar("SELECT id FROM classes WHERE id != ?", (wl_a["class_id"],))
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
    wl_b = workload_service.add_workload(
        db, teacher_id=teacher_id, class_id=other_class_id,
        subject_by_grade_id=subject_by_grade_id, hours_per_week=1,
    )
    classroom_a, classroom_b = (r["id"] for r in db.query("SELECT id FROM classrooms LIMIT 2"))
    db.execute(
        "INSERT INTO schedule (workload_id, classroom_id, day_of_week_id, lesson_number_id, week_parity) "
        "VALUES (?, ?, 5, 8, 0)",
        (wl_a["id"], classroom_b),
    )
    db.execute(
        "INSERT INTO schedule (workload_id, classroom_id, day_of_week_id, lesson_number_id, week_parity) "
        "VALUES (?, ?, 5, 8, 0)",
        (wl_b, classroom_a),
    )

    tab = ComposeScheduleTab(db)
    index = next(i for i in range(tab._class_list.count()) if tab._class_list.item(i).data(256) == wl_a["class_id"])
    tab._class_list.setCurrentRow(index)

    lessons = tab._slot_lessons[(5, 8)]
    menu = tab._build_context_menu(wl_a["class_id"], 5, 8, lessons)
    assert menu.actions()[-1].text() == "⚠ Показать конфликт"


def test_multi_entry_menu_has_edit_and_delete_per_lesson(qapp, db: Database) -> None:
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
    schedule_service.add_lesson(db, workload_id=wl1, classroom_id=classroom_a, day_of_week_id=5, lesson_number_id=8)
    schedule_service.add_lesson(db, workload_id=wl2, classroom_id=classroom_b, day_of_week_id=5, lesson_number_id=8)

    tab = ComposeScheduleTab(db)
    index = next(i for i in range(tab._class_list.count()) if tab._class_list.item(i).data(256) == class_id)
    tab._class_list.setCurrentRow(index)
    lessons = tab._slot_lessons[(5, 8)]

    menu = tab._build_context_menu(class_id, 5, 8, lessons)
    actions = menu.actions()
    assert len(actions) == 6
    assert actions[5].text() == "➕ Добавить ещё один урок в этот слот"


def test_delete_entry_confirmed_removes_lesson_and_refreshes(qapp, db: Database) -> None:
    tab = ComposeScheduleTab(db)
    day, lesson = _single_entry_slot(tab)
    entry = tab._slot_lessons[(day, lesson)][0]
    schedule_id = entry["schedule_id"]

    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
        tab._on_delete_entry_clicked(entry)

    assert db.query_one("SELECT * FROM schedule WHERE id = ?", (schedule_id,)) is None
    assert (day, lesson) not in tab._slot_lessons


def test_delete_entry_declined_keeps_lesson(qapp, db: Database) -> None:
    tab = ComposeScheduleTab(db)
    day, lesson = _single_entry_slot(tab)
    entry = tab._slot_lessons[(day, lesson)][0]
    schedule_id = entry["schedule_id"]

    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
        tab._on_delete_entry_clicked(entry)

    assert db.query_one("SELECT * FROM schedule WHERE id = ?", (schedule_id,)) is not None


def test_right_click_on_empty_cell_builds_and_shows_menu(qapp, db: Database) -> None:
    tab = ComposeScheduleTab(db)
    day, lesson = _free_slot(tab)
    row, col = lesson - 1, day - 1

    mock_menu = MagicMock()
    with patch.object(ComposeScheduleTab, "_build_context_menu", return_value=mock_menu) as build:
        tab._on_cell_context_menu(tab._table.visualRect(tab._table.model().index(row, col)).center())

    build.assert_called_once()
    args = build.call_args[0]
    assert args[1] == day
    assert args[2] == lesson
    assert args[3] == []
    mock_menu.exec.assert_called_once()


def test_right_click_on_difficulty_row_is_noop(qapp, db: Database) -> None:
    tab = ComposeScheduleTab(db)
    pos = tab._table.visualRect(tab._table.model().index(_DIFF_ROW, 0)).center()

    with patch.object(ComposeScheduleTab, "_build_context_menu") as build:
        tab._on_cell_context_menu(pos)

    build.assert_not_called()


def test_right_click_outside_any_cell_is_noop(qapp, db: Database) -> None:
    tab = ComposeScheduleTab(db)
    with patch.object(ComposeScheduleTab, "_build_context_menu") as build:
        tab._on_cell_context_menu(QPoint(-5, -5))
    build.assert_not_called()
