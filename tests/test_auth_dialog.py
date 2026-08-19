from PySide6.QtWidgets import QDialog, QLineEdit

from scheduly.db.connection import Database
from scheduly.ui.dialogs.auth_dialog import AuthDialog


def _dialog(qapp, db: Database) -> AuthDialog:
    dlg = AuthDialog(db)
    dlg.show()
    qapp.processEvents()
    return dlg


def test_empty_fields_show_error(qapp, db: Database) -> None:
    dlg = _dialog(qapp, db)
    dlg._on_login_clicked()
    assert dlg._error_label.isVisible()
    assert dlg._error_label.text() == "Введите логин и пароль."
    assert dlg.result() == QDialog.DialogCode.Rejected


def test_wrong_password_shows_error_and_clears_field(qapp, db: Database) -> None:
    dlg = _dialog(qapp, db)
    dlg._login_edit.setText("kovaleva")
    dlg._password_edit.setText("wrong-password")
    dlg._on_login_clicked()

    assert dlg._error_label.text() == "Неверный логин или пароль."
    assert dlg._password_edit.text() == ""
    assert dlg.result() == QDialog.DialogCode.Rejected


def test_correct_credentials_accept_dialog(qapp, db: Database) -> None:
    password = db.scalar("SELECT password FROM users WHERE username = ?", ("kovaleva",))
    dlg = _dialog(qapp, db)
    dlg._login_edit.setText("kovaleva")
    dlg._password_edit.setText(password)
    dlg._on_login_clicked()

    assert dlg.result() == QDialog.DialogCode.Accepted
    assert dlg.authenticated_user is not None
    assert dlg.authenticated_user.username == "kovaleva"


def test_enter_key_submits_form(qapp, db: Database) -> None:
    password = db.scalar("SELECT password FROM users WHERE username = ?", ("kovaleva",))
    dlg = _dialog(qapp, db)
    dlg._login_edit.setText("kovaleva")
    dlg._password_edit.setText(password)
    dlg._password_edit.returnPressed.emit()

    assert dlg.result() == QDialog.DialogCode.Accepted


def test_show_password_button_toggles_echo_mode(qapp, db: Database) -> None:
    dlg = _dialog(qapp, db)
    assert dlg._password_edit.echoMode() == QLineEdit.EchoMode.Password

    dlg._show_password_button.setChecked(True)
    assert dlg._password_edit.echoMode() == QLineEdit.EchoMode.Normal
    assert dlg._show_password_button.text() == "Скрыть"

    dlg._show_password_button.setChecked(False)
    assert dlg._password_edit.echoMode() == QLineEdit.EchoMode.Password
    assert dlg._show_password_button.text() == "Показать"
