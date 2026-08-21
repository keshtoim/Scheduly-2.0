import pytest

from scheduly.db.connection import Database
from scheduly.services import references as svc
from scheduly.services.errors import SchedulyError


# ---------------------------------------------------------------- teachers

def test_list_teachers_matches_seed_count(db: Database) -> None:
    assert len(svc.list_teachers(db)) == db.scalar("SELECT COUNT(*) FROM teachers")


def test_add_teacher_rejects_non_positive_rate(db: Database) -> None:
    with pytest.raises(SchedulyError):
        svc.add_teacher(db, last_name="Х", first_name="Х", patronymic="Х", rate=0)


def test_update_teacher_defaults_invalid_rate_to_one(db: Database) -> None:
    teacher = svc.list_teachers(db)[0]
    svc.update_teacher(
        db, teacher.id, last_name=teacher.last_name, first_name=teacher.first_name,
        patronymic=teacher.patronymic, rate=-5,
    )
    assert db.scalar("SELECT rate FROM teachers WHERE id = ?", (teacher.id,)) == 1.0


def test_delete_teacher_with_workload_is_blocked(db: Database) -> None:
    busy_teacher_id = db.scalar("SELECT teacher_id FROM workload LIMIT 1")
    with pytest.raises(SchedulyError):
        svc.delete_teacher(db, busy_teacher_id)


def test_delete_teacher_without_workload_succeeds(db: Database) -> None:
    new_id = svc.add_teacher(db, last_name="Свободный", first_name="С", patronymic="С", rate=1)
    assert svc.delete_teacher(db, new_id) is True


# ---------------------------------------------------------------- subjects

def test_subject_crud_round_trip(db: Database) -> None:
    subject_id = svc.add_subject(db, "Новый предмет")
    assert svc.update_subject(db, subject_id, "Переименованный предмет") is True
    assert db.scalar("SELECT name FROM subjects WHERE id = ?", (subject_id,)) == "Переименованный предмет"
    assert svc.delete_subject(db, subject_id) is True


def test_delete_subject_used_in_program_is_blocked(db: Database) -> None:
    used_subject_id = db.scalar("SELECT subject_id FROM subjects_by_grade LIMIT 1")
    with pytest.raises(SchedulyError):
        svc.delete_subject(db, used_subject_id)


# ---------------------------------------------------------- subjects_by_grade

def test_list_subjects_by_grade_matches_seed_count(db: Database) -> None:
    rows = svc.list_subjects_by_grade(db)
    assert len(rows) == db.scalar("SELECT COUNT(*) FROM subjects_by_grade")


def _unlinked_subject_for_grade(db: Database, grade_level_id: int) -> int:
    return db.scalar(
        "SELECT id FROM subjects WHERE id NOT IN "
        "(SELECT subject_id FROM subjects_by_grade WHERE grade_level_id = ?)",
        (grade_level_id,),
    )


def test_add_subject_by_grade_reuses_existing_difficulty(db: Database) -> None:
    before = db.scalar("SELECT COUNT(*) FROM difficulty_levels WHERE value = 7")
    assert before > 0  # уже есть в seed-данных
    subject_id = _unlinked_subject_for_grade(db, 1)
    svc.add_subject_by_grade(db, grade_level_id=1, subject_id=subject_id, difficulty_value=7)
    after = db.scalar("SELECT COUNT(*) FROM difficulty_levels WHERE value = 7")
    assert after == before  # новая строка difficulty_levels не создана


def test_add_subject_by_grade_rejects_non_positive_difficulty(db: Database) -> None:
    subject_id = _unlinked_subject_for_grade(db, 1)
    with pytest.raises(SchedulyError):
        svc.add_subject_by_grade(db, grade_level_id=1, subject_id=subject_id, difficulty_value=0)


def test_add_subject_by_grade_rejects_out_of_range_difficulty(db: Database) -> None:
    subject_id = _unlinked_subject_for_grade(db, 1)
    with pytest.raises(SchedulyError):
        svc.add_subject_by_grade(db, grade_level_id=1, subject_id=subject_id, difficulty_value=99)


def test_add_subject_by_grade_rejects_duplicate_link(db: Database) -> None:
    existing = db.query_one("SELECT * FROM subjects_by_grade LIMIT 1")
    with pytest.raises(SchedulyError):
        svc.add_subject_by_grade(
            db,
            grade_level_id=existing["grade_level_id"],
            subject_id=existing["subject_id"],
            difficulty_value=5,
        )


