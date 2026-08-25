import pytest

from scheduly.db.connection import Database
from scheduly.models import Subgroup
from scheduly.services import workload as svc
from scheduly.services.errors import SchedulyError


def test_add_workload_rejects_duplicate(db: Database) -> None:
    existing = db.query_one("SELECT * FROM workload LIMIT 1")

    with pytest.raises(SchedulyError, match="Такая нагрузка уже существует"):
        svc.add_workload(
            db,
            teacher_id=existing["teacher_id"],
            class_id=existing["class_id"],
            subject_by_grade_id=existing["subject_by_grade_id"],
            hours_per_week=1,
        )


def test_add_workload_with_different_subgroup_is_not_a_duplicate(db: Database) -> None:
    existing = db.query_one("SELECT * FROM workload LIMIT 1")

    new_id = svc.add_workload(
        db,
        teacher_id=existing["teacher_id"],
        class_id=existing["class_id"],
        subject_by_grade_id=existing["subject_by_grade_id"],
        hours_per_week=2,
        subgroup=Subgroup.FIRST,
    )

    row = db.query_one("SELECT * FROM workload WHERE id = ?", (new_id,))
    assert row["subgroup"] == Subgroup.FIRST


def test_add_workload_same_subgroup_is_a_duplicate(db: Database) -> None:
    existing = db.query_one("SELECT * FROM workload LIMIT 1")
    svc.add_workload(
        db,
        teacher_id=existing["teacher_id"],
        class_id=existing["class_id"],
        subject_by_grade_id=existing["subject_by_grade_id"],
        hours_per_week=2,
        subgroup=Subgroup.FIRST,
    )

    with pytest.raises(SchedulyError, match="Такая нагрузка уже существует"):
        svc.add_workload(
            db,
            teacher_id=existing["teacher_id"],
            class_id=existing["class_id"],
            subject_by_grade_id=existing["subject_by_grade_id"],
            hours_per_week=3,
            subgroup=Subgroup.FIRST,
        )


def test_delete_workload_cascades_schedule_rows(db: Database) -> None:
    busiest = db.query_one(
        "SELECT workload_id, COUNT(*) AS c FROM schedule GROUP BY workload_id ORDER BY c DESC LIMIT 1"
    )
    assert busiest["c"] > 0

    assert svc.delete_workload(db, busiest["workload_id"]) is True

    assert db.scalar("SELECT COUNT(*) FROM schedule WHERE workload_id = ?", (busiest["workload_id"],)) == 0
    assert db.query_one("SELECT * FROM workload WHERE id = ?", (busiest["workload_id"],)) is None


def test_delete_workload_unknown_id_returns_false(db: Database) -> None:
    assert svc.delete_workload(db, 999_999) is False


def test_list_subjects_for_class_matches_workload(db: Database) -> None:
    class_id = db.scalar("SELECT class_id FROM workload LIMIT 1")
    expected = db.scalar(
        "SELECT COUNT(DISTINCT subject_by_grade_id) FROM workload WHERE class_id = ?", (class_id,)
    )
    subjects = svc.list_subjects_for_class(db, class_id)
    assert len(subjects) == expected
    assert all("subject_name" in dict(row) for row in subjects)


def test_list_subjects_for_class_empty_for_unused_class(db: Database) -> None:
    unused_class_id = db.scalar(
        "SELECT id FROM classes WHERE id NOT IN (SELECT DISTINCT class_id FROM workload)"
    )
    if unused_class_id is None:
        pytest.skip("в seed-данных нет класса без нагрузки")
    assert svc.list_subjects_for_class(db, unused_class_id) == []


def test_list_teachers_for_class_matches_workload(db: Database) -> None:
    class_id = db.scalar("SELECT class_id FROM workload LIMIT 1")
    expected = db.scalar("SELECT COUNT(DISTINCT teacher_id) FROM workload WHERE class_id = ?", (class_id,))
    teachers = svc.list_teachers_for_class(db, class_id)
    assert len(teachers) == expected


def test_resolve_workload_id_finds_existing(db: Database) -> None:
    existing = db.query_one("SELECT * FROM workload LIMIT 1")
    resolved = svc.resolve_workload_id(
        db,
        class_id=existing["class_id"],
        subject_by_grade_id=existing["subject_by_grade_id"],
        teacher_id=existing["teacher_id"],
        subgroup=Subgroup(existing["subgroup"]) if existing["subgroup"] is not None else None,
    )
    assert resolved == existing["id"]


def test_resolve_workload_id_creates_when_missing(db: Database) -> None:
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

    before = db.scalar("SELECT COUNT(*) FROM workload")
    resolved = svc.resolve_workload_id(
        db, class_id=class_id, subject_by_grade_id=subject_by_grade_id, teacher_id=teacher_id
    )
    after = db.scalar("SELECT COUNT(*) FROM workload")

    assert after == before + 1
    row = db.query_one("SELECT * FROM workload WHERE id = ?", (resolved,))
    assert row["hours_per_week"] == 1
    assert row["subgroup"] is None


def test_list_workload_matches_seed_count_and_ordering(db: Database) -> None:
    rows = svc.list_workload(db)
    assert len(rows) == db.scalar("SELECT COUNT(*) FROM workload")
    grades = [row["grade"] for row in rows]
    assert grades == sorted(grades)


def test_get_workload_details_returns_raw_fields(db: Database) -> None:
    existing = db.query_one("SELECT * FROM workload LIMIT 1")
    details = svc.get_workload_details(db, existing["id"])
    assert details["teacher_id"] == existing["teacher_id"]
    assert details["class_id"] == existing["class_id"]
    assert details["subject_by_grade_id"] == existing["subject_by_grade_id"]
    assert details["hours_per_week"] == existing["hours_per_week"]


def test_get_workload_details_unknown_id_returns_none(db: Database) -> None:
    assert svc.get_workload_details(db, 999_999) is None


def test_suggest_teacher_for_subject_returns_most_frequent(db: Database) -> None:
    subject_by_grade_id = db.scalar(
        """
        SELECT subject_by_grade_id FROM workload
        GROUP BY subject_by_grade_id
        ORDER BY COUNT(*) DESC
        LIMIT 1
        """
    )
    expected_teacher = db.scalar(
        """
        SELECT teacher_id FROM workload
        WHERE subject_by_grade_id = ?
        GROUP BY teacher_id
        ORDER BY COUNT(*) DESC
        LIMIT 1
        """,
        (subject_by_grade_id,),
    )
    assert svc.suggest_teacher_for_subject(db, subject_by_grade_id) == expected_teacher


def test_suggest_teacher_for_subject_none_when_unused(db: Database) -> None:
    unused = db.scalar(
        "SELECT id FROM subjects_by_grade WHERE id NOT IN (SELECT subject_by_grade_id FROM workload)"
    )
    if unused is None:
        pytest.skip("в seed-данных нет предмета-по-параллели без нагрузки")
    assert svc.suggest_teacher_for_subject(db, unused) is None
