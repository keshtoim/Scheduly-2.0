"""Вкладка «Предметы» справочников: перенос предметной части ReferencesControl.cs.

Тот же паттерн, что и TeachersTab: таблица + быстрое добавление по
Enter, двойной клик — правка через QuickEditDialog, удаление — с
подтверждением. Единственное поле — «Название».
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from scheduly.db.connection import Database
from scheduly.models import Subject
from scheduly.services import references
from scheduly.services.errors import SchedulyError

_COLUMNS = ["Название"]
_ID_ROLE = Qt.ItemDataRole.UserRole


class SubjectsTab(QWidget):
    def __init__(self, db: Database, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._db = db

        self._table = QTableWidget(0, len(_COLUMNS))
        self._table.setHorizontalHeaderLabels(_COLUMNS)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.cellDoubleClicked.connect(self._on_row_double_clicked)

        self._name_edit = QLineEdit()
        self._name_edit.setPlaceholderText("Название")
        self._name_edit.returnPressed.connect(self._on_add_clicked)

        add_button = QPushButton("Добавить")
        add_button.clicked.connect(self._on_add_clicked)
        delete_button = QPushButton("Удалить")
        delete_button.clicked.connect(self._on_delete_clicked)

        form_row = QHBoxLayout()
        form_row.addWidget(self._name_edit)
        form_row.addWidget(add_button)
        form_row.addWidget(delete_button)

        layout = QVBoxLayout(self)
        layout.addWidget(self._table)
        layout.addLayout(form_row)

        self.reload()

    def reload(self) -> None:
        subjects = references.list_subjects(self._db)
        self._table.setRowCount(len(subjects))
        for row, subject in enumerate(subjects):
            self._set_row(row, subject)

    def _set_row(self, row: int, subject: Subject) -> None:
        item = QTableWidgetItem(subject.name)
        item.setData(_ID_ROLE, subject.id)
        self._table.setItem(row, 0, item)

    def _on_add_clicked(self) -> None:
        name = self._name_edit.text().strip()
        if not name:
            return

        try:
            references.add_subject(self._db, name)
        except SchedulyError as exc:
            QMessageBox.warning(self, "Внимание", str(exc))
            return

        self._name_edit.clear()
        self.reload()

    def _on_delete_clicked(self) -> None:
        subject_id = self._selected_subject_id()
        if subject_id is None:
            return

        confirm = QMessageBox.question(self, "Подтверждение", "Удалить выбранную запись?")
        if confirm != QMessageBox.StandardButton.Yes:
            return

        try:
            references.delete_subject(self._db, subject_id)
        except SchedulyError as exc:
            QMessageBox.warning(self, "Внимание", str(exc))
            return

        self.reload()

    def _on_row_double_clicked(self, row: int, _column: int) -> None:
        subject_id = self._table.item(row, 0).data(_ID_ROLE)
        from scheduly.ui.dialogs.quick_edit_dialog import QuickEditDialog

        initial = [self._table.item(row, 0).text()]
        dialog = QuickEditDialog("Изменить предмет", _COLUMNS, initial, parent=self)
        if dialog.exec() != QuickEditDialog.DialogCode.Accepted:
            return

        name = dialog.values[0].strip()
        if not name:
            return

        try:
            references.update_subject(self._db, subject_id, name)
        except SchedulyError as exc:
            QMessageBox.warning(self, "Внимание", str(exc))
            return

        self.reload()

    def _selected_subject_id(self) -> int | None:
        row = self._table.currentRow()
        if row < 0:
            return None
        return self._table.item(row, 0).data(_ID_ROLE)