def test_update_subject_by_grade_changes_difficulty(db: Database) -> None:
    link = db.query_one("SELECT * FROM subjects_by_grade LIMIT 1")
    svc.update_subject_by_grade(
        db,
        link["id"],
        grade_level_id=link["grade_level_id"],
        subject_id=link["subject_id"],
        difficulty_value=11,
    )
    difficulty_id = db.scalar("SELECT difficulty_id FROM subjects_by_grade WHERE id = ?", (link["id"],))
    assert db.scalar("SELECT value FROM difficulty_levels WHERE id = ?", (difficulty_id,)) == 11


def test_update_subject_by_grade_rejects_duplicate_with_another_link(db: Database) -> None:
    link_a, link_b = db.query("SELECT * FROM subjects_by_grade LIMIT 2")
    with pytest.raises(SchedulyError):
        svc.update_subject_by_grade(
            db,
            link_a["id"],
            grade_level_id=link_b["grade_level_id"],
            subject_id=link_b["subject_id"],
            difficulty_value=5,
        )


def test_delete_subject_by_grade_used_in_workload_is_blocked(db: Database) -> None:
    used_id = db.scalar("SELECT subject_by_grade_id FROM workload LIMIT 1")
    with pytest.raises(SchedulyError):
        svc.delete_subject_by_grade(db, used_id)


# --------------------------------------------------------------- classrooms

def test_classroom_crud_round_trip(db: Database) -> None:
    type_id = svc.list_classroom_types(db)[0].id
    room_id = svc.add_classroom(db, number=999, capacity=25, classroom_type_id=type_id)
    assert svc.update_classroom(db, room_id, number=999, capacity=0, classroom_type_id=type_id) is True
    assert db.scalar("SELECT capacity FROM classrooms WHERE id = ?", (room_id,)) == 30
    assert svc.delete_classroom(db, room_id) is True


def test_add_classroom_rejects_duplicate_number(db: Database) -> None:
    existing_number = db.scalar("SELECT number FROM classrooms LIMIT 1")
    type_id = svc.list_classroom_types(db)[0].id
    with pytest.raises(SchedulyError):
        svc.add_classroom(db, number=existing_number, capacity=20, classroom_type_id=type_id)


def test_delete_classroom_used_in_schedule_is_blocked(db: Database) -> None:
    busy_room_id = db.scalar("SELECT classroom_id FROM schedule LIMIT 1")
    with pytest.raises(SchedulyError):
        svc.delete_classroom(db, busy_room_id)


# ------------------------------------------------------------------ classes

def test_class_crud_round_trip(db: Database) -> None:
    letter_id = svc.add_class_letter(db, "Ж")
    class_id = svc.add_class(db, grade_level_id=1, letter_id=letter_id)
    assert svc.update_class(db, class_id, grade_level_id=2, letter_id=letter_id) is True
    row = db.query_one("SELECT * FROM classes WHERE id = ?", (class_id,))
    assert row["grade_level_id"] == 2
    assert svc.delete_class(db, class_id) is True


def test_delete_class_with_workload_is_blocked(db: Database) -> None:
    busy_class_id = db.scalar("SELECT class_id FROM workload LIMIT 1")
    with pytest.raises(SchedulyError):
        svc.delete_class(db, busy_class_id)


@pytest.mark.parametrize(
    ("letter", "expected_message_part"),
    [
        ("", "одну заглавную букву"),
        ("АБ", "одну заглавную букву"),
        ("Z", "кириллицы"),
        ("1", "кириллицы"),
    ],
)
def test_add_class_letter_validation(db: Database, letter: str, expected_message_part: str) -> None:
    with pytest.raises(SchedulyError, match=expected_message_part):
        svc.add_class_letter(db, letter)


def test_add_class_letter_rejects_duplicate(db: Database) -> None:
    with pytest.raises(SchedulyError, match="уже есть в справочнике"):
        svc.add_class_letter(db, "А")


def test_add_class_letter_normalizes_case_and_whitespace(db: Database) -> None:
    letter_id = svc.add_class_letter(db, "  ж ")
    assert db.scalar("SELECT letter FROM class_letters WHERE id = ?", (letter_id,)) == "Ж"
