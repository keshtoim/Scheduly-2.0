from unittest.mock import patch

from PySide6.QtWidgets import QDialog, QMessageBox

from scheduly.db.connection import Database
from scheduly.ui.widgets.teachers_tab import TeachersTab

_ID_ROLE = 256  # Qt.ItemDataRole.UserRole


def test_loads_all_teachers_from_seed(qapp, db: Database) -> None:
    tab = TeachersTab(db)
    assert tab._table.rowCount() == db.scalar("SELECT COUNT(*) FROM teachers")


def test_add_with_zero_rate_defaults_to_one(qapp, db: Database) -> None:
    tab = TeachersTab(db)
    before = tab._table.rowCount()

    tab._last_name_edit.setText("Тестов")
    tab._first_name_edit.setText("Тест")
    tab._patronymic_edit.setText("Тестович")
    tab._rate_spin.setValue(0)
    tab._on_add_clicked()

    assert tab._table.rowCount() == before + 1
    assert db.scalar("SELECT rate FROM teachers WHERE last_name = 'Тестов'") == 1.0


def test_add_with_empty_last_name_is_noop(qapp, db: Database) -> None:
    tab = TeachersTab(db)
    before = tab._table.rowCount()
    tab._on_add_clicked()
    assert tab._table.rowCount() == before


def test_delete_removes_teacher_without_workload(qapp, db: Database) -> None:
    from scheduly.services import references

    # Свежедобавленный учитель заведомо без нагрузки — большинство
    # учителей из seed-данных нагрузку уже имеют, и удаление такого
    # учителя должно быть заблокировано триггером (см. тест ниже).
    teacher_id = references.add_teacher(
        db, last_name="Свежедобавленный", first_name="Без", patronymic="Нагрузки", rate=1.0
    )
    tab = TeachersTab(db)
    before = tab._table.rowCount()
    row = next(r for r in range(tab._table.rowCount()) if tab._table.item(r, 0).data(_ID_ROLE) == teacher_id)

    tab._table.setCurrentCell(row, 0)
    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes), \
         patch.object(QMessageBox, "warning") as warning:
        tab._on_delete_clicked()

    warning.assert_not_called()
    assert tab._table.rowCount() == before - 1
    assert db.query_one("SELECT * FROM teachers WHERE id = ?", (teacher_id,)) is None


def test_delete_blocked_when_teacher_has_workload(qapp, db: Database) -> None:
    tab = TeachersTab(db)
    before = tab._table.rowCount()
    teacher_id = db.scalar("SELECT teacher_id FROM workload LIMIT 1")
    row = next(r for r in range(tab._table.rowCount()) if tab._table.item(r, 0).data(_ID_ROLE) == teacher_id)
    tab._table.setCurrentCell(row, 0)

    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes), \
         patch.object(QMessageBox, "warning") as warning:
        tab._on_delete_clicked()

    warning.assert_called_once()
    assert tab._table.rowCount() == before
    assert db.query_one("SELECT * FROM teachers WHERE id = ?", (teacher_id,)) is not None


def test_double_click_edits_teacher(qapp, db: Database) -> None:
    tab = TeachersTab(db)
    teacher_id = tab._table.item(0, 0).data(_ID_ROLE)

    fake_dialog = type(
        "FakeDialog",
        (),
        {
            "DialogCode": QDialog.DialogCode,
            "__init__": lambda self, *a, **k: None,
            "exec": lambda self: QDialog.DialogCode.Accepted,
            "values": ["Новая", "Фамилия", "Отч", "15"],
        },
    )

    with patch("scheduly.ui.dialogs.quick_edit_dialog.QuickEditDialog", fake_dialog):
        tab._on_row_double_clicked(0, 0)

    row = dict(db.query_one("SELECT * FROM teachers WHERE id = ?", (teacher_id,)))
    assert row["last_name"] == "Новая"
    assert row["rate"] == 15.0


def test_double_click_cancel_keeps_data_unchanged(qapp, db: Database) -> None:
    tab = TeachersTab(db)
    teacher_id = tab._table.item(0, 0).data(_ID_ROLE)
    before = dict(db.query_one("SELECT * FROM teachers WHERE id = ?", (teacher_id,)))

    fake_dialog = type(
        "FakeDialog",
        (),
        {
            "DialogCode": QDialog.DialogCode,
            "__init__": lambda self, *a, **k: None,
            "exec": lambda self: QDialog.DialogCode.Rejected,
            "values": ["should", "not", "be", "used"],
        },
    )

    with patch("scheduly.ui.dialogs.quick_edit_dialog.QuickEditDialog", fake_dialog):
        tab._on_row_double_clicked(0, 0)

    after = dict(db.query_one("SELECT * FROM teachers WHERE id = ?", (teacher_id,)))
    assert before == after
