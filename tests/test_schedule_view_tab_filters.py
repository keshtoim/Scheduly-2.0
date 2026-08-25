from scheduly.db.connection import Database
from scheduly.ui.widgets.schedule_cell_delegate import ENTRIES_ROLE
from scheduly.ui.widgets.schedule_view_tab import ScheduleViewTab


def _filled_cells(tab: ScheduleViewTab) -> set[tuple[int, int]]:
    return {
        (r, c)
        for r in range(tab._table.rowCount())
        for c in range(tab._table.columnCount())
        if tab._table.item(r, c) is not None and tab._table.item(r, c).data(ENTRIES_ROLE)
    }


def test_teacher_combo_lists_all_teachers_plus_all_option(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    assert tab._teacher_combo.count() == db.scalar("SELECT COUNT(*) FROM teachers") + 1
    assert tab._teacher_combo.itemText(0) == "Все учителя"
    assert tab._teacher_combo.itemData(0) is None


def test_day_filter_narrows_to_single_column(qapp, db: Database) -> None:
    """День-фильтр реально убирает столбцы (как и оригинал), а не просто
    прячет их содержимое — поэтому после фильтра остаётся ровно один
    столбец, а не пять с четырьмя пустыми."""
    tab = ScheduleViewTab(db)
    tab._class_combo.setCurrentIndex(1)
    before = _filled_cells(tab)
    assert before  # класс должен что-то показывать

    tab._day_combo.setCurrentIndex(2)  # Вторник = второй день (индекс данных 2)

    assert tab._table.columnCount() == 1
    assert tab._table.horizontalHeaderItem(0).text() == "Вторник"


def test_day_filter_reset_restores_all_columns(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    tab._class_combo.setCurrentIndex(1)
    before = _filled_cells(tab)

    tab._day_combo.setCurrentIndex(1)
    assert tab._table.columnCount() == 1
    tab._day_combo.setCurrentIndex(0)  # «Все дни»

    assert tab._table.columnCount() == 5
    assert _filled_cells(tab) == before


def test_teacher_filter_only_shows_that_teachers_lessons(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    tab._class_combo.setCurrentIndex(1)
    class_id = tab._class_combo.currentData()
    teacher_id = db.scalar(
        "SELECT teacher_id FROM workload WHERE class_id = ? LIMIT 1", (class_id,)
    )
    index = tab._teacher_combo.findData(teacher_id)
    tab._teacher_combo.setCurrentIndex(index)

    expected = db.scalar(
        """
        SELECT COUNT(*) FROM schedule_view
        WHERE class_id = ? AND teacher_id = ?
        """,
        (class_id, teacher_id),
    )
    filled = _filled_cells(tab)
    assert len(filled) == expected


def test_combined_day_and_teacher_filters(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    tab._class_combo.setCurrentIndex(1)
    class_id = tab._class_combo.currentData()
    lesson = db.query_one(
        "SELECT * FROM schedule_view WHERE class_id = ? LIMIT 1", (class_id,)
    )

    tab._day_combo.setCurrentIndex(lesson["day_of_week_id"])
    tab._teacher_combo.setCurrentIndex(tab._teacher_combo.findData(lesson["teacher_id"]))

    # После фильтра по дню остаётся ровно один столбец — искомого дня.
    assert tab._table.columnCount() == 1
    item = tab._table.item(lesson["lesson_number"] - 1, 0)
    assert item is not None
    assert item.data(ENTRIES_ROLE)
