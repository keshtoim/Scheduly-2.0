from unittest.mock import patch

from PySide6.QtWidgets import QLineEdit, QMessageBox

from scheduly.db.connection import Database
from scheduly.models import RoleId
from scheduly.ui.widgets.users_tab import UsersTab

_ID_ROLE = 256  # Qt.ItemDataRole.UserRole


def test_loads_all_users_from_seed(qapp, db: Database) -> None:
    tab = UsersTab(db)
    assert tab._table.rowCount() == db.scalar("SELECT COUNT(*) FROM users")


def test_role_combo_lists_all_roles(qapp, db: Database) -> None:
    tab = UsersTab(db)
    assert tab._role_combo.count() == db.scalar("SELECT COUNT(*) FROM roles")


def test_selecting_row_shows_password_and_role(qapp, db: Database) -> None:
    tab = UsersTab(db)
    tab._table.selectRow(0)

    user_id = tab._table.item(0, 0).data(_ID_ROLE)
    expected_password = db.scalar("SELECT password FROM users WHERE id = ?", (user_id,))
    expected_role_id = db.scalar("SELECT role_id FROM users WHERE id = ?", (user_id,))
    username = db.scalar("SELECT username FROM users WHERE id = ?", (user_id,))

    assert tab._current_password_edit.text() == expected_password
    assert tab._current_password_edit.echoMode() == QLineEdit.EchoMode.Password
    assert tab._role_combo.currentData() == expected_role_id
    assert tab._password_group.title() == f"Пароль пользователя: {username}"


def test_no_selection_shows_placeholder(qapp, db: Database) -> None:
    tab = UsersTab(db)
    tab._table.setCurrentCell(-1, -1)
    assert tab._password_group.title() == "Выберите пользователя"
    assert tab._current_password_edit.text() == ""


def test_show_current_password_toggle(qapp, db: Database) -> None:
    tab = UsersTab(db)
    tab._table.selectRow(0)
    assert tab._current_password_edit.echoMode() == QLineEdit.EchoMode.Password

    tab._show_current_button.setChecked(True)
    assert tab._current_password_edit.echoMode() == QLineEdit.EchoMode.Normal
    assert tab._show_current_button.text() == "Скрыть"

    tab._show_current_button.setChecked(False)
    assert tab._current_password_edit.echoMode() == QLineEdit.EchoMode.Password


def test_change_password_too_short_is_rejected(qapp, db: Database) -> None:
    tab = UsersTab(db)
    tab._table.selectRow(0)
    user_id = tab._table.item(0, 0).data(_ID_ROLE)
    original = db.scalar("SELECT password FROM users WHERE id = ?", (user_id,))

    tab._new_password_edit.setText("abc")
    with patch.object(QMessageBox, "warning") as warning:
        tab._on_change_password_clicked()

    warning.assert_called_once()
    assert db.scalar("SELECT password FROM users WHERE id = ?", (user_id,)) == original


def test_change_password_declined_keeps_old_password(qapp, db: Database) -> None:
    tab = UsersTab(db)
    tab._table.selectRow(0)
    user_id = tab._table.item(0, 0).data(_ID_ROLE)
    original = db.scalar("SELECT password FROM users WHERE id = ?", (user_id,))

    tab._new_password_edit.setText("newpass1")
    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
        tab._on_change_password_clicked()

    assert db.scalar("SELECT password FROM users WHERE id = ?", (user_id,)) == original


def test_change_password_confirmed_updates_db_and_reloads(qapp, db: Database) -> None:
    tab = UsersTab(db)
    tab._table.selectRow(0)
    user_id = tab._table.item(0, 0).data(_ID_ROLE)

    tab._new_password_edit.setText("newpass1")
    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes), \
         patch.object(QMessageBox, "information") as info:
        tab._on_change_password_clicked()

    info.assert_called_once()
    assert db.scalar("SELECT password FROM users WHERE id = ?", (user_id,)) == "newpass1"
    assert tab._password_group.title() == "Выберите пользователя"  # reload() сбрасывает панель


def test_change_password_without_selection_warns(qapp, db: Database) -> None:
    tab = UsersTab(db)
    tab._table.setCurrentCell(-1, -1)
    with patch.object(QMessageBox, "warning") as warning:
        tab._on_change_password_clicked()
    warning.assert_called_once()


def test_change_role_confirmed_updates_db(qapp, db: Database) -> None:
    tab = UsersTab(db)
    tab._table.selectRow(0)
    user_id = tab._table.item(0, 0).data(_ID_ROLE)
    teacher_index = tab._role_combo.findData(int(RoleId.TEACHER))
    tab._role_combo.setCurrentIndex(teacher_index)

    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes), \
         patch.object(QMessageBox, "information") as info:
        tab._on_change_role_clicked()

    info.assert_called_once()
    assert db.scalar("SELECT role_id FROM users WHERE id = ?", (user_id,)) == RoleId.TEACHER


def test_change_role_declined_keeps_old_role(qapp, db: Database) -> None:
    tab = UsersTab(db)
    tab._table.selectRow(0)
    user_id = tab._table.item(0, 0).data(_ID_ROLE)
    original_role = db.scalar("SELECT role_id FROM users WHERE id = ?", (user_id,))
    teacher_index = tab._role_combo.findData(int(RoleId.TEACHER))
    tab._role_combo.setCurrentIndex(teacher_index)

    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
        tab._on_change_role_clicked()

    assert db.scalar("SELECT role_id FROM users WHERE id = ?", (user_id,)) == original_role


def test_change_role_without_selection_warns(qapp, db: Database) -> None:
    tab = UsersTab(db)
    tab._table.setCurrentCell(-1, -1)
    with patch.object(QMessageBox, "warning") as warning, \
         patch.object(QMessageBox, "question") as question:
        tab._on_change_role_clicked()
    warning.assert_called_once()
    question.assert_not_called()
