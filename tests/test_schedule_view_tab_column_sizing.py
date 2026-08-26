from PySide6.QtWidgets import QHeaderView

from scheduly.db.connection import Database
from scheduly.ui.widgets.schedule_view_tab import ScheduleViewTab


def test_all_classes_mode_class_and_lesson_columns_resize_to_contents(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)  # дефолт — «Все классы»
    header = tab._table.horizontalHeader()

    assert header.sectionResizeMode(0) == QHeaderView.ResizeMode.ResizeToContents
    assert header.sectionResizeMode(1) == QHeaderView.ResizeMode.ResizeToContents
    for col in range(2, tab._table.columnCount()):
        assert header.sectionResizeMode(col) == QHeaderView.ResizeMode.Stretch


def test_all_classes_mode_class_column_much_narrower_than_day_column(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    tab.resize(1280, 800)
    tab.show()
    from PySide6.QtWidgets import QApplication

    QApplication.processEvents()

    class_width = tab._table.columnWidth(0)
    day_width = tab._table.columnWidth(2)
    assert class_width < day_width / 2


def test_single_class_mode_all_day_columns_stretch_equally(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    tab._class_combo.setCurrentIndex(1)
    header = tab._table.horizontalHeader()

    for col in range(tab._table.columnCount()):
        assert header.sectionResizeMode(col) == QHeaderView.ResizeMode.Stretch


def test_switching_back_to_all_classes_restores_narrow_columns(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    tab._class_combo.setCurrentIndex(1)
    tab._class_combo.setCurrentIndex(0)  # обратно «Все классы»

    header = tab._table.horizontalHeader()
    assert header.sectionResizeMode(0) == QHeaderView.ResizeMode.ResizeToContents
    assert header.sectionResizeMode(1) == QHeaderView.ResizeMode.ResizeToContents
