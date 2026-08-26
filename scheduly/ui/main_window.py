"""Главное окно: перенос MainForm.cs — TabWidget с ролевыми ограничениями.

В оригинале «Пользователи» и «Настройки» — не вкладки, а кнопки,
открывающие отдельные диалоги (UserManagementForm/SettingsForm); здесь
«Пользователи» сделана вкладкой — более привычный для табового
интерфейса паттерн, а не буквальный перенос. «Настройки» осталась
диалогом (редко используемая админская утилита, не тянет на
постоянную вкладку) — открывается кнопкой на панели инструментов,
видна только при can_edit, так же, как buttonSettings.Visible в
оригинале.

Роли без права редактирования («Учитель») в оригинале не теряют
вкладки Составление/Нагрузка/Справочники из вида — они просто
задизейблены (tabControl.TabPages[...].Enabled = canEdit), поэтому
здесь они тоже видны, но неактивны, а не скрыты.
"""

from __future__ import annotations

from PySide6.QtWidgets import QMainWindow, QTabWidget, QToolBar

from scheduly.auth import AuthenticatedUser
from scheduly.db.connection import Database
from scheduly.ui.dialogs.settings_dialog import SettingsDialog
from scheduly.ui.widgets.compose_schedule_tab import ComposeScheduleTab
from scheduly.ui.widgets.references_widget import ReferencesWidget
from scheduly.ui.widgets.schedule_view_tab import ScheduleViewTab
from scheduly.ui.widgets.users_tab import UsersTab
from scheduly.ui.widgets.workload_tab import WorkloadTab


class MainWindow(QMainWindow):
    def __init__(self, user: AuthenticatedUser, db: Database) -> None:
        super().__init__()
        self._user = user
        self._db = db

        self.setWindowTitle("Scheduly 2.0")
        self.resize(1280, 800)

        tabs = QTabWidget()
        tabs.addTab(ScheduleViewTab(db), "Расписание")
        compose_index = tabs.addTab(ComposeScheduleTab(db), "Составление")
        workload_index = tabs.addTab(WorkloadTab(db), "Нагрузка")
        references_index = tabs.addTab(ReferencesWidget(db), "Справочники")
        if user.can_manage_users:
            tabs.addTab(UsersTab(db), "Пользователи")

        if not user.can_edit:
            for index in (compose_index, workload_index, references_index):
                tabs.setTabEnabled(index, False)

        self.setCentralWidget(tabs)

        if user.can_edit:
            toolbar = QToolBar()
            toolbar.setMovable(False)
            settings_action = toolbar.addAction("⚙ Настройки")
            settings_action.triggered.connect(self._on_settings_clicked)
            self.addToolBar(toolbar)

        access = "просмотр и составление" if user.can_edit else "только просмотр"
        self.statusBar().showMessage(f"{user.display_name} — {user.role_name} | Расписание: {access}")

    def _on_settings_clicked(self) -> None:
        SettingsDialog(self._db, parent=self).exec()
