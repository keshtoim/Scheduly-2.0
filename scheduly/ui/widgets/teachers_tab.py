"""Вкладка «Учителя» справочников: перенос учительской части ReferencesControl.cs.

Таблица + быстрое добавление (Enter добавляет запись), двойной клик по
строке открывает QuickEditDialog, удаление — с подтверждением. Ошибки
бизнес-правил (например, некорректная ставка) показываются пользователю
тем же текстом, что и в оригинале.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDoubleSpinBox,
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
from scheduly.models import Teacher
from scheduly.services import references
from scheduly.services.errors import SchedulyError

_COLUMNS = ["Фамилия", "Имя", "Отчество", "Ставка"]
_ID_ROLE = Qt.ItemDataRole.UserRole


class TeachersTab(QWidget):
    def __init__(self, db: Database, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._db = db

        self._table = QTableWidget(0, len(_COLUMNS))
        self._table.setHorizontalHeaderLabels(_COLUMNS)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.cellDoubleClicked.connect(self._on_row_double_clicked)

        self._last_name_edit = QLineEdit()
        self._last_name_edit.setPlaceholderText("Фамилия")
        self._first_name_edit = QLineEdit()
        self._first_name_edit.setPlaceholderText("Имя")
        self._patronymic_edit = QLineEdit()
        self._patronymic_edit.setPlaceholderText("Отчество")

        self._rate_spin = QDoubleSpinBox()
        self._rate_spin.setRange(0, 60)
        self._rate_spin.setSingleStep(1.0)
        self._rate_spin.setValue(1.0)
        self._rate_spin.setPrefix("Ставка: ")

        add_button = QPushButton("Добавить")
        add_button.clicked.connect(self._on_add_clicked)
        delete_button = QPushButton("Удалить")
        delete_button.clicked.connect(self._on_delete_clicked)

        for edit in (self._last_name_edit, self._first_name_edit, self._patronymic_edit):
            edit.returnPressed.connect(self._on_add_clicked)

        form_row = QHBoxLayout()
        form_row.addWidget(self._last_name_edit)
        form_row.addWidget(self._first_name_edit)
        form_row.addWidget(self._patronymic_edit)
        form_row.addWidget(self._rate_spin)
        form_row.addWidget(add_button)
        form_row.addWidget(delete_button)

        layout = QVBoxLayout(self)
        layout.addWidget(self._table)
        layout.addLayout(form_row)

        self.reload()

    def reload(self) -> None:
        teachers = references.list_teachers(self._db)
        self._table.setRowCount(len(teachers))
        for row, teacher in enumerate(teachers):
            self._set_row(row, teacher)

    def _set_row(self, row: int, teacher: Teacher) -> None:
        values = [teacher.last_name, teacher.first_name, teacher.patronymic, f"{teacher.rate:g}"]
        for col, value in enumerate(values):
            item = QTableWidgetItem(value)
            if col == 0:
                item.setData(_ID_ROLE, teacher.id)
            self._table.setItem(row, col, item)

    def _on_add_clicked(self) -> None:
        last_name = self._last_name_edit.text().strip()
        if not last_name:
            return

        # Как и в оригинале (buttonAddTeacher_Click): некорректная ставка
        # молча заменяется значением по умолчанию, а не отклоняется —
        # sp_AddTeacher.rate<=0 проверка остаётся для прямых вызовов.
        rate = self._rate_spin.value() if self._rate_spin.value() > 0 else 1.0

        try:
            references.add_teacher(
                self._db,
                last_name=last_name,
                first_name=self._first_name_edit.text().strip(),
                patronymic=self._patronymic_edit.text().strip(),
                rate=rate,
            )
        except SchedulyError as exc:
            QMessageBox.warning(self, "Внимание", str(exc))
            return

        self._last_name_edit.clear()
        self._first_name_edit.clear()
        self._patronymic_edit.clear()
        self._rate_spin.setValue(1.0)
        self.reload()

    def _on_delete_clicked(self) -> None:
        teacher_id = self._selected_teacher_id()
        if teacher_id is None:
            return

        confirm = QMessageBox.question(
            self, "Подтверждение", "Удалить выбранную запись?"
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return

        try:
            references.delete_teacher(self._db, teacher_id)
        except SchedulyError as exc:
            QMessageBox.warning(self, "Внимание", str(exc))
            return

        self.reload()

    def _on_row_double_clicked(self, row: int, _column: int) -> None:
        teacher_id = self._table.item(row, 0).data(_ID_ROLE)
        from scheduly.ui.dialogs.quick_edit_dialog import QuickEditDialog

        initial = [self._table.item(row, col).text() for col in range(4)]
        dialog = QuickEditDialog("Изменить учителя", _COLUMNS, initial, parent=self)
        if dialog.exec() != QuickEditDialog.DialogCode.Accepted:
            return

        last_name, first_name, patronymic, rate_text = dialog.values
        try:
            rate = float(rate_text.replace(",", "."))
        except ValueError:
            rate = 0.0

        try:
            references.update_teacher(
                self._db,
                teacher_id,
                last_name=last_name.strip(),
                first_name=first_name.strip(),
                patronymic=patronymic.strip(),
                rate=rate,
            )
        except SchedulyError as exc:
            QMessageBox.warning(self, "Внимание", str(exc))
            return

        self.reload()

    def _selected_teacher_id(self) -> int | None:
        row = self._table.currentRow()
        if row < 0:
            return None
        return self._table.item(row, 0).data(_ID_ROLE)
