from unittest.mock import patch

from PySide6.QtWidgets import QDialog, QMessageBox

from scheduly.db.connection import Database
from scheduly.services import references
from scheduly.ui.dialogs.cell_edit_dialog import CellEditDialog


def _class_id(db: Database, class_name: str = "1А") -> int:
    return next(c["id"] for c in references.list_classes(db) if c["class_name"] == class_name)


def _free_slot(db: Database, class_id: int, day: int) -> int:
    used = {
        r["lesson_number"]
        for r in db.query(
            "SELECT lesson_number FROM schedule_view WHERE class_id = ? AND day_of_week_id = ?",
            (class_id, day),
        )
    }
    return next(l for l in range(1, 9) if l not in used)


def test_new_lesson_dialog_hides_delete_button(qapp, db: Database) -> None:
    class_id = _class_id(db)
    lesson = _free_slot(db, class_id, day=5)
    dlg = CellEditDialog(db, class_id=class_id, day_of_week_id=5, lesson_number=lesson)
    dlg.show()
    qapp.processEvents()
    assert not dlg._delete_button.isVisible()


def test_edit_lesson_dialog_shows_delete_button_and_preselects_values(qapp, db: Database) -> None:
    class_id = _class_id(db)
    existing = db.query_one("SELECT * FROM schedule_view WHERE class_id = ? LIMIT 1", (class_id,))
    dlg = CellEditDialog(
        db, class_id=class_id, day_of_week_id=existing["day_of_week_id"],
        lesson_number=existing["lesson_number"], existing=existing,
    )
    dlg.show()
    qapp.processEvents()

    assert dlg._delete_button.isVisible()
    assert dlg._subject_combo.currentData() == existing["subject_by_grade_id"]
    assert dlg._teacher_combo.currentData() == existing["teacher_id"]
    assert dlg._classroom_combo.currentData() == existing["classroom_id"]


def test_busy_teacher_marked_and_sorted_last(qapp, db: Database) -> None:
    class_id = db.scalar(
        "SELECT class_id FROM workload GROUP BY class_id HAVING COUNT(DISTINCT teacher_id) > 1 LIMIT 1"
    )
    lesson = db.query_one("SELECT * FROM schedule_view WHERE class_id = ? LIMIT 1", (class_id,))
    busy_teacher_id = lesson["teacher_id"]

    dlg = CellEditDialog(
        db, class_id=class_id, day_of_week_id=lesson["day_of_week_id"], lesson_number=lesson["lesson_number"]
    )
    items = [dlg._teacher_combo.itemText(i) for i in range(dlg._teacher_combo.count())]
    busy_index = dlg._teacher_combo.findData(busy_teacher_id)

    assert "⛔ ЗАНЯТ" in items[busy_index]
    free_indexes = [i for i in range(dlg._teacher_combo.count()) if "⛔" not in items[i]]
    assert all(i < busy_index for i in free_indexes) or not free_indexes


def test_save_new_lesson_persists(qapp, db: Database) -> None:
    class_id = _class_id(db)
    lesson = _free_slot(db, class_id, day=5)
    dlg = CellEditDialog(db, class_id=class_id, day_of_week_id=5, lesson_number=lesson)

    dlg._on_save_clicked()

    assert dlg.result() == QDialog.DialogCode.Accepted
    row = db.query_one(
        "SELECT * FROM schedule s JOIN workload w ON s.workload_id = w.id "
        "WHERE w.class_id = ? AND s.day_of_week_id = 5 AND s.lesson_number_id = ?",
        (class_id, lesson),
    )
    assert row is not None


def test_save_without_selection_shows_warning_and_stays_open(qapp, db: Database) -> None:
    class_id = db.scalar(
        "SELECT id FROM classes WHERE id NOT IN (SELECT DISTINCT class_id FROM workload)"
    )
    if class_id is None:
        import pytest

        pytest.skip("в seed-данных нет класса без нагрузки")

    dlg = CellEditDialog(db, class_id=class_id, day_of_week_id=1, lesson_number=1)
    with patch.object(QMessageBox, "warning") as warning:
        dlg._on_save_clicked()
    warning.assert_called_once()
    assert dlg.result() != QDialog.DialogCode.Accepted


