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
    admin = _login(db, "kovaleva")
    window = MainWindow(admin, db)
    tabs = window.centralWidget()
    assert [tabs.tabText(i) for i in range(tabs.count())] == [
        "Расписание",
        "Составление",
        "Нагрузка",
        "Справочники",
    ]


def test_references_tab_hosts_working_teachers_subtab(qapp, db: Database) -> None:
    admin = _login(db, "kovaleva")
    window = MainWindow(admin, db)
    tabs = window.centralWidget()
    references_index = [tabs.tabText(i) for i in range(tabs.count())].index("Справочники")
    references = tabs.widget(references_index)
    assert references.tabText(0) == "Учителя"
    assert references.widget(0)._table.rowCount() == db.scalar("SELECT COUNT(*) FROM teachers")


def test_status_bar_shows_user_and_role(qapp, db: Database) -> None:
    admin = _login(db, "kovaleva")
    window = MainWindow(admin, db)
    message = window.statusBar().currentMessage()
    assert admin.display_name in message
    assert admin.role_name in message


def test_teacher_sees_but_cannot_use_edit_tabs(qapp, db: Database) -> None:
    row = db.query_one("SELECT username FROM users WHERE role_id = ? LIMIT 1", (RoleId.TEACHER,))
    teacher = _login(db, row["username"])
    window = MainWindow(teacher, db)
    tabs = window.centralWidget()
    labels = [tabs.tabText(i) for i in range(tabs.count())]

    assert labels == ["Расписание", "Составление", "Нагрузка", "Справочники"]
    assert tabs.isTabEnabled(labels.index("Расписание"))
    assert not tabs.isTabEnabled(labels.index("Составление"))
    assert not tabs.isTabEnabled(labels.index("Нагрузка"))
    assert not tabs.isTabEnabled(labels.index("Справочники"))


def test_admin_and_deputy_have_all_edit_tabs_enabled(qapp, db: Database) -> None:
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


def test_can_edit_user_has_settings_toolbar_button(qapp, db: Database) -> None:
    from PySide6.QtWidgets import QToolBar

    admin = _login(db, "kovaleva")
    window = MainWindow(admin, db)
    toolbars = window.findChildren(QToolBar)
    assert len(toolbars) == 1
    action_texts = [a.text() for a in toolbars[0].actions()]
    assert "⚙ Настройки" in action_texts


def test_teacher_has_toolbar_without_settings_button(qapp, db: Database) -> None:
    """Тулбар есть у всех ролей (переключатель темы), но кнопка
    «Настройки» — только при can_edit."""
    from PySide6.QtWidgets import QToolBar

    teacher_row = db.query_one("SELECT username FROM users WHERE role_id = ? LIMIT 1", (RoleId.TEACHER,))
    teacher = _login(db, teacher_row["username"])
    window = MainWindow(teacher, db)
    toolbars = window.findChildren(QToolBar)
    assert len(toolbars) == 1
    action_texts = [a.text() for a in toolbars[0].actions()]
    assert "⚙ Настройки" not in action_texts


def test_settings_button_opens_settings_dialog(qapp, db: Database) -> None:
    from unittest.mock import patch

    from PySide6.QtWidgets import QDialog

    admin = _login(db, "kovaleva")
    window = MainWindow(admin, db)

    with patch("scheduly.ui.main_window.SettingsDialog") as mock_dialog:
        mock_dialog.return_value.exec.return_value = QDialog.DialogCode.Rejected
        window._on_settings_clicked()

    mock_dialog.assert_called_once_with(db, parent=window)
    mock_dialog.return_value.exec.assert_called_once()


def test_theme_toggle_available_to_every_role(qapp, db: Database) -> None:
    teacher_row = db.query_one("SELECT username FROM users WHERE role_id = ? LIMIT 1", (RoleId.TEACHER,))
    for username in ("kovaleva", teacher_row["username"]):
        user = _login(db, username)
        window = MainWindow(user, db)
        assert window._theme_action is not None
        assert window._theme_action.text() != ""


def test_theme_toggle_switches_app_theme_and_updates_label(qapp, db: Database, tmp_path, monkeypatch) -> None:
    from scheduly.ui import theme

    monkeypatch.setattr(theme, "_SETTINGS_PATH", tmp_path / "app_settings.json")
    theme.apply_theme(qapp, theme.Theme.DARK)
    admin = _login(db, "kovaleva")
    window = MainWindow(admin, db)
    assert theme.current_theme() == theme.Theme.DARK
    assert "Светлая" in window._theme_action.text()

    window._on_theme_toggle_clicked()

    assert theme.current_theme() == theme.Theme.LIGHT
    assert "Тёмная" in window._theme_action.text()

    window._on_theme_toggle_clicked()

    assert theme.current_theme() == theme.Theme.DARK
    assert "Светлая" in window._theme_action.text()
