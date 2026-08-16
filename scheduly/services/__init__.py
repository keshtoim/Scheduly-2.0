"""Сервисный слой Scheduly — перенос StoredProcedures.cs."""

from scheduly.services.errors import SchedulyError
from scheduly.services.references import add_classroom, add_teacher
from scheduly.services.schedule import (
    add_lesson,
    delete_lesson,
    get_class_conflicts,
    get_class_schedule,
    update_lesson,
)
from scheduly.services.workload import add_workload, delete_workload

__all__ = [
    "SchedulyError",
    "add_classroom",
    "add_lesson",
    "add_teacher",
    "add_workload",
    "delete_lesson",
    "delete_workload",
    "get_class_conflicts",
    "get_class_schedule",
    "update_lesson",
]
