"""Вкладка «Предметы / Параллели» справочников: перенос
соответствующей части ReferencesControl.cs (SubjectByParallel).

Отличие от оригинала — сознательное улучшение, а не точная копия: в
ReferencesControl.cs двойной клик по строке лишь подставлял значения
в форму добавления (gridSubjPar_CellDoubleClick), и повторное
нажатие «Добавить» создавало НОВУЮ запись с тем же предметом и
параллелью — то есть настоящего редактирования не было вовсе. Здесь
двойной клик открывает QuickEditSubjectByGradeDialog и правит запись
на месте; форма добавления используется только для новых привязок и
отклоняет дубликат (see services.references.add_subject_by_grade).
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

_COLUMNS = ["Параллель", "Предмет", "Сложность"]
_ID_ROLE = Qt.ItemDataRole.UserRole


class SubjectByGradeTab(QWidget):
    def __init__(self, db: Database, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._db = db

        self._table = QTableWidget(0, len(_COLUMNS))
        self._table.setHorizontalHeaderLabels(_COLUMNS)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.cellDoubleClicked.connect(self._on_row_double_clicked)

        self._grade_combo = QComboBox()
        self._subject_combo = QComboBox()

        self._difficulty_spin = QSpinBox()
        self._difficulty_spin.setRange(0, 13)
        self._difficulty_spin.setPrefix("Сложность: ")
        self._difficulty_spin.lineEdit().returnPressed.connect(self._on_add_clicked)

        add_button = QPushButton("Добавить")
        add_button.clicked.connect(self._on_add_clicked)
        delete_button = QPushButton("Удалить")
        delete_button.clicked.connect(self._on_delete_clicked)

        form_row = QHBoxLayout()
        form_row.addWidget(self._grade_combo)
        form_row.addWidget(self._subject_combo)
        form_row.addWidget(self._difficulty_spin)
        form_row.addWidget(add_button)
        form_row.addWidget(delete_button)

        layout = QVBoxLayout(self)
        layout.addWidget(self._table)
        layout.addLayout(form_row)

        self.reload()

    def reload(self) -> None:
        self._reload_combos()
        links = references.list_subjects_by_grade(self._db)
        self._table.setRowCount(len(links))
        for row, link in enumerate(links):
            values = [str(link["grade"]), link["subject_name"], str(link["difficulty"])]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col == 0:
                    item.setData(_ID_ROLE, link["id"])
                self._table.setItem(row, col, item)

    def _reload_combos(self) -> None:
        current_grade = self._grade_combo.currentData()
        current_subject = self._subject_combo.currentData()

        self._grade_combo.clear()
        for grade_level in references.list_grade_levels(self._db):
            self._grade_combo.addItem(str(grade_level.grade), grade_level.id)
        if current_grade is not None:
            index = self._grade_combo.findData(current_grade)
            if index >= 0:
                self._grade_combo.setCurrentIndex(index)

        self._subject_combo.clear()
        for subject in references.list_subjects(self._db):
            self._subject_combo.addItem(subject.name, subject.id)
        if current_subject is not None:
            index = self._subject_combo.findData(current_subject)
            if index >= 0:
                self._subject_combo.setCurrentIndex(index)

    def _on_add_clicked(self) -> None:
        grade_level_id = self._grade_combo.currentData()
        subject_id = self._subject_combo.currentData()
        if grade_level_id is None or subject_id is None:
            return

        try:
            references.add_subject_by_grade(
                self._db,
                grade_level_id=grade_level_id,
                subject_id=subject_id,
                difficulty_value=self._difficulty_spin.value(),
            )
        except SchedulyError as exc:
            QMessageBox.warning(self, "Внимание", str(exc))
            return

        self._difficulty_spin.setValue(0)
        self.reload()

    def _on_delete_clicked(self) -> None:
        link_id = self._selected_link_id()
        if link_id is None:
            return

        confirm = QMessageBox.question(self, "Подтверждение", "Удалить выбранную запись?")
        if confirm != QMessageBox.StandardButton.Yes:
            return

        try:
            references.delete_subject_by_grade(self._db, link_id)
        except SchedulyError as exc:
            QMessageBox.warning(self, "Внимание", str(exc))
            return

        self.reload()

    def _on_row_double_clicked(self, row: int, _column: int) -> None:
        link_id = self._table.item(row, 0).data(_ID_ROLE)
        link_row = self._db.query_one("SELECT * FROM subjects_by_grade WHERE id = ?", (link_id,))

        from scheduly.ui.dialogs.quick_edit_subject_by_grade_dialog import QuickEditSubjectByGradeDialog

        dialog = QuickEditSubjectByGradeDialog(
            references.list_grade_levels(self._db),
            references.list_subjects(self._db),
            grade_level_id=link_row["grade_level_id"],
            subject_id=link_row["subject_id"],
            difficulty_value=int(self._table.item(row, 2).text()),
            parent=self,
        )
        if dialog.exec() != QuickEditSubjectByGradeDialog.DialogCode.Accepted:
            return

        try:
            references.update_subject_by_grade(
                self._db,
                link_id,
                grade_level_id=dialog.grade_level_id,
                subject_id=dialog.subject_id,
                difficulty_value=dialog.difficulty_value,
            )
        except SchedulyError as exc:
            QMessageBox.warning(self, "Внимание", str(exc))
            return

        self.reload()

    def _selected_link_id(self) -> int | None:
        row = self._table.currentRow()
        if row < 0:
            return None
        return self._table.item(row, 0).data(_ID_ROLE)
