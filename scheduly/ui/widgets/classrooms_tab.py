"""Вкладка «Кабинеты» справочников: перенос кабинетной части ReferencesControl.cs.

Таблица + инлайн-форма добавления (номер, вместимость, тип) снизу,
двойной клик открывает QuickEditClassroomDialog (у кабинета есть
выпадающий список типа, поэтому редактирование не укладывается в
общий текстовый QuickEditDialog). Удаление — с подтверждением;
кабинет, используемый в расписании, защищён триггером БД.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from scheduly.db.connection import Database
from scheduly.services import references
from scheduly.services.errors import SchedulyError

_COLUMNS = ["Кабинет", "Вместимость", "Тип"]
_ID_ROLE = Qt.ItemDataRole.UserRole
_DEFAULT_CAPACITY = 30


class ClassroomsTab(QWidget):
    def __init__(self, db: Database, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._db = db

        self._table = QTableWidget(0, len(_COLUMNS))
        self._table.setHorizontalHeaderLabels(_COLUMNS)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.cellDoubleClicked.connect(self._on_row_double_clicked)

        self._number_spin = QSpinBox()
        self._number_spin.setRange(0, 999)
        self._number_spin.setPrefix("№ ")

        self._capacity_spin = QSpinBox()
        self._capacity_spin.setRange(0, 200)
        self._capacity_spin.setValue(_DEFAULT_CAPACITY)
        self._capacity_spin.setPrefix("Вместимость: ")

        self._type_combo = QComboBox()

        add_button = QPushButton("Добавить")
        add_button.clicked.connect(self._on_add_clicked)
        delete_button = QPushButton("Удалить")
        delete_button.clicked.connect(self._on_delete_clicked)

        form_row = QHBoxLayout()
        form_row.addWidget(self._number_spin)
        form_row.addWidget(self._capacity_spin)
        form_row.addWidget(self._type_combo)
        form_row.addWidget(add_button)
        form_row.addWidget(delete_button)

        layout = QVBoxLayout(self)
        layout.addWidget(self._table)
        layout.addLayout(form_row)

        self.reload()

    def reload(self) -> None:
        self._reload_types()
        classrooms = references.list_classrooms(self._db)
        self._table.setRowCount(len(classrooms))
        for row, classroom in enumerate(classrooms):
            self._set_row(row, classroom)

    def _reload_types(self) -> None:
        current_id = self._type_combo.currentData()
        self._type_combo.clear()
        for classroom_type in references.list_classroom_types(self._db):
            self._type_combo.addItem(classroom_type.name, classroom_type.id)
        if current_id is not None:
            index = self._type_combo.findData(current_id)
            if index >= 0:
                self._type_combo.setCurrentIndex(index)

    def _set_row(self, row: int, classroom) -> None:
        values = [str(classroom["number"]), str(classroom["capacity"]), classroom["classroom_type"]]
        for col, value in enumerate(values):
            item = QTableWidgetItem(value)
            if col == 0:
                item.setData(_ID_ROLE, classroom["id"])
            self._table.setItem(row, col, item)

    def _on_add_clicked(self) -> None:
        if self._number_spin.value() <= 0 or self._type_combo.currentData() is None:
            return

        capacity = self._capacity_spin.value() or _DEFAULT_CAPACITY

        try:
            references.add_classroom(
                self._db,
                number=self._number_spin.value(),
                capacity=capacity,
                classroom_type_id=self._type_combo.currentData(),
            )
        except SchedulyError as exc:
            QMessageBox.warning(self, "Внимание", str(exc))
            return

        self._number_spin.setValue(0)
        self._capacity_spin.setValue(_DEFAULT_CAPACITY)
        self.reload()

    def _on_delete_clicked(self) -> None:
        classroom_id = self._selected_classroom_id()
        if classroom_id is None:
            return

        confirm = QMessageBox.question(self, "Подтверждение", "Удалить выбранную запись?")
        if confirm != QMessageBox.StandardButton.Yes:
            return

        try:
            references.delete_classroom(self._db, classroom_id)
        except SchedulyError as exc:
            QMessageBox.warning(self, "Внимание", str(exc))
            return

        self.reload()

    def _on_row_double_clicked(self, row: int, _column: int) -> None:
        classroom_id = self._table.item(row, 0).data(_ID_ROLE)
        number = int(self._table.item(row, 0).text())
        capacity = int(self._table.item(row, 1).text())
        type_id = self._db.scalar("SELECT classroom_type_id FROM classrooms WHERE id = ?", (classroom_id,))

        from scheduly.ui.dialogs.quick_edit_classroom_dialog import QuickEditClassroomDialog

        dialog = QuickEditClassroomDialog(
            references.list_classroom_types(self._db),
            number=number,
            capacity=capacity,
            type_id=type_id,
            parent=self,
        )
        if dialog.exec() != QuickEditClassroomDialog.DialogCode.Accepted:
            return

        try:
            references.update_classroom(
                self._db,
                classroom_id,
                number=dialog.number,
                capacity=dialog.capacity,
                classroom_type_id=dialog.type_id,
            )
        except SchedulyError as exc:
            QMessageBox.warning(self, "Внимание", str(exc))
            return

        self.reload()

    def _selected_classroom_id(self) -> int | None:
        row = self._table.currentRow()
        if row < 0:
            return None
        return self._table.item(row, 0).data(_ID_ROLE)
