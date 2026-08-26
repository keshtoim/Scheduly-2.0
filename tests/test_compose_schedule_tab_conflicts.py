from unittest.mock import MagicMock, patch

from PySide6.QtWidgets import QDialog

from scheduly.db.connection import Database
from scheduly.models import Subgroup
from scheduly.ui.widgets.compose_schedule_tab import ComposeScheduleTab


def _make_teacher_conflict(db: Database):
    """Заводит настоящий конфликт учителя в обход сервисного слоя.

    Порядок INSERT важен: conflicts_view дедуплицирует пары через
    s1.id < s2.id, а get_class_conflicts фильтрует только по
    schedule_id_1 — унаследованная от оригинала (sp_GetClassConflicts /
    HighlightConflicts используют тот же паттерн) особенность: класс
    записи с БОЛЬШИМ id вообще не увидит свой конфликт в этой выборке.
    Поэтому здесь запись класса A вставляется первой, чтобы получить
    меньший id и попасть в выдачу для class_id_a.
    """
    from scheduly.services import workload as workload_svc

    teacher_id = db.scalar("SELECT teacher_id FROM workload LIMIT 1")
    wl_a = db.query_one("SELECT * FROM workload WHERE teacher_id = ? LIMIT 1", (teacher_id,))
    class_id_a = wl_a["class_id"]
    class_id_b = db.scalar("SELECT id FROM classes WHERE id != ?", (class_id_a,))
    subject_by_grade_id = db.scalar(
        """
        SELECT sbg.id FROM subjects_by_grade sbg
        JOIN classes c ON c.grade_level_id = sbg.grade_level_id
        WHERE c.id = ? AND sbg.id NOT IN (
            SELECT subject_by_grade_id FROM workload WHERE class_id = ?
        )
        LIMIT 1
        """,
        (class_id_b, class_id_b),
    )
    wl_b = workload_svc.add_workload(
        db, teacher_id=teacher_id, class_id=class_id_b,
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
    return class_id_a, class_id_b


def _select_class(tab: ComposeScheduleTab, class_id: int) -> None:
    index = next(i for i in range(tab._class_list.count()) if tab._class_list.item(i).data(256) == class_id)
    tab._class_list.setCurrentRow(index)


def test_conflicting_slot_is_flagged(qapp, db: Database) -> None:
    class_id_a, _ = _make_teacher_conflict(db)
    tab = ComposeScheduleTab(db)
    _select_class(tab, class_id_a)
    assert (5, 8) in tab._conflict_slots


def test_conflict_cancel_does_not_open_edit_dialog(qapp, db: Database) -> None:
    from scheduly.ui.dialogs.conflict_dialog import ConflictChoice

    class_id_a, _ = _make_teacher_conflict(db)
    tab = ComposeScheduleTab(db)
    _select_class(tab, class_id_a)

    mock_conflict = MagicMock()
    mock_conflict.choice = ConflictChoice.CANCEL
    with patch("scheduly.ui.dialogs.conflict_dialog.ConflictDialog", return_value=mock_conflict):
        with patch("scheduly.ui.dialogs.cell_edit_dialog.CellEditDialog") as mock_edit:
            tab._on_cell_clicked(7, 4)

    mock_edit.assert_not_called()


def test_conflict_edit_this_opens_edit_dialog_for_clicked_entry(qapp, db: Database) -> None:
    from scheduly.ui.dialogs.conflict_dialog import ConflictChoice

    class_id_a, _ = _make_teacher_conflict(db)
    tab = ComposeScheduleTab(db)
    _select_class(tab, class_id_a)
    expected = tab._slot_lessons[(5, 8)][0]

    mock_conflict = MagicMock()
    mock_conflict.choice = ConflictChoice.EDIT_THIS
    captured = {}
    fake_edit = type(
        "FakeDialog",
        (),
        {
            "DialogCode": QDialog.DialogCode,
            "__init__": lambda self, *a, **k: captured.update(k),
            "exec": lambda self: QDialog.DialogCode.Rejected,
        },
    )
    with patch("scheduly.ui.dialogs.conflict_dialog.ConflictDialog", return_value=mock_conflict):
        with patch("scheduly.ui.dialogs.cell_edit_dialog.CellEditDialog", fake_edit):
            tab._on_cell_clicked(7, 4)

    assert captured["existing"]["schedule_id"] == expected["schedule_id"]
    assert captured["class_id"] == class_id_a


def test_conflict_edit_other_opens_edit_dialog_for_other_entry(qapp, db: Database) -> None:
    from scheduly.ui.dialogs.conflict_dialog import ConflictChoice
    from scheduly.services import schedule as schedule_service

    class_id_a, _ = _make_teacher_conflict(db)
    tab = ComposeScheduleTab(db)
    _select_class(tab, class_id_a)
    this_entry = tab._slot_lessons[(5, 8)][0]
    other_entry = schedule_service.find_conflicting_lesson(db, this_entry["schedule_id"])

    mock_conflict = MagicMock()
    mock_conflict.choice = ConflictChoice.EDIT_OTHER
    captured = {}
    fake_edit = type(
        "FakeDialog",
        (),
        {
            "DialogCode": QDialog.DialogCode,
            "__init__": lambda self, *a, **k: captured.update(k),
            "exec": lambda self: QDialog.DialogCode.Rejected,
        },
    )
    with patch("scheduly.ui.dialogs.conflict_dialog.ConflictDialog", return_value=mock_conflict):
        with patch("scheduly.ui.dialogs.cell_edit_dialog.CellEditDialog", fake_edit):
            tab._on_cell_clicked(7, 4)

    assert captured["existing"]["schedule_id"] == other_entry["schedule_id"]
    # Известное ограничение оригинала: класс, в контексте которого
    # открывается диалог, — текущий выбранный, а не класс other_entry.
    assert captured["class_id"] == class_id_a


def test_multi_entry_menu_has_one_action_per_lesson_plus_add(qapp, db: Database) -> None:
    class_id = db.scalar("SELECT class_id FROM workload LIMIT 1")
    subject_by_grade_id = db.scalar(
        "SELECT subject_by_grade_id FROM workload WHERE class_id = ? LIMIT 1", (class_id,)
    )
    teacher_a, teacher_b = (r["id"] for r in db.query("SELECT id FROM teachers LIMIT 2"))
    classroom_a, classroom_b = (r["id"] for r in db.query("SELECT id FROM classrooms LIMIT 2"))

    from scheduly.services import schedule as schedule_service
    from scheduly.services import workload as workload_service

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
    _select_class(tab, class_id)
    lessons = tab._slot_lessons[(5, 8)]
    assert len(lessons) == 2

    menu = tab._build_context_menu(class_id, 5, 8, lessons)
    actions = menu.actions()
    # На каждый урок — «Изменить» + «Удалить», затем разделитель и «добавить».
    assert len(actions) == 6
    assert actions[0].text().startswith("✎ Изменить:")
    assert actions[1].text().startswith("🗑 Удалить:")
    assert actions[2].text().startswith("✎ Изменить:")
    assert actions[3].text().startswith("🗑 Удалить:")
    assert actions[4].isSeparator()
    assert actions[5].text() == "➕ Добавить ещё один урок в этот слот"


def test_multi_entry_menu_action_opens_edit_dialog_for_that_entry(qapp, db: Database) -> None:
    class_id = db.scalar("SELECT class_id FROM workload LIMIT 1")
    subject_by_grade_id = db.scalar(
        "SELECT subject_by_grade_id FROM workload WHERE class_id = ? LIMIT 1", (class_id,)
    )
    teacher_a, teacher_b = (r["id"] for r in db.query("SELECT id FROM teachers LIMIT 2"))
    classroom_a, classroom_b = (r["id"] for r in db.query("SELECT id FROM classrooms LIMIT 2"))

    from scheduly.services import schedule as schedule_service
    from scheduly.services import workload as workload_service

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
    _select_class(tab, class_id)
    lessons = tab._slot_lessons[(5, 8)]

    captured = {}
    fake_edit = type(
        "FakeDialog",
        (),
        {
            "DialogCode": QDialog.DialogCode,
            "__init__": lambda self, *a, **k: captured.update(k),
            "exec": lambda self: QDialog.DialogCode.Rejected,
        },
    )
    with patch("scheduly.ui.dialogs.cell_edit_dialog.CellEditDialog", fake_edit):
        menu = tab._build_context_menu(class_id, 5, 8, lessons)
        menu.actions()[0].trigger()

    assert captured["existing"]["schedule_id"] == lessons[0]["schedule_id"]


def test_multi_entry_menu_add_action_opens_dialog_without_existing(qapp, db: Database) -> None:
    class_id = db.scalar("SELECT class_id FROM workload LIMIT 1")
    subject_by_grade_id = db.scalar(
        "SELECT subject_by_grade_id FROM workload WHERE class_id = ? LIMIT 1", (class_id,)
    )
    teacher_a, teacher_b = (r["id"] for r in db.query("SELECT id FROM teachers LIMIT 2"))
    classroom_a, classroom_b = (r["id"] for r in db.query("SELECT id FROM classrooms LIMIT 2"))

    from scheduly.services import schedule as schedule_service
    from scheduly.services import workload as workload_service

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
    _select_class(tab, class_id)
    lessons = tab._slot_lessons[(5, 8)]

    captured = {"existing": "not-set"}
    fake_edit = type(
        "FakeDialog",
        (),
        {
            "DialogCode": QDialog.DialogCode,
            "__init__": lambda self, *a, **k: captured.update(k),
            "exec": lambda self: QDialog.DialogCode.Rejected,
        },
    )
    with patch("scheduly.ui.dialogs.cell_edit_dialog.CellEditDialog", fake_edit):
        menu = tab._build_context_menu(class_id, 5, 8, lessons)
        menu.actions()[-1].trigger()

    assert captured["existing"] is None