def test_editing_existing_lesson_updates_classroom(qapp, db: Database) -> None:
    class_id = _class_id(db)
    existing = db.query_one("SELECT * FROM schedule_view WHERE class_id = ? LIMIT 1", (class_id,))
    other_room_id = db.scalar(
        "SELECT id FROM classrooms WHERE id != ? LIMIT 1", (existing["classroom_id"],)
    )
    dlg = CellEditDialog(
        db, class_id=class_id, day_of_week_id=existing["day_of_week_id"],
        lesson_number=existing["lesson_number"], existing=existing,
    )
    index = dlg._classroom_combo.findData(other_room_id)
    dlg._classroom_combo.setCurrentIndex(index)

    dlg._on_save_clicked()

    assert dlg.result() == QDialog.DialogCode.Accepted
    row = db.query_one("SELECT * FROM schedule WHERE id = ?", (existing["schedule_id"],))
    assert row["classroom_id"] == other_room_id


def test_delete_confirmed_removes_lesson(qapp, db: Database) -> None:
    class_id = _class_id(db)
    existing = db.query_one("SELECT * FROM schedule_view WHERE class_id = ? LIMIT 1", (class_id,))
    dlg = CellEditDialog(
        db, class_id=class_id, day_of_week_id=existing["day_of_week_id"],
        lesson_number=existing["lesson_number"], existing=existing,
    )

    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
        dlg._on_delete_clicked()

    assert dlg.result() == QDialog.DialogCode.Accepted
    assert db.query_one("SELECT * FROM schedule WHERE id = ?", (existing["schedule_id"],)) is None


def test_delete_declined_keeps_lesson(qapp, db: Database) -> None:
    class_id = _class_id(db)
    existing = db.query_one("SELECT * FROM schedule_view WHERE class_id = ? LIMIT 1", (class_id,))
    dlg = CellEditDialog(
        db, class_id=class_id, day_of_week_id=existing["day_of_week_id"],
        lesson_number=existing["lesson_number"], existing=existing,
    )

    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
        dlg._on_delete_clicked()

    assert dlg.result() != QDialog.DialogCode.Accepted
    assert db.query_one("SELECT * FROM schedule WHERE id = ?", (existing["schedule_id"],)) is not None


def test_day_limit_warning_blocks_save_when_declined(qapp, db: Database) -> None:
    class_id = _class_id(db)  # 1А достигает лимита 5 уроков хотя бы в один день в seed-данных
    day = next(
        d for d in range(1, 6)
        if db.scalar(
            "SELECT COUNT(*) FROM schedule s JOIN workload w ON s.workload_id = w.id "
            "WHERE w.class_id = ? AND s.day_of_week_id = ?",
            (class_id, d),
        ) >= 5
    )
    lesson = _free_slot(db, class_id, day=day)

    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No) as question:
        dlg = CellEditDialog(db, class_id=class_id, day_of_week_id=day, lesson_number=lesson)
        dlg._on_save_clicked()

    question.assert_called_once()
    assert "лимит" in question.call_args[0][2]
    assert dlg.result() != QDialog.DialogCode.Accepted
    row = db.query_one(
        "SELECT * FROM schedule s JOIN workload w ON s.workload_id = w.id "
        "WHERE w.class_id = ? AND s.day_of_week_id = ? AND s.lesson_number_id = ?",
        (class_id, day, lesson),
    )
    assert row is None


def test_day_limit_warning_allows_save_when_confirmed(qapp, db: Database) -> None:
    class_id = _class_id(db)
    day = next(
        d for d in range(1, 6)
        if db.scalar(
            "SELECT COUNT(*) FROM schedule s JOIN workload w ON s.workload_id = w.id "
            "WHERE w.class_id = ? AND s.day_of_week_id = ?",
            (class_id, d),
        ) >= 5
    )
    lesson = _free_slot(db, class_id, day=day)

    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
        dlg = CellEditDialog(db, class_id=class_id, day_of_week_id=day, lesson_number=lesson)
        dlg._on_save_clicked()

    assert dlg.result() == QDialog.DialogCode.Accepted
    row = db.query_one(
        "SELECT * FROM schedule s JOIN workload w ON s.workload_id = w.id "
        "WHERE w.class_id = ? AND s.day_of_week_id = ? AND s.lesson_number_id = ?",
        (class_id, day, lesson),
    )
    assert row is not None
