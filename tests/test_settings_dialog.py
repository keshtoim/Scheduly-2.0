from unittest.mock import patch

from PySide6.QtWidgets import QMessageBox

from scheduly.db.connection import Database
from scheduly.services import settings
from scheduly.ui.dialogs.settings_dialog import SettingsDialog


def test_loads_one_row_per_class_with_current_limits(qapp, db: Database) -> None:
    dlg = SettingsDialog(db)
    assert dlg._table.rowCount() == db.scalar("SELECT COUNT(*) FROM classes")

    row = next(r for r in range(dlg._table.rowCount()) if dlg._table.item(r, 0).text() == "5А")
    assert dlg._table.cellWidget(row, 1).value() == 6


def test_loads_saved_override_instead_of_default(qapp, db: Database) -> None:
    settings.save_overrides(db, {"1А": 3})
    dlg = SettingsDialog(db)

    row = next(r for r in range(dlg._table.rowCount()) if dlg._table.item(r, 0).text() == "1А")
    assert dlg._table.cellWidget(row, 1).value() == 3


def test_class_name_column_is_read_only(qapp, db: Database) -> None:
    from PySide6.QtCore import Qt

    dlg = SettingsDialog(db)
    item = dlg._table.item(0, 0)
    assert not item.flags() & Qt.ItemFlag.ItemIsEditable


def test_spinbox_range_prevents_invalid_values(qapp, db: Database) -> None:
    dlg = SettingsDialog(db)
    spin = dlg._table.cellWidget(0, 1)
    spin.setValue(0)
    assert spin.value() >= 1
    spin.setValue(999)
    assert spin.value() <= 8


def test_save_persists_all_rows_and_shows_confirmation(qapp, db: Database) -> None:
    dlg = SettingsDialog(db)
    dlg._table.cellWidget(0, 1).setValue(3)

    with patch.object(QMessageBox, "information") as info:
        dlg._on_save_clicked()

    info.assert_called_once()
    saved = settings.load_overrides(db)
    assert len(saved) == dlg._table.rowCount()
    assert saved[dlg._table.item(0, 0).text()] == 3


def test_save_reflects_in_get_lesson_limit(qapp, db: Database) -> None:
    dlg = SettingsDialog(db)
    row = next(r for r in range(dlg._table.rowCount()) if dlg._table.item(r, 0).text() == "5А")
    dlg._table.cellWidget(row, 1).setValue(4)

    with patch.object(QMessageBox, "information"):
        dlg._on_save_clicked()

    assert settings.get_lesson_limit(db, "5А") == 4


def test_defaults_button_resets_without_saving(qapp, db: Database) -> None:
    dlg = SettingsDialog(db)
    row = next(r for r in range(dlg._table.rowCount()) if dlg._table.item(r, 0).text() == "1А")
    dlg._table.cellWidget(row, 1).setValue(2)

    dlg._on_defaults_clicked()

    assert dlg._table.cellWidget(row, 1).value() == 5  # дефолт для 1А
    assert settings.load_overrides(db) == {}  # ничего не сохранено


def test_defaults_button_falls_back_to_seven_for_unknown_class(qapp, db: Database) -> None:
    from scheduly.services import references

    class_id = references.add_class(
        db,
        grade_level_id=db.scalar("SELECT id FROM grade_levels WHERE grade = 11"),
        letter_id=references.add_class_letter(db, "В"),
    )
    dlg = SettingsDialog(db)
    row = next(r for r in range(dlg._table.rowCount()) if dlg._table.item(r, 0).text() == "11В")
    dlg._table.cellWidget(row, 1).setValue(2)

    dlg._on_defaults_clicked()

    assert dlg._table.cellWidget(row, 1).value() == 7
