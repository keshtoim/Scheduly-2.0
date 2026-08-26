"""Вкладка «Пользователи»: перенос UserManagementForm.cs.

В оригинале это отдельная форма, открываемая кнопкой (только роль
«Заместитель директора»); здесь — вкладка (см. main_window.py, где это
уже задокументированное отступление от буквального переноса), видимая
только при user.can_manage_users.

Пароль выбранного пользователя показывается скрытым текстовым полем с
кнопкой «Показать»/«Скрыть» — так же, как и в оригинале (пароли и там,
и здесь хранятся в открытом виде, см. README «Известные ограничения»).
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from scheduly.auth import service as auth_service
from scheduly.db.connection import Database
from scheduly.models import RoleId

_COLUMNS = ["Логин", "Отображаемое имя", "Роль"]
_ID_ROLE = Qt.ItemDataRole.UserRole
_MIN_PASSWORD_LENGTH = 4


class UsersTab(QWidget):
    def __init__(self, db: Database, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._db = db
        self._rows: list = []

        self._table = QTableWidget(0, len(_COLUMNS))
        self._table.setHorizontalHeaderLabels(_COLUMNS)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.itemSelectionChanged.connect(self._on_selection_changed)

        self._password_group = QGroupBox("Выберите пользователя")
        self._current_password_edit = QLineEdit()
        self._current_password_edit.setReadOnly(True)
        self._current_password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._show_current_button = QPushButton("Показать")
        self._show_current_button.setCheckable(True)
        self._show_current_button.toggled.connect(self._toggle_current_password_visibility)

        self._new_password_edit = QLineEdit()
        self._new_password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._show_new_button = QPushButton("Показать")
        self._show_new_button.setCheckable(True)
        self._show_new_button.toggled.connect(self._toggle_new_password_visibility)
        change_password_button = QPushButton("Сменить пароль")
        change_password_button.clicked.connect(self._on_change_password_clicked)

        current_row = QHBoxLayout()
        current_row.addWidget(QLabel("Текущий пароль:"))
        current_row.addWidget(self._current_password_edit)
        current_row.addWidget(self._show_current_button)

        new_row = QHBoxLayout()
        new_row.addWidget(QLabel("Новый пароль:"))
        new_row.addWidget(self._new_password_edit)
        new_row.addWidget(self._show_new_button)
        new_row.addWidget(change_password_button)

        password_layout = QVBoxLayout()
        password_layout.addLayout(current_row)
        password_layout.addLayout(new_row)
        self._password_group.setLayout(password_layout)

        self._role_combo = QComboBox()
        change_role_button = QPushButton("Назначить роль")
        change_role_button.clicked.connect(self._on_change_role_clicked)

        role_group = QGroupBox("Роль")
        role_row = QHBoxLayout()
        role_row.addWidget(self._role_combo)
        role_row.addWidget(change_role_button)
        role_group.setLayout(role_row)

        bottom_row = QHBoxLayout()
        bottom_row.addWidget(self._password_group, stretch=2)
        bottom_row.addWidget(role_group, stretch=1)

        layout = QVBoxLayout(self)
        layout.addWidget(self._table)
        layout.addLayout(bottom_row)

        self._load_roles()
        self.reload()

    def reload(self) -> None:
        self._rows = auth_service.list_users_with_password(self._db)
        self._table.setRowCount(len(self._rows))
        for row_index, row in enumerate(self._rows):
            self._set_row(row_index, row)
        self._clear_password_panel()

    def _set_row(self, row_index: int, row) -> None:
        values = [row["username"], row["display_name"], row["role_name"]]
        for col, value in enumerate(values):
            item = QTableWidgetItem(value)
            if col == 0:
                item.setData(_ID_ROLE, row["id"])
            self._table.setItem(row_index, col, item)

    def _load_roles(self) -> None:
        self._role_combo.clear()
        for role in auth_service.list_roles(self._db):
            self._role_combo.addItem(role.name, role.id)

    def _selected_user_id(self) -> int | None:
        row = self._table.currentRow()
        if row < 0:
            return None
        return self._table.item(row, 0).data(_ID_ROLE)

    def _on_selection_changed(self) -> None:
        row = self._table.currentRow()
        if row < 0 or row >= len(self._rows):
            self._clear_password_panel()
            return

        user_row = self._rows[row]

        self._current_password_edit.setText(user_row["password"])
        self._current_password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._show_current_button.setChecked(False)

        self._new_password_edit.clear()
        self._new_password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._show_new_button.setChecked(False)

        role_index = self._role_combo.findData(user_row["role_id"])
        if role_index >= 0:
            self._role_combo.setCurrentIndex(role_index)

        self._password_group.setTitle(f"Пароль пользователя: {user_row['username']}")

    def _clear_password_panel(self) -> None:
        self._current_password_edit.clear()
        self._new_password_edit.clear()
        self._password_group.setTitle("Выберите пользователя")

    def _toggle_current_password_visibility(self, checked: bool) -> None:
        self._current_password_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        )
        self._show_current_button.setText("Скрыть" if checked else "Показать")

    def _toggle_new_password_visibility(self, checked: bool) -> None:
        self._new_password_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        )
        self._show_new_button.setText("Скрыть" if checked else "Показать")

    def _on_change_password_clicked(self) -> None:
        user_id = self._selected_user_id()
        if user_id is None:
            QMessageBox.warning(self, "Внимание", "Выберите пользователя.")
            return

        new_password = self._new_password_edit.text().strip()
        if len(new_password) < _MIN_PASSWORD_LENGTH:
            QMessageBox.warning(self, "Внимание", "Введите новый пароль (не менее 4 символов).")
            return

        confirm = QMessageBox.question(self, "Подтверждение", "Изменить пароль пользователя?")
        if confirm != QMessageBox.StandardButton.Yes:
            return

        if auth_service.change_password(self._db, user_id, new_password):
            QMessageBox.information(self, "Готово", "Пароль успешно изменён.")
            self.reload()
        else:
            QMessageBox.critical(self, "Ошибка", "Не удалось изменить пароль.")

    def _on_change_role_clicked(self) -> None:
        user_id = self._selected_user_id()
        role_id = self._role_combo.currentData()
        if user_id is None or role_id is None:
            QMessageBox.warning(self, "Внимание", "Выберите пользователя и роль.")
            return

        confirm = QMessageBox.question(
            self, "Подтверждение", f"Назначить роль «{self._role_combo.currentText()}»?"
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return

        if auth_service.change_role(self._db, user_id, RoleId(role_id)):
            QMessageBox.information(self, "Готово", "Роль изменена.")
            self.reload()
        else:
            QMessageBox.critical(self, "Ошибка", "Не удалось изменить роль.")
