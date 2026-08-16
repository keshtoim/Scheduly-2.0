"""Авторизация пользователей: логин, смена пароля/роли, список пользователей.

Пароли сравниваются в открытом виде — так же, как в Scheduly 1.0 (см.
«Известные ограничения» в README оригинального проекта). Переход на
хэширование паролей — отдельная задача, не часть функционального
переноса.
"""

from __future__ import annotations

from scheduly.auth.models import AuthenticatedUser
from scheduly.db.connection import Database
from scheduly.models import Role, RoleId

_USER_WITH_ROLE_COLUMNS = """
    SELECT u.id, u.username, u.display_name, u.role_id, r.name AS role_name
    FROM users u
    JOIN roles r ON u.role_id = r.id
"""


def _row_to_user(row) -> AuthenticatedUser:
    return AuthenticatedUser(
        id=row["id"],
        username=row["username"],
        display_name=row["display_name"],
        role_id=RoleId(row["role_id"]),
        role_name=row["role_name"],
    )


def authenticate(db: Database, username: str, password: str) -> AuthenticatedUser | None:
    """Проверяет логин и пароль. Возвращает пользователя при успехе, иначе None.

    Неактивные пользователи (is_active = 0) не проходят авторизацию.
    """
    row = db.query_one(
        f"{_USER_WITH_ROLE_COLUMNS} WHERE u.username = ? AND u.password = ? AND u.is_active = 1",
        (username, password),
    )
    return _row_to_user(row) if row is not None else None


def change_password(db: Database, user_id: int, new_password: str) -> bool:
    """Меняет пароль пользователя. Доступно роли «Заместитель директора»."""
    return db.execute("UPDATE users SET password = ? WHERE id = ?", (new_password, user_id)) > 0


def change_role(db: Database, user_id: int, role_id: RoleId) -> bool:
    """Меняет роль пользователя. Доступно роли «Заместитель директора»."""
    return db.execute("UPDATE users SET role_id = ? WHERE id = ?", (int(role_id), user_id)) > 0


def list_users(db: Database) -> list[AuthenticatedUser]:
    """Все пользователи с их ролями, отсортированные по роли и отображаемому имени."""
    rows = db.query(f"{_USER_WITH_ROLE_COLUMNS} ORDER BY r.id, u.display_name")
    return [_row_to_user(row) for row in rows]


def list_roles(db: Database) -> list[Role]:
    """Все роли, отсортированные по id — для выпадающего списка смены роли."""
    return [Role.from_row(row) for row in db.query("SELECT * FROM roles ORDER BY id")]
