"""Вкладка «Справочники»: перенос ReferencesControl.cs — под-вкладки для
каждого справочника поверх scheduly.services.references.

Пока реализована только «Учителя» (см. TeachersTab); Предметы, Предметы/
Параллели, Кабинеты, Классы добавляются сюда следующими ветками по тому
же паттерну (таблица + строка быстрого добавления снизу).
"""

from __future__ import annotations

from PySide6.QtWidgets import QTabWidget, QWidget

from scheduly.db.connection import Database
from scheduly.ui.widgets.teachers_tab import TeachersTab


class ReferencesWidget(QTabWidget):
    def __init__(self, db: Database, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.addTab(TeachersTab(db), "Учителя")
