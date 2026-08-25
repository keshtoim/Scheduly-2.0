"""Главное окно: перенос MainForm.cs — TabWidget с ролевыми ограничениями.

Вкладка «Пользователи» видна только пользователям с can_manage_users
(«Заместитель директора»), как и в оригинале (MainForm скрывает её же
для остальных ролей). Составление и Нагрузка — заглушки на время
переноса; Расписание и Справочники уже рабочие.
"""

from __future__ import annotations

from PySide6.QtWidgets import QLabel, QMainWindow, QTabWidget, QWidget

from scheduly.auth import AuthenticatedUser
from scheduly.db.connection import Database
from scheduly.ui.widgets.compose_schedule_tab import ComposeScheduleTab
from scheduly.ui.widgets.references_widget import ReferencesWidget
from scheduly.ui.widgets.schedule_view_tab import ScheduleViewTab


def _placeholder(text: str) -> QWidget:
    label = QLabel(text)
    label.setStyleSheet("color: #6e6e6e;")
    label.setContentsMargins(16, 16, 16, 16)
    return label


class MainWindow(QMainWindow):
    def __init__(self, user: AuthenticatedUser, db: Database) -> None:
        super().__init__()
        self._user = user
        self._db = db

        self.setWindowTitle("Scheduly 2.0")
        self.resize(1280, 800)

        tabs = QTabWidget()
        tabs.addTab(ScheduleViewTab(db), "Расписание")
        tabs.addTab(ComposeScheduleTab(db), "Составление")
        tabs.addTab(_placeholder("Вкладка «Нагрузка» в разработке."), "Нагрузка")
        tabs.addTab(ReferencesWidget(db), "Справочники")
        if user.can_manage_users:
            tabs.addTab(_placeholder("Вкладка «Пользователи» в разработке."), "Пользователи")
        self.setCentralWidget(tabs)

        access = "просмотр и составление" if user.can_edit else "только просмотр"
        self.statusBar().showMessage(f"{user.display_name} — {user.role_name} | Расписание: {access}")
