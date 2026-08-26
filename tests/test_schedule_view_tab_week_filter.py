from scheduly.db.connection import Database
from scheduly.models import WeekParity
from scheduly.services import schedule as schedule_service
from scheduly.services import workload as workload_service
from scheduly.ui.widgets.schedule_cell_delegate import ENTRIES_ROLE
from scheduly.ui.widgets.schedule_view_tab import ScheduleViewTab


def _add_odd_week_lesson(db: Database) -> int:
    class_id = db.scalar("SELECT class_id FROM workload LIMIT 1")
    subject_by_grade_id = db.scalar(
        "SELECT subject_by_grade_id FROM workload WHERE class_id = ? LIMIT 1", (class_id,)
    )
    teacher_id = db.scalar("SELECT teacher_id FROM workload WHERE class_id = ? LIMIT 1", (class_id,))
    workload_id = workload_service.resolve_workload_id(
        db, class_id=class_id, subject_by_grade_id=subject_by_grade_id, teacher_id=teacher_id
    )
    schedule_service.add_lesson(
        db, workload_id=workload_id, classroom_id=1, day_of_week_id=5, lesson_number_id=8,
        week_parity=WeekParity.ODD,
    )
    return class_id


def test_week_combo_has_three_options(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    assert [tab._week_combo.itemText(i) for i in range(tab._week_combo.count())] == [
        "Обе недели", "Нечётная", "Чётная",
    ]


def test_every_week_view_shows_parity_prefix(qapp, db: Database) -> None:
    class_id = _add_odd_week_lesson(db)
    tab = ScheduleViewTab(db)
    tab._class_combo.setCurrentIndex(tab._class_combo.findData(class_id))
    entry = tab._table.item(7, 4).data(ENTRIES_ROLE)[0]
    assert entry.text.startswith("[Нч]")


def test_odd_week_filter_keeps_lesson_but_hides_redundant_prefix(qapp, db: Database) -> None:
    class_id = _add_odd_week_lesson(db)
    tab = ScheduleViewTab(db)
    tab._class_combo.setCurrentIndex(tab._class_combo.findData(class_id))
    tab._week_combo.setCurrentIndex(1)  # Нечётная

    item = tab._table.item(7, 4)
    assert item is not None
    entries = item.data(ENTRIES_ROLE)
    assert entries
    assert not entries[0].text.startswith("[Нч]")


def test_even_week_filter_hides_odd_only_lesson(qapp, db: Database) -> None:
    class_id = _add_odd_week_lesson(db)
    tab = ScheduleViewTab(db)
    tab._class_combo.setCurrentIndex(tab._class_combo.findData(class_id))
    tab._week_combo.setCurrentIndex(2)  # Чётная

    item = tab._table.item(7, 4)
    assert item is None or not item.data(ENTRIES_ROLE)


def test_week_filter_applies_in_all_classes_mode_too(qapp, db: Database) -> None:
    _add_odd_week_lesson(db)
    tab = ScheduleViewTab(db)  # дефолт — «Все классы»
    tab._week_combo.setCurrentIndex(2)  # Чётная — синтетический урок не должен показаться

    total = 0
    for row in range(tab._table.rowCount()):
        for col in range(2, tab._table.columnCount()):
            item = tab._table.item(row, col)
            entries = item.data(ENTRIES_ROLE) if item is not None else None
            if entries:
                total += len(entries)

    expected = db.scalar("SELECT COUNT(*) FROM schedule WHERE week_parity IN (0, 2)")
    assert total == expected
