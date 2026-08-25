from unittest.mock import patch

from PySide6.QtWidgets import QDialog

from scheduly.db.connection import Database
from scheduly.ui.widgets.compose_schedule_tab import ComposeScheduleTab

_DIFF_ROW = 8


def _fake_dialog(accept: bool):
    return type(
        "FakeDialog",
        (),
        {
            "DialogCode": QDialog.DialogCode,
            "__init__": lambda self, *a, **k: setattr(self, "kwargs", k),
            "exec": lambda self: QDialog.DialogCode.Accepted if accept else QDialog.DialogCode.Rejected,
        },
    )


def test_click_empty_cell_opens_add_dialog_with_no_existing(qapp, db: Database) -> None:
    tab = ComposeScheduleTab(db)
    class_id = tab._current_class_id()
    free_slot = next(
        (day, lesson)
        for day in range(1, 6)
        for lesson in range(1, 9)
        if (day, lesson) not in tab._slot_lessons
    )
    day, lesson = free_slot

    captured = {}
    fake = _fake_dialog(accept=False)
    original_init = fake.__init__

    def capturing_init(self, *a, **k):
        captured.update(k)
        original_init(self, *a, **k)

    fake.__init__ = capturing_init

    with patch("scheduly.ui.dialogs.cell_edit_dialog.CellEditDialog", fake):
        tab._on_cell_clicked(lesson - 1, day - 1)

    assert captured["class_id"] == class_id
    assert captured["day_of_week_id"] == day
    assert captured["lesson_number"] == lesson
    assert captured.get("existing") is None


def test_click_single_entry_cell_opens_edit_dialog_with_existing(qapp, db: Database) -> None:
    tab = ComposeScheduleTab(db)
    day, lesson = next(k for k, v in tab._slot_lessons.items() if len(v) == 1)
    expected_row = tab._slot_lessons[(day, lesson)][0]

    captured = {}
    fake = _fake_dialog(accept=False)
    original_init = fake.__init__

    def capturing_init(self, *a, **k):
        captured.update(k)
        original_init(self, *a, **k)

    fake.__init__ = capturing_init

    with patch("scheduly.ui.dialogs.cell_edit_dialog.CellEditDialog", fake):
        tab._on_cell_clicked(lesson - 1, day - 1)

    assert captured["existing"]["schedule_id"] == expected_row["schedule_id"]


def test_accepted_dialog_refreshes_grid(qapp, db: Database) -> None:
    from scheduly.services import workload as workload_service

    tab = ComposeScheduleTab(db)
    class_id = tab._current_class_id()
    day, lesson = next(
        (d, l) for d in range(1, 6) for l in range(1, 9) if (d, l) not in tab._slot_lessons
    )

    subject_by_grade_id = db.scalar(
        "SELECT subject_by_grade_id FROM workload WHERE class_id = ? LIMIT 1", (class_id,)
    )
    teacher_id = db.scalar("SELECT teacher_id FROM workload WHERE class_id = ? LIMIT 1", (class_id,))
    from scheduly.services import schedule as schedule_service

    workload_id = workload_service.resolve_workload_id(
        db, class_id=class_id, subject_by_grade_id=subject_by_grade_id, teacher_id=teacher_id
    )
    schedule_service.add_lesson(
        db, workload_id=workload_id, classroom_id=1, day_of_week_id=day, lesson_number_id=lesson
    )

    with patch("scheduly.ui.dialogs.cell_edit_dialog.CellEditDialog", _fake_dialog(accept=True)):
        tab._on_cell_clicked(lesson - 1, day - 1)

    assert (day, lesson) in tab._slot_lessons


def test_declined_dialog_does_not_refresh_grid(qapp, db: Database) -> None:
    tab = ComposeScheduleTab(db)
    day, lesson = next(
        (d, l) for d in range(1, 6) for l in range(1, 9) if (d, l) not in tab._slot_lessons
    )

    with patch("scheduly.ui.dialogs.cell_edit_dialog.CellEditDialog", _fake_dialog(accept=False)):
        tab._on_cell_clicked(lesson - 1, day - 1)

    assert (day, lesson) not in tab._slot_lessons


def test_click_difficulty_row_is_noop(qapp, db: Database) -> None:
    tab = ComposeScheduleTab(db)
    with patch("scheduly.ui.dialogs.cell_edit_dialog.CellEditDialog") as mock_dialog:
        tab._on_cell_clicked(_DIFF_ROW, 0)
    mock_dialog.assert_not_called()


def test_click_multi_entry_slot_opens_context_menu(qapp, db: Database) -> None:
    """Раньше клик по многоурочному слоту ничего не делал (заглушка);
    контекстное меню появилось отдельным коммитом — подробное покрытие
    самого меню в test_compose_schedule_tab_conflicts.py, здесь только
    факт, что _on_cell_clicked действительно его показывает, а не
    открывает CellEditDialog напрямую."""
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

    # QMenu.exec() — реальный Qt-биндинг, не перехватывается patch.object
    # (вызов уходит мимо Python-уровня диспетчеризации); поэтому мокаем
    # свой собственный _build_multi_entry_menu, а не сам QMenu.
    with patch("scheduly.ui.dialogs.cell_edit_dialog.CellEditDialog") as mock_dialog, \
         patch.object(ComposeScheduleTab, "_build_multi_entry_menu") as mock_build_menu:
        tab._on_cell_clicked(7, 4)

    mock_dialog.assert_not_called()
    mock_build_menu.assert_called_once()
    mock_build_menu.return_value.exec.assert_called_once()
