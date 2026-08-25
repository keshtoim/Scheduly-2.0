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
