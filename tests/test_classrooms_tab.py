from unittest.mock import patch

from PySide6.QtWidgets import QDialog, QMessageBox

from scheduly.db.connection import Database
from scheduly.ui.widgets.classrooms_tab import ClassroomsTab

_ID_ROLE = 256  # Qt.ItemDataRole.UserRole


def _fake_edit_dialog(number: int, capacity: int, type_id: int):
    return type(
        "FakeDialog",
        (),
        {
            "DialogCode": QDialog.DialogCode,
            "__init__": lambda self, *a, **k: None,
            "exec": lambda self: QDialog.DialogCode.Accepted,
            "number": number,
            "capacity": capacity,
            "type_id": type_id,
        },
    )


def test_loads_all_classrooms_from_seed(qapp, db: Database) -> None:
    tab = ClassroomsTab(db)
    assert tab._table.rowCount() == db.scalar("SELECT COUNT(*) FROM classrooms")


def test_type_combo_populated_from_classroom_types(qapp, db: Database) -> None:
    tab = ClassroomsTab(db)
    expected = db.scalar("SELECT COUNT(*) FROM classroom_types")
    assert tab._type_combo.count() == expected


def test_add_with_zero_capacity_defaults_to_thirty(qapp, db: Database) -> None:
    tab = ClassroomsTab(db)
    before = tab._table.rowCount()

    tab._number_spin.setValue(999)
    tab._capacity_spin.setValue(0)
    tab._type_combo.setCurrentIndex(0)
    tab._on_add_clicked()

    assert tab._table.rowCount() == before + 1
    row = db.query_one("SELECT * FROM classrooms WHERE number = 999")
    assert row["capacity"] == 30


def test_add_duplicate_number_is_blocked(qapp, db: Database) -> None:
    tab = ClassroomsTab(db)
    existing_number = db.scalar("SELECT number FROM classrooms LIMIT 1")
    before = tab._table.rowCount()

    tab._number_spin.setValue(existing_number)
    tab._capacity_spin.setValue(20)
    tab._type_combo.setCurrentIndex(0)
    with patch.object(QMessageBox, "warning") as warning:
        tab._on_add_clicked()

    warning.assert_called_once()
    assert tab._table.rowCount() == before


def test_add_with_zero_number_is_noop(qapp, db: Database) -> None:
    tab = ClassroomsTab(db)
    before = tab._table.rowCount()
    tab._number_spin.setValue(0)
    tab._on_add_clicked()
    assert tab._table.rowCount() == before


def test_double_click_edits_classroom(qapp, db: Database) -> None:
    tab = ClassroomsTab(db)
    classroom_id = tab._table.item(0, 0).data(_ID_ROLE)
    other_type_id = db.scalar(
        "SELECT id FROM classroom_types WHERE id != (SELECT classroom_type_id FROM classrooms WHERE id = ?)",
        (classroom_id,),
    )

    fake_dialog = _fake_edit_dialog(number=777, capacity=45, type_id=other_type_id)
    with patch("scheduly.ui.dialogs.quick_edit_classroom_dialog.QuickEditClassroomDialog", fake_dialog):
        tab._on_row_double_clicked(0, 0)

    row = dict(db.query_one("SELECT * FROM classrooms WHERE id = ?", (classroom_id,)))
    assert row["number"] == 777
    assert row["capacity"] == 45
    assert row["classroom_type_id"] == other_type_id


def test_delete_removes_classroom_not_in_schedule(qapp, db: Database) -> None:
    from scheduly.services import references

    type_id = db.scalar("SELECT id FROM classroom_types LIMIT 1")
    classroom_id = references.add_classroom(db, number=888, capacity=25, classroom_type_id=type_id)
    tab = ClassroomsTab(db)
    before = tab._table.rowCount()
    row = next(r for r in range(tab._table.rowCount()) if tab._table.item(r, 0).data(_ID_ROLE) == classroom_id)
    tab._table.setCurrentCell(row, 0)

    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes), \
         patch.object(QMessageBox, "warning") as warning:
        tab._on_delete_clicked()

    warning.assert_not_called()
    assert tab._table.rowCount() == before - 1
    assert db.query_one("SELECT * FROM classrooms WHERE id = ?", (classroom_id,)) is None


def test_delete_blocked_when_classroom_used_in_schedule(qapp, db: Database) -> None:
    tab = ClassroomsTab(db)
    before = tab._table.rowCount()
    used_id = db.scalar("SELECT classroom_id FROM schedule LIMIT 1")
    row = next(r for r in range(tab._table.rowCount()) if tab._table.item(r, 0).data(_ID_ROLE) == used_id)
    tab._table.setCurrentCell(row, 0)

    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes), \
         patch.object(QMessageBox, "warning") as warning:
        tab._on_delete_clicked()

    warning.assert_called_once()
    assert tab._table.rowCount() == before
    assert db.query_one("SELECT * FROM classrooms WHERE id = ?", (used_id,)) is not None
