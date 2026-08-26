import pytest

from scheduly.db.connection import Database
from scheduly.services import schedule as svc
from scheduly.services.errors import SchedulyError


def test_add_lesson_rejects_teacher_double_booking(db: Database) -> None:
    existing = db.query_one("SELECT * FROM schedule LIMIT 1")

    with pytest.raises(SchedulyError, match="Учитель уже ведёт другой урок"):
        svc.add_lesson(
            db,
            workload_id=existing["workload_id"],
            classroom_id=1,
            day_of_week_id=existing["day_of_week_id"],
            lesson_number_id=existing["lesson_number_id"],
        )


def test_add_lesson_rejects_classroom_double_booking(db: Database) -> None:
    wl1, wl2 = db.query("SELECT id FROM workload LIMIT 2")

    svc.add_lesson(db, workload_id=wl1["id"], classroom_id=1, day_of_week_id=5, lesson_number_id=8)

    with pytest.raises(SchedulyError, match="Кабинет уже занят"):
        svc.add_lesson(db, workload_id=wl2["id"], classroom_id=1, day_of_week_id=5, lesson_number_id=8)


def test_add_lesson_returns_new_id_and_persists(db: Database) -> None:
    wl = db.query_one("SELECT id FROM workload LIMIT 1")
    new_id = svc.add_lesson(db, workload_id=wl["id"], classroom_id=1, day_of_week_id=5, lesson_number_id=8)

    row = db.query_one("SELECT * FROM schedule WHERE id = ?", (new_id,))
    assert row["workload_id"] == wl["id"]
    assert row["classroom_id"] == 1


def test_update_lesson_moves_classroom(db: Database) -> None:
    wl = db.query_one("SELECT id FROM workload LIMIT 1")
    lesson_id = svc.add_lesson(db, workload_id=wl["id"], classroom_id=1, day_of_week_id=5, lesson_number_id=8)

    assert svc.update_lesson(db, schedule_id=lesson_id, workload_id=wl["id"], classroom_id=2) is True

    row = db.query_one("SELECT * FROM schedule WHERE id = ?", (lesson_id,))
    assert row["classroom_id"] == 2


def test_update_lesson_unknown_id_returns_false(db: Database) -> None:
    wl = db.query_one("SELECT id FROM workload LIMIT 1")
    assert svc.update_lesson(db, schedule_id=999_999, workload_id=wl["id"], classroom_id=1) is False


def test_update_lesson_does_not_conflict_with_itself(db: Database) -> None:
    wl = db.query_one("SELECT id FROM workload LIMIT 1")
    lesson_id = svc.add_lesson(db, workload_id=wl["id"], classroom_id=1, day_of_week_id=5, lesson_number_id=8)

    assert svc.update_lesson(db, schedule_id=lesson_id, workload_id=wl["id"], classroom_id=3) is True


def test_move_lesson_updates_day_and_lesson_number(db: Database) -> None:
    wl = db.query_one("SELECT id FROM workload LIMIT 1")
    lesson_id = svc.add_lesson(db, workload_id=wl["id"], classroom_id=1, day_of_week_id=5, lesson_number_id=8)

    assert svc.move_lesson(db, schedule_id=lesson_id, day_of_week_id=3, lesson_number_id=6) is True

    row = db.query_one("SELECT * FROM schedule WHERE id = ?", (lesson_id,))
    assert (row["day_of_week_id"], row["lesson_number_id"]) == (3, 6)
    # Предмет/учитель/кабинет/чётность не меняются переносом.
    assert row["workload_id"] == wl["id"]
    assert row["classroom_id"] == 1


def test_move_lesson_unknown_id_returns_false(db: Database) -> None:
    assert svc.move_lesson(db, schedule_id=999_999, day_of_week_id=3, lesson_number_id=6) is False


