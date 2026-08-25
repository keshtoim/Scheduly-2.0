from scheduly.db.connection import Database
from scheduly.ui.widgets.schedule_cell_delegate import ENTRIES_ROLE
from scheduly.ui.widgets.schedule_view_tab import ScheduleViewTab


def test_all_classes_grid_has_one_block_of_eight_rows_per_class(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    class_count = db.scalar("SELECT COUNT(*) FROM classes")
    assert tab._table.rowCount() == class_count * 8
    assert tab._table.columnCount() == 2 + 5  # Класс + Ур. + 5 дней


def test_all_classes_grid_shows_class_name_only_on_first_row_of_block(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    first_class_name = tab._table.item(0, 0).text()
    assert first_class_name != ""
    for row in range(1, 8):
        assert tab._table.item(row, 0).text() == ""
    second_class_name = tab._table.item(8, 0).text()
    assert second_class_name != ""
    assert second_class_name != first_class_name


def test_all_classes_grid_lesson_column_numbers_one_to_eight(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    numbers = [tab._table.item(row, 1).text() for row in range(8)]
    assert numbers == [str(n) for n in range(1, 9)]


def test_all_classes_grid_entry_count_matches_seed(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    total = 0
    for row in range(tab._table.rowCount()):
        for col in range(2, tab._table.columnCount()):
            item = tab._table.item(row, col)
            entries = item.data(ENTRIES_ROLE) if item is not None else None
            if entries:
                total += len(entries)
    assert total == db.scalar("SELECT COUNT(*) FROM schedule")


def test_level_filter_narrows_classes_shown(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    tab._level_combo.setCurrentIndex(1)  # Начальная школа (1-4)
    expected_classes = db.scalar(
        "SELECT COUNT(*) FROM classes c JOIN grade_levels gl ON c.grade_level_id = gl.id "
        "WHERE gl.grade BETWEEN 1 AND 4"
    )
    assert tab._table.rowCount() == expected_classes * 8


def test_level_filter_all_levels_shows_every_class(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    tab._level_combo.setCurrentIndex(1)
    tab._level_combo.setCurrentIndex(0)
    assert tab._table.rowCount() == db.scalar("SELECT COUNT(*) FROM classes") * 8


def test_day_filter_removes_columns_in_all_classes_mode(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    wednesday_index = tab._day_combo.findText("Среда")
    tab._day_combo.setCurrentIndex(wednesday_index)
    assert tab._table.columnCount() == 3  # Класс + Ур. + Среда
    assert tab._table.horizontalHeaderItem(2).text() == "Среда"


def test_day_filter_removes_columns_in_single_class_mode(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    tab._class_combo.setCurrentIndex(1)
    wednesday_index = tab._day_combo.findText("Среда")
    tab._day_combo.setCurrentIndex(wednesday_index)
    assert tab._table.columnCount() == 1
    assert tab._table.horizontalHeaderItem(0).text() == "Среда"
    assert tab._table.rowCount() == 8


def test_teacher_filter_in_all_classes_mode_matches_seed(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    teacher_id = db.scalar("SELECT teacher_id FROM workload LIMIT 1")
    index = tab._teacher_combo.findData(teacher_id)
    tab._teacher_combo.setCurrentIndex(index)

    total = 0
    for row in range(tab._table.rowCount()):
        for col in range(2, tab._table.columnCount()):
            item = tab._table.item(row, col)
            entries = item.data(ENTRIES_ROLE) if item is not None else None
            if entries:
                total += len(entries)

    expected = db.scalar("SELECT COUNT(*) FROM schedule_view WHERE teacher_id = ?", (teacher_id,))
    assert total == expected


def test_conflict_in_all_classes_mode_is_flagged(qapp, db: Database) -> None:
    from scheduly.services import workload as workload_service

    teacher_id = db.scalar("SELECT teacher_id FROM workload LIMIT 1")
    wl_a = db.query_one("SELECT * FROM workload WHERE teacher_id = ? LIMIT 1", (teacher_id,))
    other_class_id = db.scalar("SELECT id FROM classes WHERE id != ?", (wl_a["class_id"],))
    subject_by_grade_id = db.scalar(
        """
        SELECT sbg.id FROM subjects_by_grade sbg
        JOIN classes c ON c.grade_level_id = sbg.grade_level_id
        WHERE c.id = ? AND sbg.id NOT IN (
            SELECT subject_by_grade_id FROM workload WHERE class_id = ?
        )
        LIMIT 1
        """,
        (other_class_id, other_class_id),
    )
    wl_b = workload_service.add_workload(
        db, teacher_id=teacher_id, class_id=other_class_id,
        subject_by_grade_id=subject_by_grade_id, hours_per_week=1,
    )
    classroom_a, classroom_b = (r["id"] for r in db.query("SELECT id FROM classrooms LIMIT 2"))
    db.execute(
        "INSERT INTO schedule (workload_id, classroom_id, day_of_week_id, lesson_number_id, week_parity) "
        "VALUES (?, ?, 5, 8, 0)",
        (wl_b, classroom_a),
    )
    db.execute(
        "INSERT INTO schedule (workload_id, classroom_id, day_of_week_id, lesson_number_id, week_parity) "
        "VALUES (?, ?, 5, 8, 0)",
        (wl_a["id"], classroom_b),
    )

    tab = ScheduleViewTab(db)
    found_conflict = False
    for row in range(tab._table.rowCount()):
        for col in range(2, tab._table.columnCount()):
            item = tab._table.item(row, col)
            entries = item.data(ENTRIES_ROLE) if item is not None else None
            if entries and any(e.is_conflict for e in entries):
                found_conflict = True
    assert found_conflict
