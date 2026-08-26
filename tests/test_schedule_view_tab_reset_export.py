from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QMessageBox
from openpyxl import load_workbook

from scheduly.db.connection import Database
from scheduly.ui.widgets.schedule_view_tab import ScheduleViewTab


def test_filters_are_live_not_apply_button(qapp, db: Database) -> None:
    """Осознанное отступление от оригинала: комбобоксы пересчитывают
    сетку сразу, без отдельной кнопки «Применить»."""
    tab = ScheduleViewTab(db)
    before_cols = tab._table.columnCount()  # «Все классы»: Класс + Ур. + 5 дней = 7
    tab._day_combo.setCurrentIndex(1)
    assert tab._table.columnCount() == 3  # Класс + Ур. + 1 день
    assert tab._table.columnCount() != before_cols


def test_reset_restores_all_filters_and_search(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    tab._class_combo.setCurrentIndex(1)
    tab._level_combo.setCurrentIndex(2)
    tab._day_combo.setCurrentIndex(3)
    tab._week_combo.setCurrentIndex(1)
    tab._search_edit.setText("что-то")
    tab._apply_search_highlight()

    tab._on_reset_clicked()

    assert tab._class_combo.currentIndex() == 0
    assert tab._level_combo.currentIndex() == 0
    assert tab._day_combo.currentIndex() == 0
    assert tab._week_combo.currentIndex() == 0
    assert tab._search_edit.text() == ""
    assert tab._search_hint.text() == ""


def test_reset_rebuilds_grid_to_full_all_classes_view(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    tab._class_combo.setCurrentIndex(1)  # переключились в одиночный класс

    tab._on_reset_clicked()

    class_count = db.scalar("SELECT COUNT(*) FROM classes")
    assert tab._table.rowCount() == class_count * 8
    assert tab._table.columnCount() == 7


def test_export_button_saves_real_workbook(qapp, db: Database, tmp_path: Path) -> None:
    tab = ScheduleViewTab(db)
    out_path = str(tmp_path / "export.xlsx")

    with patch("scheduly.ui.widgets.schedule_view_tab.QFileDialog.getSaveFileName", return_value=(out_path, "")), \
         patch.object(QMessageBox, "information") as info:
        tab._on_export_clicked()

    info.assert_called_once()
    workbook = load_workbook(out_path)
    assert len(workbook.sheetnames) > 0


def test_export_button_cancelled_dialog_is_noop(qapp, db: Database, tmp_path: Path) -> None:
    tab = ScheduleViewTab(db)

    with patch("scheduly.ui.widgets.schedule_view_tab.QFileDialog.getSaveFileName", return_value=("", "")), \
         patch.object(QMessageBox, "information") as info:
        tab._on_export_clicked()

    info.assert_not_called()
