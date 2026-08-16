"""Модель авторизованного пользователя и его прав доступа."""

from __future__ import annotations

from dataclasses import dataclass

from scheduly.models import RoleId


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    """Пользователь, прошедший авторизацию, вместе с его правами.

    Права соответствуют таблице ролей из README:
    Администратор и Заместитель директора могут составлять расписание,
    но только Заместитель директора управляет пользователями, а только
    Администратор — базой данных. Учитель может только просматривать.
    """

    id: int
    username: str
    display_name: str
    role_id: RoleId
    role_name: str

    @property
    def can_edit(self) -> bool:
        """Может редактировать расписание, нагрузку и справочники."""
        return self.role_id in (RoleId.ADMIN, RoleId.DEPUTY_DIRECTOR)

    @property
    def can_view(self) -> bool:
        """Может просматривать расписание."""
        return True

    @property
    def can_manage_users(self) -> bool:
        """Может управлять пользователями и менять пароли/роли."""
        return self.role_id is RoleId.DEPUTY_DIRECTOR

    @property
    def can_manage_database(self) -> bool:
        """Имеет полный доступ к БД (справочники, массовые операции)."""
        return self.role_id is RoleId.ADMIN
