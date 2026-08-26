"""Главное окно: перенос MainForm.cs — TabWidget с ролевыми ограничениями.

В оригинале «Пользователи» и «Настройки» — не вкладки, а кнопки,
открывающие отдельные диалоги (UserManagementForm/SettingsForm); здесь
«Пользователи» сделана вкладкой — более привычный для табового
интерфейса паттерн, а не буквальный перенос.

«Настройки» осталась диалогом (в правом верхнем углу тулбара, доступна
всем ролям — внутри есть вкладка «Оформление» с личными настройками
отображения, не завязанными на права). «Справочники» и «Нагрузка»
больше не отдельные вкладки главного окна — они переехали внутрь
«Настройки» → «Учебный процесс» (видна только can_edit): это
административная настройка школьных данных, обновляется редко, в
отличие от «Расписание»/«Составление», которыми пользуются постоянно.

Роль без права редактирования («Учитель») в оригинале не теряет
вкладку «Составление» из вида — она просто задизейблена
(tabControl.TabPages[...].Enabled = canEdit), поэтому здесь она тоже
видна, но неактивна, а не скрыта.
"""

from __future__ import annotations

from PySide6.QtWidgets import QMainWindow, QSizePolicy, QTabWidget, QToolBar, QWidget

from scheduly.auth import AuthenticatedUser
from scheduly.db.connection import Database
from scheduly.ui.dialogs.settings_dialog import SettingsDialog
from scheduly.ui.widgets.compose_schedule_tab import ComposeScheduleTab
from scheduly.ui.widgets.schedule_view_tab import ScheduleViewTab
from scheduly.ui.widgets.users_tab import UsersTab


class MainWindow(QMainWindow):
    def __init__(self, user: AuthenticatedUser, db: Database) -> None:
        super().__init__()
        self._user = user
        self._db = db

        self.setWindowTitle("Scheduly 2.0")
        self.resize(1280, 800)

        self._schedule_view_tab = ScheduleViewTab(db)
        self._compose_tab = ComposeScheduleTab(db)

        tabs = QTabWidget()
        tabs.addTab(self._schedule_view_tab, "Расписание")
        compose_index = tabs.addTab(self._compose_tab, "Составление")
        if user.can_manage_users:
            tabs.addTab(UsersTab(db), "Пользователи")

        if not user.can_edit:
            tabs.setTabEnabled(compose_index, False)

        self.setCentralWidget(tabs)

        toolbar = QToolBar()
        toolbar.setMovable(False)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        toolbar.addWidget(spacer)

        settings_action = toolbar.addAction("⚙ Настройки")
        settings_action.triggered.connect(self._on_settings_clicked)

        self.addToolBar(toolbar)

        access = "просмотр и составление" if user.can_edit else "только просмотр"
        self.statusBar().showMessage(f"{user.display_name} — {user.role_name} | Расписание: {access}")

    def _on_settings_clicked(self) -> None:
        SettingsDialog(self._db, self._user, parent=self).exec()
        # Справочники/Нагрузка живут внутри «Настройки» — данные могли
        # измениться, пока диалог был открыт.
        self._schedule_view_tab.reload()
        self._compose_tab.reload()