def test_move_lesson_rejects_teacher_double_booking_at_destination(db: Database) -> None:
    wl = db.query_one("SELECT id FROM workload LIMIT 1")
    teacher_id = db.scalar("SELECT teacher_id FROM workload WHERE id = ?", (wl["id"],))
    other_wl = db.query_one(
        "SELECT id FROM workload WHERE teacher_id = ? AND id != ?", (teacher_id, wl["id"])
    )
    if other_wl is None:
        pytest.skip("нет второй нагрузки того же учителя в seed-данных")
    free_classrooms = [
        row["id"] for row in db.query(
            "SELECT id FROM classrooms WHERE id NOT IN (SELECT DISTINCT classroom_id FROM schedule)"
        )
    ]
    if len(free_classrooms) < 2:
        pytest.skip("недостаточно свободных кабинетов в seed-данных для теста")

    moving = svc.add_lesson(
        db, workload_id=wl["id"], classroom_id=free_classrooms[0], day_of_week_id=5, lesson_number_id=8
    )
    occupied = svc.add_lesson(
        db, workload_id=other_wl["id"], classroom_id=free_classrooms[1], day_of_week_id=3, lesson_number_id=6
    )

    with pytest.raises(SchedulyError, match="Учитель уже ведёт другой урок"):
        svc.move_lesson(db, schedule_id=moving, day_of_week_id=3, lesson_number_id=6)

    row = db.query_one("SELECT * FROM schedule WHERE id = ?", (moving,))
    assert (row["day_of_week_id"], row["lesson_number_id"]) == (5, 8)  # не сдвинулся


def test_move_lesson_does_not_conflict_with_itself(db: Database) -> None:
    wl = db.query_one("SELECT id FROM workload LIMIT 1")
    lesson_id = svc.add_lesson(db, workload_id=wl["id"], classroom_id=1, day_of_week_id=5, lesson_number_id=8)

    # Тот же слот, что и сейчас — учитель "занят" только этим же уроком,
    # exclude_schedule_id должен исключить его из проверки.
    assert svc.move_lesson(db, schedule_id=lesson_id, day_of_week_id=5, lesson_number_id=8) is True


def test_delete_lesson(db: Database) -> None:
    wl = db.query_one("SELECT id FROM workload LIMIT 1")
    lesson_id = svc.add_lesson(db, workload_id=wl["id"], classroom_id=1, day_of_week_id=5, lesson_number_id=8)

    assert svc.delete_lesson(db, lesson_id) is True
    assert db.query_one("SELECT * FROM schedule WHERE id = ?", (lesson_id,)) is None
    assert svc.delete_lesson(db, lesson_id) is False


def test_get_class_schedule_matches_seed_count(db: Database) -> None:
    class_id = db.scalar("SELECT class_id FROM workload LIMIT 1")
    expected = db.scalar(
        "SELECT COUNT(*) FROM schedule s JOIN workload w ON s.workload_id = w.id WHERE w.class_id = ?",
        (class_id,),
    )
    assert len(svc.get_class_schedule(db, class_id)) == expected


def test_get_class_conflicts_empty_for_clean_seed(db: Database) -> None:
    class_id = db.scalar("SELECT class_id FROM workload WHERE id = 1")
    assert svc.get_class_conflicts(db, class_id) == []


def test_busy_teacher_ids_finds_occupied_slot(db: Database) -> None:
    lesson = db.query_one("SELECT * FROM schedule_view LIMIT 1")
    busy = svc.busy_teacher_ids(db, lesson["day_of_week_id"], lesson["lesson_number"])
    assert lesson["teacher_id"] in busy


def test_busy_teacher_ids_excludes_given_schedule_id(db: Database) -> None:
    lesson = db.query_one("SELECT * FROM schedule_view LIMIT 1")
    busy = svc.busy_teacher_ids(
        db, lesson["day_of_week_id"], lesson["lesson_number"], exclude_schedule_id=lesson["schedule_id"]
    )
    # Учитель мог быть занят в этот слот и другой (не исключённой) записью
    # расписания — сверяем именно с этим, а не жёстко ждём пустое множество.
    remaining = db.scalar(
        "SELECT COUNT(*) FROM schedule_view WHERE day_of_week_id = ? AND lesson_number = ? "
        "AND teacher_id = ? AND schedule_id <> ?",
        (lesson["day_of_week_id"], lesson["lesson_number"], lesson["teacher_id"], lesson["schedule_id"]),
    )
    assert (lesson["teacher_id"] in busy) == (remaining > 0)


def test_busy_classroom_ids_finds_occupied_slot(db: Database) -> None:
    lesson = db.query_one("SELECT * FROM schedule_view LIMIT 1")
    busy = svc.busy_classroom_ids(db, lesson["day_of_week_id"], lesson["lesson_number_id"])
    assert lesson["classroom_id"] in busy


