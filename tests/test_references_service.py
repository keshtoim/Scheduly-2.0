import pytest

from scheduly.db.connection import Database
from scheduly.services import references as svc
from scheduly.services.errors import SchedulyError


def test_add_teacher_persists(db: Database) -> None:
    teacher_id = svc.add_teacher(db, last_name="Тестов", first_name="Тест", patronymic="Тестович", rate=1.0)

    row = db.query_one("SELECT * FROM teachers WHERE id = ?", (teacher_id,))
    assert row["last_name"] == "Тестов"
    assert row["rate"] == 1.0


@pytest.mark.parametrize("rate", [0, -5])
def test_add_teacher_rejects_non_positive_rate(db: Database, rate: float) -> None:
    with pytest.raises(SchedulyError, match="Ставка должна быть положительным числом"):
        svc.add_teacher(db, last_name="X", first_name="Y", patronymic="Z", rate=rate)


def test_add_classroom_persists(db: Database) -> None:
    classroom_id = svc.add_classroom(db, number=9999, capacity=25, classroom_type_id=1)

    row = db.query_one("SELECT * FROM classrooms WHERE id = ?", (classroom_id,))
    assert row["number"] == 9999
    assert row["capacity"] == 25


def test_add_classroom_rejects_duplicate_number(db: Database) -> None:
    existing_number = db.scalar("SELECT number FROM classrooms LIMIT 1")

    with pytest.raises(SchedulyError, match="Кабинет с таким номером уже существует"):
        svc.add_classroom(db, number=existing_number, capacity=20, classroom_type_id=1)
