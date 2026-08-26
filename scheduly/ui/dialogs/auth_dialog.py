"""Диалог авторизации: перенос AuthForm.cs на PySide6."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from scheduly.auth import AuthenticatedUser, authenticate
from scheduly.db.connection import Database


class AuthDialog(QDialog):
    """Форма входа: логин + пароль, проверка через таблицу users.

    После успешного exec() (Accepted) результат лежит в
    self.authenticated_user — как AuthForm.AuthenticatedUser в оригинале.
    """

    def __init__(self, db: Database, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._db = db
        self.authenticated_user: AuthenticatedUser | None = None

        self.setWindowTitle("Scheduly — вход")

        self._login_edit = QLineEdit()
        self._login_edit.setPlaceholderText("Логин")

        self._password_edit = QLineEdit()
        self._password_edit.setPlaceholderText("Пароль")
        self._password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._password_edit.returnPressed.connect(self._on_login_clicked)

        self._show_password_button = QPushButton("Показать")
        self._show_password_button.setCheckable(True)
        self._show_password_button.toggled.connect(self._toggle_password_visibility)

        self._error_label = QLabel()
        self._error_label.setStyleSheet("color: #C00000;")
        self._error_label.setVisible(False)
        self._error_label.setWordWrap(True)

        password_row = QHBoxLayout()
        password_row.addWidget(self._password_edit)
        password_row.addWidget(self._show_password_button)

        form = QFormLayout()
        form.addRow("Логин:", self._login_edit)
        form.addRow("Пароль:", password_row)

        login_button = QPushButton("Войти")
        login_button.setDefault(True)
        login_button.clicked.connect(self._on_login_clicked)

        cancel_button = QPushButton("Отмена")
        cancel_button.clicked.connect(self.reject)

        buttons_row = QHBoxLayout()
        buttons_row.addStretch()
        buttons_row.addWidget(login_button)
        buttons_row.addWidget(cancel_button)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self._error_label)
        layout.addStretch()
        layout.addLayout(buttons_row)

        # Раньше был жёсткий setFixedSize(320, 190) — при увеличении
        # размера шрифта в Настройках текст обрезался, т.к. диалог не
        # мог вырасти. sizeHint() уже учитывает текущий шрифт, поэтому
        # фиксируем размер только после того, как layout построен —
        # диалог остаётся нерастягиваемым (тот же UX), но подстраивается
        # под шрифт.
        self.setFixedSize(self.sizeHint())

    def _toggle_password_visibility(self, checked: bool) -> None:
        self._password_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        )
        self._show_password_button.setText("Скрыть" if checked else "Показать")

    def _on_login_clicked(self) -> None:
        login = self._login_edit.text().strip()
        password = self._password_edit.text()

        if not login or not password:
            self._show_error("Введите логин и пароль.")
            return

        user = authenticate(self._db, login, password)
        if user is None:
            self._show_error("Неверный логин или пароль.")
            self._password_edit.clear()
            return

        self.authenticated_user = user
        self.accept()

    def _show_error(self, message: str) -> None:
        self._error_label.setText(message)
        self._error_label.setVisible(True)
