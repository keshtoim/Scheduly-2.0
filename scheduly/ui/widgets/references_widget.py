"""Вкладка «Справочники»: перенос ReferencesControl.cs — под-вкладки для
каждого справочника поверх scheduly.services.references.
"""

from __future__ import annotations

from PySide6.QtWidgets import QTabWidget, QWidget

from scheduly.db.connection import Database
from scheduly.ui.widgets.classes_tab import ClassesTab
from scheduly.ui.widgets.classrooms_tab import ClassroomsTab
from scheduly.ui.widgets.subject_by_grade_tab import SubjectByGradeTab
from scheduly.ui.widgets.subjects_tab import SubjectsTab
from scheduly.ui.widgets.teachers_tab import TeachersTab


class ReferencesWidget(QTabWidget):
    def __init__(self, db: Database, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.addTab(TeachersTab(db), "Учителя")
        self.addTab(SubjectsTab(db), "Предметы")
        self.addTab(SubjectByGradeTab(db), "Предметы / Параллели")
        self.addTab(ClassroomsTab(db), "Кабинеты")
        self.addTab(ClassesTab(db), "Классы")
