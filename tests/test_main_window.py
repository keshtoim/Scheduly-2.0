from unittest.mock import patch

from PySide6.QtWidgets import QDialog, QToolBar

from scheduly.auth import AuthenticatedUser, authenticate
from scheduly.db.connection import Database
from scheduly.models import RoleId
from scheduly.ui.main_window import MainWindow


def _login(db: Database, username: str) -> AuthenticatedUser:
    password = db.scalar("SELECT password FROM users WHERE username = ?", (username,))
    return authenticate(db, username, password)


def test_admin_does_not_see_users_tab(qapp, db: Database) -> None:
    admin = _login(db, "kovaleva")
    window = MainWindow(admin, db)
    tabs = window.centralWidget()
    assert "Пользователи" not in [tabs.tabText(i) for i in range(tabs.count())]


def test_deputy_director_sees_users_tab(qapp, db: Database) -> None:
    row = db.query_one("SELECT username FROM users WHERE role_id = ? LIMIT 1", (RoleId.DEPUTY_DIRECTOR,))
    deputy = _login(db, row["username"])
    window = MainWindow(deputy, db)
    tabs = window.centralWidget()
    assert "Пользователи" in [tabs.tabText(i) for i in range(tabs.count())]


def test_tab_order_matches_design(qapp, db: Database) -> None:
    """Справочники и Нагрузка больше не отдельные вкладки — переехали
    в «Настройки» → «Учебный процесс»."""
    admin = _login(db, "kovaleva")
    window = MainWindow(admin, db)
    tabs = window.centralWidget()
    assert [tabs.tabText(i) for i in range(tabs.count())] == ["Расписание", "Составление"]


def test_status_bar_shows_user_and_role(qapp, db: Database) -> None:
    admin = _login(db, "kovaleva")
    window = MainWindow(admin, db)
    message = window.statusBar().currentMessage()
    assert admin.display_name in message
    assert admin.role_name in message


def test_teacher_sees_but_cannot_use_compose_tab(qapp, db: Database) -> None:
    row = db.query_one("SELECT username FROM users WHERE role_id = ? LIMIT 1", (RoleId.TEACHER,))
    teacher = _login(db, row["username"])
    window = MainWindow(teacher, db)
    tabs = window.centralWidget()
    labels = [tabs.tabText(i) for i in range(tabs.count())]

    assert labels == ["Расписание", "Составление"]
    assert tabs.isTabEnabled(labels.index("Расписание"))
    assert not tabs.isTabEnabled(labels.index("Составление"))


def test_admin_and_deputy_have_compose_tab_enabled(qapp, db: Database) -> None:
    for username in ("kovaleva", db.query_one(
        "SELECT username FROM users WHERE role_id = ? LIMIT 1", (RoleId.DEPUTY_DIRECTOR,)
    )["username"]):
        user = _login(db, username)
        window = MainWindow(user, db)
        tabs = window.centralWidget()
        for i in range(tabs.count()):
            if tabs.tabText(i) == "Пользователи":
                continue
            assert tabs.isTabEnabled(i), f"{tabs.tabText(i)} should be enabled for {username}"


def test_settings_button_available_to_every_role(qapp, db: Database) -> None:
    """«Настройки» теперь доступна всем — «Оформление» внутри не
    завязано на права, а «Учебный процесс» сам скрывается для не-can_edit
    (это уже дело SettingsDialog, не тулбара)."""
    teacher_row = db.query_one("SELECT username FROM users WHERE role_id = ? LIMIT 1", (RoleId.TEACHER,))
    for username in ("kovaleva", teacher_row["username"]):
        user = _login(db, username)
        window = MainWindow(user, db)
        toolbars = window.findChildren(QToolBar)
        assert len(toolbars) == 1
        action_texts = [a.text() for a in toolbars[0].actions()]
        assert "⚙ Настройки" in action_texts


def test_settings_action_is_rightmost_in_toolbar(qapp, db: Database) -> None:
    admin = _login(db, "kovaleva")
    window = MainWindow(admin, db)
    toolbar = window.findChildren(QToolBar)[0]
    assert toolbar.actions()[-1].text() == "⚙ Настройки"


def test_settings_button_opens_dialog_and_refreshes_data_tabs(qapp, db: Database) -> None:
    admin = _login(db, "kovaleva")
    window = MainWindow(admin, db)

    with patch("scheduly.ui.main_window.SettingsDialog") as mock_dialog, \
         patch.object(window._schedule_view_tab, "reload") as reload_schedule, \
         patch.object(window._compose_tab, "reload") as reload_compose:
        mock_dialog.return_value.exec.return_value = QDialog.DialogCode.Accepted
        window._on_settings_clicked()

    mock_dialog.assert_called_once_with(db, admin, parent=window)
    mock_dialog.return_value.exec.assert_called_once()
    reload_schedule.assert_called_once()
    reload_compose.assert_called_once()
