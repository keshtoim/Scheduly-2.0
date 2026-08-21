"""Вкладка «Классы» справочников: перенос классовой части ReferencesControl.cs.

Отличается от остальных справочников тем, что редактирование не
открывает отдельный диалог: как и в оригинале (buttonEditClass_Click),
двойной клик по строке использует ТЕКУЩИЙ выбор в комбобоксах
«Параллель»/«Буква» (тех же, что и для добавления) и спрашивает
подтверждение «Изменить класс «X» на «Y»?».
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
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
from scheduly.services import references
from scheduly.services.errors import SchedulyError

_ID_ROLE = Qt.ItemDataRole.UserRole


class ClassesTab(QWidget):
    def __init__(self, db: Database, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._db = db

        self._table = QTableWidget(0, 1)
        self._table.setHorizontalHeaderLabels(["Класс"])
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.cellDoubleClicked.connect(self._on_row_double_clicked)

        self._grade_combo = QComboBox()
        self._letter_combo = QComboBox()

        add_button = QPushButton("Добавить")
        add_button.clicked.connect(self._on_add_clicked)
        delete_button = QPushButton("Удалить")
        delete_button.clicked.connect(self._on_delete_clicked)

        class_form_row = QHBoxLayout()
        class_form_row.addWidget(self._grade_combo)
        class_form_row.addWidget(self._letter_combo)
        class_form_row.addWidget(add_button)
        class_form_row.addWidget(delete_button)

        self._new_letter_edit = QLineEdit()
        self._new_letter_edit.setPlaceholderText("Новая буква (А-Я)")
        self._new_letter_edit.setMaxLength(1)
        self._new_letter_edit.returnPressed.connect(self._on_add_letter_clicked)
        add_letter_button = QPushButton("Добавить букву")
        add_letter_button.clicked.connect(self._on_add_letter_clicked)

        letter_form_row = QHBoxLayout()
        letter_form_row.addWidget(self._new_letter_edit)
        letter_form_row.addWidget(add_letter_button)
        letter_form_row.addStretch()

        layout = QVBoxLayout(self)
        layout.addWidget(self._table)
        layout.addLayout(class_form_row)
        layout.addLayout(letter_form_row)

        self.reload()

    def reload(self) -> None:
        self._reload_combos()
        classes = references.list_classes(self._db)
        self._table.setRowCount(len(classes))
        for row, school_class in enumerate(classes):
            item = QTableWidgetItem(school_class["class_name"])
            item.setData(_ID_ROLE, school_class["id"])
            self._table.setItem(row, 0, item)

    def _reload_combos(self) -> None:
        current_grade = self._grade_combo.currentData()
        current_letter = self._letter_combo.currentData()

        self._grade_combo.clear()
        for grade_level in references.list_grade_levels(self._db):
            self._grade_combo.addItem(str(grade_level.grade), grade_level.id)
        if current_grade is not None:
            index = self._grade_combo.findData(current_grade)
            if index >= 0:
                self._grade_combo.setCurrentIndex(index)

        self._letter_combo.clear()
        for class_letter in references.list_class_letters(self._db):
            self._letter_combo.addItem(class_letter.letter, class_letter.id)
        if current_letter is not None:
            index = self._letter_combo.findData(current_letter)
            if index >= 0:
                self._letter_combo.setCurrentIndex(index)

    def _on_add_clicked(self) -> None:
        grade_level_id = self._grade_combo.currentData()
        letter_id = self._letter_combo.currentData()
        if grade_level_id is None or letter_id is None:
            return

        try:
            references.add_class(self._db, grade_level_id=grade_level_id, letter_id=letter_id)
        except SchedulyError as exc:
            QMessageBox.warning(self, "Внимание", str(exc))
            return

        self.reload()

    def _on_add_letter_clicked(self) -> None:
        letter = self._new_letter_edit.text()
        try:
            references.add_class_letter(self._db, letter)
        except SchedulyError as exc:
            QMessageBox.warning(self, "Внимание", str(exc))
            return

        self._new_letter_edit.clear()
        self.reload()
        QMessageBox.information(self, "Готово", f"Буква «{letter.strip().upper()}» добавлена.")

    def _on_delete_clicked(self) -> None:
        class_id = self._selected_class_id()
        if class_id is None:
            return

        confirm = QMessageBox.question(self, "Подтверждение", "Удалить выбранную запись?")
        if confirm != QMessageBox.StandardButton.Yes:
            return

        try:
            references.delete_class(self._db, class_id)
        except SchedulyError as exc:
            QMessageBox.warning(self, "Внимание", str(exc))
            return

        self.reload()

    def _on_row_double_clicked(self, row: int, _column: int) -> None:
        class_id = self._table.item(row, 0).data(_ID_ROLE)
        old_name = self._table.item(row, 0).text()

        grade_level_id = self._grade_combo.currentData()
        letter_id = self._letter_combo.currentData()
        if grade_level_id is None or letter_id is None:
            QMessageBox.information(self, "Внимание", "Выберите новую параллель и букву в полях выше.")
            return

        new_name = f"{self._grade_combo.currentText()}{self._letter_combo.currentText()}"
        confirm = QMessageBox.question(
            self, "Подтверждение", f"Изменить класс «{old_name}» на «{new_name}»?"
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return

        try:
            references.update_class(self._db, class_id, grade_level_id=grade_level_id, letter_id=letter_id)
        except SchedulyError as exc:
            QMessageBox.warning(self, "Внимание", str(exc))
            return

        self.reload()

    def _selected_class_id(self) -> int | None:
        row = self._table.currentRow()
        if row < 0:
            return None
        return self._table.item(row, 0).data(_ID_ROLE)
