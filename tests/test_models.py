from scheduly.db.connection import Database
from scheduly.models import (
    Classroom,
    DayOfWeek,
    GradeLevel,
    Role,
    RoleId,
    ScheduleEntry,
    Subgroup,
    Subject,
    SubjectByGrade,
    Teacher,
    User,
    WeekParity,
    Workload,
)


def test_grade_level_from_row(db: Database) -> None:
    row = db.query_one("SELECT * FROM grade_levels WHERE grade = 5")
    assert GradeLevel.from_row(row) == GradeLevel(id=row["id"], grade=5)


def test_day_of_week_from_row(db: Database) -> None:
    row = db.query_one("SELECT * FROM days_of_week WHERE id = 1")
    assert DayOfWeek.from_row(row).name == "Понедельник"


def test_classroom_from_row(db: Database) -> None:
    row = db.query_one("SELECT * FROM classrooms WHERE id = 1")
    classroom = Classroom.from_row(row)
    assert classroom.number == 1
    assert classroom.capacity == 30


def test_schedule_entry_week_parity_defaults_to_every(db: Database) -> None:
    row = db.query_one("SELECT * FROM schedule WHERE id = 1")
    entry = ScheduleEntry.from_row(row)
    assert entry.week_parity is WeekParity.EVERY


def test_teacher_full_and_short_name(db: Database) -> None:
    row = db.query_one("SELECT * FROM teachers WHERE id = 1")
    teacher = Teacher.from_row(row)
    assert teacher.full_name == "Бобкова Мария Георгиевна"
    assert teacher.short_name == "Бобкова М.Г."


def test_user_role_and_active_flag(db: Database) -> None:
    row = db.query_one("SELECT * FROM users WHERE username = ?", ("kovaleva",))
    user = User.from_row(row)
    assert user.is_active is True
    assert RoleId(user.role_id) is RoleId.ADMIN


def test_role_from_row(db: Database) -> None:
    row = db.query_one("SELECT * FROM roles WHERE id = ?", (RoleId.DEPUTY_DIRECTOR,))
    role = Role.from_row(row)
    assert role.name == "Заместитель директора"


def test_subject_and_subject_by_grade(db: Database) -> None:
    subject = Subject.from_row(db.query_one("SELECT * FROM subjects WHERE id = 15"))
    assert subject.name == "Математика"

    link = SubjectByGrade.from_row(db.query_one("SELECT * FROM subjects_by_grade WHERE id = 1"))
    assert link.subject_id == 15


def test_workload_subgroup_is_none_when_null(db: Database) -> None:
    row = db.query_one("SELECT * FROM workload WHERE id = 1")
    workload = Workload.from_row(row)
    assert workload.subgroup is None


def test_workload_subgroup_parsed_as_enum(db: Database) -> None:
    db.execute(
        "UPDATE workload SET subgroup = ? WHERE id = 1",
        (Subgroup.SECOND,),
    )
    row = db.query_one("SELECT * FROM workload WHERE id = 1")
    workload = Workload.from_row(row)
    assert workload.subgroup is Subgroup.SECOND
