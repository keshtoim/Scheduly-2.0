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
