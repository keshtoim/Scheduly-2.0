from scheduly.db.connection import Database
from scheduly.models import Subgroup, WeekParity
from scheduly.services import schedule as schedule_service
from scheduly.services import workload as workload_service
from scheduly.ui.widgets.compose_schedule_tab import ComposeScheduleTab
from scheduly.ui.widgets.schedule_cell_delegate import ENTRIES_ROLE

_DIFF_ROW = 8


def _entries(tab: ComposeScheduleTab, row: int, col: int):
    item = tab._table.item(row, col)
    return item.data(ENTRIES_ROLE) if item is not None else None


def test_loads_all_classes_from_seed(qapp, db: Database) -> None:
    tab = ComposeScheduleTab(db)
    assert tab._class_list.count() == db.scalar("SELECT COUNT(*) FROM classes")
    assert tab._current_class_id() is not None


def test_empty_slots_show_plus_placeholder(qapp, db: Database) -> None:
    tab = ComposeScheduleTab(db)
    empty_found = False
    for row in range(8):
        for col in range(5):
            item = tab._table.item(row, col)
            if item is not None and item.data(ENTRIES_ROLE) is None:
                assert item.text() == "+"
                empty_found = True
    assert empty_found


def test_filled_slot_matches_real_lesson(qapp, db: Database) -> None:
    tab = ComposeScheduleTab(db)
    class_id = tab._current_class_id()
    lesson = db.query_one(
        "SELECT * FROM schedule_view WHERE class_id = ? LIMIT 1", (class_id,)
    )
    entries = _entries(tab, lesson["lesson_number"] - 1, lesson["day_of_week_id"] - 1)
    assert entries is not None
    assert len(entries) == 1
    assert lesson["subject_name"] in entries[0].text
    assert lesson["teacher_full_name"] in entries[0].text


def test_switching_class_rebuilds_grid(qapp, db: Database) -> None:
    tab = ComposeScheduleTab(db)
    first_class_id = tab._current_class_id()
    tab._class_list.setCurrentRow(1)
    assert tab._current_class_id() != first_class_id


def test_difficulty_row_matches_manual_sum(qapp, db: Database) -> None:
    tab = ComposeScheduleTab(db)
    class_id = tab._current_class_id()
    expected = db.scalar(
        "SELECT SUM(difficulty) FROM schedule_view WHERE class_id = ? AND day_of_week_id = 1",
        (class_id,),
    ) or 0
    assert tab._table.item(_DIFF_ROW, 0).text() == (str(expected) if expected > 0 else "—")


def test_week_view_odd_excludes_even_only_lessons(qapp, db: Database) -> None:
    class_id = db.scalar("SELECT class_id FROM workload LIMIT 1")
    subject_by_grade_id = db.scalar(
        """
        SELECT sbg.id FROM subjects_by_grade sbg
        JOIN classes c ON c.grade_level_id = sbg.grade_level_id
        WHERE c.id = ? AND sbg.id NOT IN (
            SELECT subject_by_grade_id FROM workload WHERE class_id = ?
        )
        LIMIT 1
        """,
        (class_id, class_id),
    )
    teacher_id = db.scalar("SELECT id FROM teachers LIMIT 1")
    classroom_id = db.scalar("SELECT id FROM classrooms LIMIT 1")

    wl = workload_service.add_workload(
        db, teacher_id=teacher_id, class_id=class_id,
        subject_by_grade_id=subject_by_grade_id, hours_per_week=1,
    )
    schedule_service.add_lesson(
        db, workload_id=wl, classroom_id=classroom_id,
        day_of_week_id=5, lesson_number_id=8, week_parity=WeekParity.EVEN,
    )

    tab = ComposeScheduleTab(db)
    index = next(i for i in range(tab._class_list.count()) if tab._class_list.item(i).data(256) == class_id)
    tab._class_list.setCurrentRow(index)

    assert _entries(tab, 7, 4) is not None  # обе недели — виден

    tab._radio_odd.setChecked(True)
    assert _entries(tab, 7, 4) is None  # чётный урок скрыт при фильтре "нечётная"

    tab._radio_even.setChecked(True)
    assert _entries(tab, 7, 4) is not None


def test_multiple_subgroups_stack_in_one_cell(qapp, db: Database) -> None:
    class_id = db.scalar("SELECT class_id FROM workload LIMIT 1")
    subject_by_grade_id = db.scalar(
        "SELECT subject_by_grade_id FROM workload WHERE class_id = ? LIMIT 1", (class_id,)
    )
    teacher_a, teacher_b = (r["id"] for r in db.query("SELECT id FROM teachers LIMIT 2"))
    classroom_a, classroom_b = (r["id"] for r in db.query("SELECT id FROM classrooms LIMIT 2"))

    wl1 = workload_service.add_workload(
        db, teacher_id=teacher_a, class_id=class_id, subject_by_grade_id=subject_by_grade_id,
        hours_per_week=1, subgroup=Subgroup.FIRST,
    )
    wl2 = workload_service.add_workload(
        db, teacher_id=teacher_b, class_id=class_id, subject_by_grade_id=subject_by_grade_id,
        hours_per_week=1, subgroup=Subgroup.SECOND,
    )
    schedule_service.add_lesson(db, workload_id=wl1, classroom_id=classroom_a, day_of_week_id=5, lesson_number_id=8)
    schedule_service.add_lesson(db, workload_id=wl2, classroom_id=classroom_b, day_of_week_id=5, lesson_number_id=8)

    tab = ComposeScheduleTab(db)
    index = next(i for i in range(tab._class_list.count()) if tab._class_list.item(i).data(256) == class_id)
    tab._class_list.setCurrentRow(index)

    entries = _entries(tab, 7, 4)
    assert entries is not None
    assert len(entries) == 2
