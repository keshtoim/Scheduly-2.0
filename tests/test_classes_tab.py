from unittest.mock import patch

from PySide6.QtWidgets import QMessageBox

from scheduly.db.connection import Database
from scheduly.ui.widgets.classes_tab import ClassesTab

_ID_ROLE = 256  # Qt.ItemDataRole.UserRole


def test_loads_all_classes_from_seed(qapp, db: Database) -> None:
    tab = ClassesTab(db)
    assert tab._table.rowCount() == db.scalar("SELECT COUNT(*) FROM classes")


def test_combos_populated_from_reference_tables(qapp, db: Database) -> None:
    tab = ClassesTab(db)
    assert tab._grade_combo.count() == db.scalar("SELECT COUNT(*) FROM grade_levels")
    assert tab._letter_combo.count() == db.scalar("SELECT COUNT(*) FROM class_letters")


def test_add_letter_then_add_class_with_it(qapp, db: Database) -> None:
    tab = ClassesTab(db)
    before_letters = tab._letter_combo.count()

    tab._new_letter_edit.setText("в")
    with patch.object(QMessageBox, "information"):
        tab._on_add_letter_clicked()

    assert tab._letter_combo.count() == before_letters + 1
    assert db.scalar("SELECT COUNT(*) FROM class_letters WHERE letter = 'В'") == 1
    assert tab._new_letter_edit.text() == ""

    idx_grade = tab._grade_combo.findText("11")
    idx_letter = tab._letter_combo.findText("В")
    tab._grade_combo.setCurrentIndex(idx_grade)
    tab._letter_combo.setCurrentIndex(idx_letter)

    before_rows = tab._table.rowCount()
    tab._on_add_clicked()
    assert tab._table.rowCount() == before_rows + 1
    names = [tab._table.item(r, 0).text() for r in range(tab._table.rowCount())]
    assert "11В" in names


def test_add_duplicate_letter_is_blocked(qapp, db: Database) -> None:
    tab = ClassesTab(db)
    existing_letter = db.scalar("SELECT letter FROM class_letters LIMIT 1")
    before = tab._letter_combo.count()

    tab._new_letter_edit.setText(existing_letter)
    with patch.object(QMessageBox, "warning") as warning:
        tab._on_add_letter_clicked()

    warning.assert_called_once()
    assert tab._letter_combo.count() == before


def test_double_click_renames_class_using_current_combo_selection(qapp, db: Database) -> None:
    tab = ClassesTab(db)
    row = next(r for r in range(tab._table.rowCount()) if tab._table.item(r, 0).text() == "1А")

    idx_grade = tab._grade_combo.findText("2")
    idx_letter = tab._letter_combo.findText("Б")
    tab._grade_combo.setCurrentIndex(idx_grade)
    tab._letter_combo.setCurrentIndex(idx_letter)

    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes) as question:
        tab._on_row_double_clicked(row, 0)

    question.assert_called_once()
    assert "1А" in question.call_args[0][2]
    assert "2Б" in question.call_args[0][2]
    names = [tab._table.item(r, 0).text() for r in range(tab._table.rowCount())]
    assert "1А" not in names


def test_double_click_without_selection_shows_info_and_keeps_data(qapp, db: Database) -> None:
    tab = ClassesTab(db)
    tab._grade_combo.setCurrentIndex(-1)
    old_text = tab._table.item(0, 0).text()

    with patch.object(QMessageBox, "information") as info:
        tab._on_row_double_clicked(0, 0)

    info.assert_called_once()
    assert tab._table.item(0, 0).text() == old_text


def test_delete_removes_class_without_workload(qapp, db: Database) -> None:
    from scheduly.services import references

    grade_level_id = db.scalar("SELECT id FROM grade_levels LIMIT 1")
    letter_id = db.scalar("SELECT id FROM class_letters LIMIT 1")
    class_id = references.add_class(db, grade_level_id=grade_level_id, letter_id=letter_id)

    tab = ClassesTab(db)
    row = next(r for r in range(tab._table.rowCount()) if tab._table.item(r, 0).data(_ID_ROLE) == class_id)
    before = tab._table.rowCount()
    tab._table.setCurrentCell(row, 0)

    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes), \
         patch.object(QMessageBox, "warning") as warning:
        tab._on_delete_clicked()

    warning.assert_not_called()
    assert tab._table.rowCount() == before - 1
    assert db.query_one("SELECT * FROM classes WHERE id = ?", (class_id,)) is None


def test_delete_blocked_when_class_has_workload(qapp, db: Database) -> None:
    tab = ClassesTab(db)
    used_id = db.scalar("SELECT class_id FROM workload LIMIT 1")
    row = next(r for r in range(tab._table.rowCount()) if tab._table.item(r, 0).data(_ID_ROLE) == used_id)
    before = tab._table.rowCount()
    tab._table.setCurrentCell(row, 0)

    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes), \
         patch.object(QMessageBox, "warning") as warning:
        tab._on_delete_clicked()

    warning.assert_called_once()
    assert tab._table.rowCount() == before
    assert db.query_one("SELECT * FROM classes WHERE id = ?", (used_id,)) is not None
