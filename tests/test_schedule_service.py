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
