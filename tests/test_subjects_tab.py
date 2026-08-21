from unittest.mock import patch

from PySide6.QtWidgets import QDialog, QMessageBox

from scheduly.db.connection import Database
from scheduly.ui.widgets.subjects_tab import SubjectsTab

_ID_ROLE = 256  # Qt.ItemDataRole.UserRole


def test_loads_all_subjects_from_seed(qapp, db: Database) -> None:
    tab = SubjectsTab(db)
    assert tab._table.rowCount() == db.scalar("SELECT COUNT(*) FROM subjects")


def test_add_subject(qapp, db: Database) -> None:
    tab = SubjectsTab(db)
    before = tab._table.rowCount()

    tab._name_edit.setText("Астрономия")
    tab._on_add_clicked()

    assert tab._table.rowCount() == before + 1
    assert db.scalar("SELECT COUNT(*) FROM subjects WHERE name = 'Астрономия'") == 1
    assert tab._name_edit.text() == ""


def test_add_with_empty_name_is_noop(qapp, db: Database) -> None:
    tab = SubjectsTab(db)
    before = tab._table.rowCount()
    tab._on_add_clicked()
    assert tab._table.rowCount() == before


def test_delete_removes_subject_without_grade_links(qapp, db: Database) -> None:
    from scheduly.services import references

    subject_id = references.add_subject(db, "Свежедобавленный предмет")
    tab = SubjectsTab(db)
    before = tab._table.rowCount()
    row = next(r for r in range(tab._table.rowCount()) if tab._table.item(r, 0).data(_ID_ROLE) == subject_id)
    tab._table.setCurrentCell(row, 0)

    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes), \
         patch.object(QMessageBox, "warning") as warning:
        tab._on_delete_clicked()

    warning.assert_not_called()
    assert tab._table.rowCount() == before - 1
    assert db.query_one("SELECT * FROM subjects WHERE id = ?", (subject_id,)) is None


def test_delete_blocked_when_subject_used_in_grade_program(qapp, db: Database) -> None:
    tab = SubjectsTab(db)
    before = tab._table.rowCount()
    subject_id = db.scalar("SELECT subject_id FROM subjects_by_grade LIMIT 1")
    row = next(r for r in range(tab._table.rowCount()) if tab._table.item(r, 0).data(_ID_ROLE) == subject_id)
    tab._table.setCurrentCell(row, 0)

    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes), \
         patch.object(QMessageBox, "warning") as warning:
        tab._on_delete_clicked()

    warning.assert_called_once()
    assert tab._table.rowCount() == before
    assert db.query_one("SELECT * FROM subjects WHERE id = ?", (subject_id,)) is not None


def test_double_click_edits_subject_name(qapp, db: Database) -> None:
    tab = SubjectsTab(db)
    subject_id = tab._table.item(0, 0).data(_ID_ROLE)

    fake_dialog = type(
        "FakeDialog",
        (),
        {
            "DialogCode": QDialog.DialogCode,
            "__init__": lambda self, *a, **k: None,
            "exec": lambda self: QDialog.DialogCode.Accepted,
            "values": ["Переименованный предмет"],
        },
    )

    with patch("scheduly.ui.dialogs.quick_edit_dialog.QuickEditDialog", fake_dialog):
        tab._on_row_double_clicked(0, 0)

    assert db.scalar("SELECT name FROM subjects WHERE id = ?", (subject_id,)) == "Переименованный предмет"


def test_double_click_with_blank_name_is_ignored(qapp, db: Database) -> None:
    tab = SubjectsTab(db)
    subject_id = tab._table.item(0, 0).data(_ID_ROLE)
    original_name = db.scalar("SELECT name FROM subjects WHERE id = ?", (subject_id,))

    fake_dialog = type(
        "FakeDialog",
        (),
        {
            "DialogCode": QDialog.DialogCode,
            "__init__": lambda self, *a, **k: None,
            "exec": lambda self: QDialog.DialogCode.Accepted,
            "values": ["   "],
        },
    )

    with patch("scheduly.ui.dialogs.quick_edit_dialog.QuickEditDialog", fake_dialog):
        tab._on_row_double_clicked(0, 0)

    assert db.scalar("SELECT name FROM subjects WHERE id = ?", (subject_id,)) == original_name
