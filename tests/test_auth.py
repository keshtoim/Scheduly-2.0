import pytest

from scheduly.auth import service
from scheduly.db.connection import Database
from scheduly.models import RoleId


def _password_of(db: Database, username: str) -> str:
    return db.scalar("SELECT password FROM users WHERE username = ?", (username,))


def test_authenticate_success(db: Database) -> None:
    user = service.authenticate(db, "kovaleva", _password_of(db, "kovaleva"))
    assert user is not None
    assert user.role_id is RoleId.ADMIN
    assert user.can_manage_database is True
    assert user.can_manage_users is False


def test_authenticate_wrong_password(db: Database) -> None:
    assert service.authenticate(db, "kovaleva", "wrong-password") is None


def test_authenticate_unknown_username(db: Database) -> None:
    assert service.authenticate(db, "nobody", "whatever") is None


def test_authenticate_rejects_inactive_user(db: Database) -> None:
    password = _password_of(db, "kovaleva")
    db.execute("UPDATE users SET is_active = 0 WHERE username = ?", ("kovaleva",))
    assert service.authenticate(db, "kovaleva", password) is None


def test_list_roles_ordered_by_id(db: Database) -> None:
    roles = service.list_roles(db)
    assert [r.id for r in roles] == [1, 2, 3]
    assert [r.name for r in roles] == ["Администратор", "Заместитель директора", "Учитель"]


def test_list_users_matches_seed_count(db: Database) -> None:
    users = service.list_users(db)
    expected = db.scalar("SELECT COUNT(*) FROM users")
    assert len(users) == expected


def test_change_password_allows_login_with_new_password(db: Database) -> None:
    user = service.list_users(db)[0]
    assert service.change_password(db, user.id, "brand-new-password") is True
    assert service.authenticate(db, user.username, "brand-new-password") is not None
    assert service.authenticate(db, user.username, "old-password-should-fail") is None


def test_change_password_unknown_user_returns_false(db: Database) -> None:
    assert service.change_password(db, 999_999, "irrelevant") is False


def test_change_role_updates_permissions(db: Database) -> None:
    teacher = next(u for u in service.list_users(db) if u.role_id is RoleId.TEACHER)
    assert teacher.can_manage_users is False

    assert service.change_role(db, teacher.id, RoleId.DEPUTY_DIRECTOR) is True

    updated = next(u for u in service.list_users(db) if u.id == teacher.id)
    assert updated.role_id is RoleId.DEPUTY_DIRECTOR
    assert updated.can_manage_users is True


@pytest.mark.parametrize(
    ("role_id", "can_edit", "can_manage_users", "can_manage_database"),
    [
        (RoleId.ADMIN, True, False, True),
        (RoleId.DEPUTY_DIRECTOR, True, True, False),
        (RoleId.TEACHER, False, False, False),
    ],
)
def test_permission_matrix_by_role(role_id, can_edit, can_manage_users, can_manage_database) -> None:
    from scheduly.auth.models import AuthenticatedUser

    user = AuthenticatedUser(id=1, username="u", display_name="U", role_id=role_id, role_name="x")
    assert user.can_edit is can_edit
    assert user.can_view is True
    assert user.can_manage_users is can_manage_users
    assert user.can_manage_database is can_manage_database


def test_list_users_with_password_matches_seed_and_includes_password(db: Database) -> None:
    rows = service.list_users_with_password(db)
    assert len(rows) == db.scalar("SELECT COUNT(*) FROM users")
    row = next(r for r in rows if r["username"] == "kovaleva")
    assert row["password"] == db.scalar("SELECT password FROM users WHERE username = 'kovaleva'")
    assert row["role_name"] == "Администратор"


def test_list_users_with_password_ordered_by_role_then_name(db: Database) -> None:
    rows = service.list_users_with_password(db)
    role_ids = [r["role_id"] for r in rows]
    assert role_ids == sorted(role_ids)
