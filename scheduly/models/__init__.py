"""Доменные модели Scheduly — типизированные представления строк БД."""

from scheduly.models.academics import Subgroup, Subject, SubjectByGrade, Workload
from scheduly.models.people import Role, RoleId, Teacher, User
from scheduly.models.reference import (
    ClassLetter,
    ClassroomType,
    DayOfWeek,
    Difficulty,
    GradeLevel,
    LessonNumber,
    SchoolClass,
)
from scheduly.models.scheduling import Classroom, ScheduleEntry, WeekParity

__all__ = [
    "ClassLetter",
    "Classroom",
    "ClassroomType",
    "DayOfWeek",
    "Difficulty",
    "GradeLevel",
    "LessonNumber",
    "Role",
    "RoleId",
    "ScheduleEntry",
    "SchoolClass",
    "Subgroup",
    "Subject",
    "SubjectByGrade",
    "Teacher",
    "User",
    "WeekParity",
    "Workload",
]
