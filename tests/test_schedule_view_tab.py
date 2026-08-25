from scheduly.db.connection import Database
from scheduly.services import references, workload as workload_service
from scheduly.ui.widgets.schedule_cell_delegate import ENTRIES_ROLE
from scheduly.ui.widgets.schedule_view_tab import ScheduleViewTab


def test_loads_all_classes_from_seed_plus_all_classes_option(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    assert tab._class_combo.count() == db.scalar("SELECT COUNT(*) FROM classes") + 1


def test_defaults_to_all_classes_mode(qapp, db: Database) -> None:
    """Как и в оригинале (InsertAt(allC, 0) + DataSource делает первым
    выбранным элементом «Все классы»), вкладка при открытии показывает
    сразу все классы, а не первый по алфавиту."""
    tab = ScheduleViewTab(db)
    assert tab._class_combo.currentIndex() == 0
    assert tab._class_combo.currentData() is None


def test_grid_shows_real_lesson_in_correct_slot(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    tab._class_combo.setCurrentIndex(1)
    class_id = tab._class_combo.currentData()

    lesson = db.query_one(
        """
        SELECT * FROM schedule_view WHERE class_id = ?
        ORDER BY day_of_week_id, lesson_number LIMIT 1
        """,
        (class_id,),
    )
    item = tab._table.item(lesson["lesson_number"] - 1, lesson["day_of_week_id"] - 1)
    assert item is not None
    entries = item.data(ENTRIES_ROLE)
    assert len(entries) == 1
    assert lesson["subject_name"] in entries[0].text
    assert lesson["teacher_full_name"] in entries[0].text
    assert not entries[0].is_conflict


def test_switching_class_rebuilds_grid(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    tab._class_combo.setCurrentIndex(1)
    first_class_id = tab._class_combo.currentData()
    tab._class_combo.setCurrentIndex(2)
    second_class_id = tab._class_combo.currentData()
    assert second_class_id != first_class_id
    assert first_class_id is not None
    assert second_class_id is not None

    for row in range(8):
        for col in range(5):
            item = tab._table.item(row, col)
            if item is None:
                continue
            for entry in item.data(ENTRIES_ROLE):
                assert "Каб." in entry.text


def test_two_lessons_in_same_slot_stack_in_one_cell(qapp, db: Database) -> None:
    # У seed-данных школы нет слотов с несколькими уроками (реальное
    # расписание без наложений) — заводим синтетический случай: тот же
    # класс и слот, но разные подгруппы, учителя и кабинеты (иначе
    # сработают проверка занятости учителя и триггер кабинета).
    from scheduly.models import Subgroup
    from scheduly.services import schedule as schedule_service

    class_id = db.scalar("SELECT class_id FROM workload LIMIT 1")
    subject_by_grade_id = db.scalar(
        "SELECT subject_by_grade_id FROM workload WHERE class_id = ? LIMIT 1", (class_id,)
    )
    teacher_a, teacher_b = (
        r["id"] for r in db.query("SELECT id FROM teachers LIMIT 2")
    )
    classroom_a, classroom_b = (
        r["id"] for r in db.query("SELECT id FROM classrooms LIMIT 2")
    )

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

    tab = ScheduleViewTab(db)
    index = tab._class_combo.findData(class_id)
    tab._class_combo.setCurrentIndex(index)

    item = tab._table.item(7, 4)  # день 5 (Пятница), урок 8
    assert item is not None
    entries = item.data(ENTRIES_ROLE)
    assert len(entries) == 2
    assert not any(e.is_conflict for e in entries)


def test_conflict_marks_matching_entries(qapp, db: Database) -> None:
    # Прямая вставка в schedule в обход сервисного слоя (там конфликт
    # учителя отклоняется явной проверкой до INSERT) — так же, как
    # реальный конфликт мог попасть в БД в оригинале до появления
    # проверок, и conflicts_view обязан его находить и подсвечивать.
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
    index = tab._class_combo.findData(other_class_id)
    tab._class_combo.setCurrentIndex(index)

    item = tab._table.item(7, 4)
    assert item is not None
    entries = item.data(ENTRIES_ROLE)
    assert entries[0].is_conflict
