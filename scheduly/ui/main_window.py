"""Главное окно — временный каркас на время переноса MainForm.cs.

Полноценные вкладки (Расписание, Составление, Нагрузка, Справочники,
управление пользователями) переносятся отдельными ветками поверх
готового сервисного слоя (scheduly.services); здесь только окно,
подтверждающее, что путь «вход -> приложение» работает целиком.
"""

from __future__ import annotations

from PySide6.QtWidgets import QLabel, QMainWindow

from scheduly.auth import AuthenticatedUser


class MainWindow(QMainWindow):
    def __init__(self, user: AuthenticatedUser) -> None:
        super().__init__()
        self._user = user

        self.setWindowTitle("Scheduly 2.0")
        self.resize(900, 600)

        greeting = QLabel(f"Добро пожаловать, {user.display_name}!\nРоль: {user.role_name}.")
        greeting.setContentsMargins(16, 16, 16, 16)
        self.setCentralWidget(greeting)

        access = "просмотр и составление" if user.can_edit else "только просмотр"
        self.statusBar().showMessage(f"Расписание: {access}")