def test_teacher_conflict_description_none_when_excluding_self(db: Database) -> None:
    from scheduly.models import WeekParity

    lesson = db.query_one("SELECT * FROM schedule_view LIMIT 1")
    message = svc.teacher_conflict_description(
        db,
        teacher_id=lesson["teacher_id"],
        day_of_week_id=lesson["day_of_week_id"],
        lesson_number=lesson["lesson_number"],
        week_parity=WeekParity.EVERY,
        exclude_schedule_id=lesson["schedule_id"],
    )
    assert message is None


def test_teacher_conflict_description_reports_busy_teacher(db: Database) -> None:
    from scheduly.models import WeekParity

    lesson = db.query_one("SELECT * FROM schedule_view LIMIT 1")
    message = svc.teacher_conflict_description(
        db,
        teacher_id=lesson["teacher_id"],
        day_of_week_id=lesson["day_of_week_id"],
        lesson_number=lesson["lesson_number"],
        week_parity=WeekParity.EVERY,
    )
    assert message == "Учитель уже ведёт другой урок в это время."


def test_count_lessons_on_day_matches_manual_count(db: Database) -> None:
    class_id = db.scalar("SELECT class_id FROM workload LIMIT 1")
    day_id = db.scalar(
        "SELECT day_of_week_id FROM schedule_view WHERE class_id = ? LIMIT 1", (class_id,)
    )
    expected = db.scalar(
        "SELECT COUNT(*) FROM schedule s JOIN workload w ON s.workload_id = w.id "
        "WHERE w.class_id = ? AND s.day_of_week_id = ?",
        (class_id, day_id),
    )
    assert svc.count_lessons_on_day(db, class_id, day_id) == expected


def test_count_lessons_on_day_excludes_given_schedule_id(db: Database) -> None:
    lesson = db.query_one("SELECT * FROM schedule_view LIMIT 1")
    without_self = svc.count_lessons_on_day(
        db, lesson["class_id"], lesson["day_of_week_id"], exclude_schedule_id=lesson["schedule_id"]
    )
    with_self = svc.count_lessons_on_day(db, lesson["class_id"], lesson["day_of_week_id"])
    assert without_self == with_self - 1


def _make_teacher_conflict(db: Database):
    """Заводит настоящий конфликт учителя в обход сервисного слоя (тем
    же способом, что и test_schedule_view_tab.py) — сервисы намеренно
    не дают создать конфликт напрямую, а conflicts_view должен его
    находить, если он всё же попал в БД (например, исторические данные)."""
    from scheduly.services import workload as workload_svc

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
    wl_b = workload_svc.add_workload(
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
    schedule_id_a = db.scalar(
        "SELECT id FROM schedule WHERE workload_id = ? AND day_of_week_id = 5 AND lesson_number_id = 8",
        (wl_a["id"],),
    )
    schedule_id_b = db.scalar("SELECT id FROM schedule WHERE workload_id = ?", (wl_b,))
    return schedule_id_a, schedule_id_b


def test_conflict_description_reports_teacher_conflict(db: Database) -> None:
    schedule_id_a, _ = _make_teacher_conflict(db)
    description = svc.conflict_description(db, schedule_id_a)
    assert "Учитель" in description
    assert "ведёт" in description


def test_conflict_description_none_when_no_conflict(db: Database) -> None:
    lesson = db.query_one("SELECT id FROM schedule LIMIT 1")
    assert svc.conflict_description(db, lesson["id"]) == "Конфликт расписания."


def test_find_conflicting_lesson_returns_the_other_side(db: Database) -> None:
    schedule_id_a, schedule_id_b = _make_teacher_conflict(db)
    other = svc.find_conflicting_lesson(db, schedule_id_a)
    assert other is not None
    assert other["schedule_id"] == schedule_id_b


def test_find_conflicting_lesson_none_when_no_conflict(db: Database) -> None:
    lesson = db.query_one("SELECT id FROM schedule LIMIT 1")
    assert svc.find_conflicting_lesson(db, lesson["id"]) is None


def test_get_all_conflict_slots_empty_for_clean_seed(db: Database) -> None:
    assert svc.get_all_conflict_slots(db) == set()


def test_get_all_conflict_slots_finds_synthetic_conflict(db: Database) -> None:
    schedule_id_a, _ = _make_teacher_conflict(db)
    lesson = db.query_one(
        "SELECT day_of_week_id, lesson_number_id FROM schedule WHERE id = ?", (schedule_id_a,)
    )
    assert (lesson["day_of_week_id"], lesson["lesson_number_id"]) in svc.get_all_conflict_slots(db)
