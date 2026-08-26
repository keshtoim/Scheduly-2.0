"""Вкладка «Нагрузка»: перенос WorkloadControl.cs.

Быстрый ввод одной записи: выбор класса автоматически фильтрует список
предметов по параллели (авто-фильтр), выбор предмета подставляет чаще
всего используемого для него учителя (авто-подстановка) — обе логики
переносят SetSubjectsDataSource/comboSubject_SelectedIndexChanged. После
добавления поля не сбрасываются (кроме фокуса на предмет) — можно сразу
вводить следующую запись, меняя только предмет.

Массовое заполнение (BulkWorkloadForm) и импорт из Excel
(ImportWorkloadForm) — отдельными кнопками в следующих ветках, когда
появятся сами диалоги.
"""

from __future__ import annotations

import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from scheduly.db.connection import Database
from scheduly.models import Subgroup
from scheduly.services import references, workload
from scheduly.services.errors import SchedulyError
from scheduly.ui.theme import Theme, current_theme

_COLUMNS = ["Класс", "Предмет", "Учитель", "Группа", "Часов/нед", "Поставлено уроков"]
_ID_ROLE = Qt.ItemDataRole.UserRole
_DEFAULT_HOURS = 2

# Gold/чёрный держат контраст на любом фоне — не завязаны на тему.
# А вот приглушённый текст несовпадений — LightGray (180,180,180) на
# белом фоне светлой темы был бы почти невидим, нужен темнее.
_SEARCH_MATCH_BG = QColor(255, 215, 0)  # Gold
_SEARCH_MATCH_FG = QColor(0, 0, 0)
_SEARCH_DIM_FG = {
    Theme.LIGHT: QColor(160, 160, 160),
    Theme.DARK: QColor(180, 180, 180),
}
_CLEAR_BRUSH = QBrush()


class WorkloadTab(QWidget):
    def __init__(self, db: Database, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._db = db
        self._classes: list[sqlite3.Row] = []
        self._subjects_all: list[sqlite3.Row] = []

        self._search_edit = QLineEdit()
        self._search_edit.setPlaceholderText("Поиск...")
        self._search_edit.textChanged.connect(self._on_search_changed)
        self._search_hint = QLabel()

        bulk_button = QPushButton("Массовое заполнение")
        bulk_button.clicked.connect(self._on_bulk_fill_clicked)

        import_button = QPushButton("Импорт из Excel")
        import_button.clicked.connect(self._on_import_clicked)

        search_row = QHBoxLayout()
        search_row.addWidget(self._search_edit)
        search_row.addWidget(self._search_hint)
        search_row.addStretch()
        search_row.addWidget(bulk_button)
        search_row.addWidget(import_button)

        self._table = QTableWidget(0, len(_COLUMNS))
        self._table.setHorizontalHeaderLabels(_COLUMNS)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.cellDoubleClicked.connect(self._on_row_double_clicked)

        self._class_combo = QComboBox()
        self._class_combo.currentIndexChanged.connect(self._on_class_changed)

        self._subject_combo = QComboBox()
        self._subject_combo.currentIndexChanged.connect(self._on_subject_changed)

        self._teacher_combo = QComboBox()

        self._hours_spin = QSpinBox()
        self._hours_spin.setRange(0, 40)
        self._hours_spin.setValue(_DEFAULT_HOURS)
        self._hours_spin.setPrefix("Часов/нед: ")
        self._hours_spin.lineEdit().returnPressed.connect(self._on_add_clicked)

        self._subgroup_combo = QComboBox()
        self._subgroup_combo.addItems(["Весь класс", "Подгруппа 1", "Подгруппа 2"])

        add_button = QPushButton("Добавить")
        add_button.clicked.connect(self._on_add_clicked)
        delete_button = QPushButton("Удалить")
        delete_button.clicked.connect(self._on_delete_clicked)

        form_row = QHBoxLayout()
        form_row.addWidget(self._class_combo)
        form_row.addWidget(self._subject_combo)
        form_row.addWidget(self._teacher_combo)
        form_row.addWidget(self._hours_spin)
        form_row.addWidget(self._subgroup_combo)
        form_row.addWidget(add_button)
        form_row.addWidget(delete_button)

        layout = QVBoxLayout(self)
        layout.addLayout(search_row)
        layout.addWidget(self._table)
        layout.addLayout(form_row)

        self._load_combos()
        self.reload()

    def reload(self) -> None:
        """Обновляет только таблицу — перенос LoadWorkloadGrid.

        Справочники (классы/предметы/учителя) загружаются один раз при
        создании вкладки, как и LoadCombos в оригинале (вызывается лишь
        из LoadData(), а не после каждого добавления/удаления)."""
        rows = workload.list_workload(self._db)
        self._table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            self._set_row(row_index, row)
        self._apply_search_highlight()

    def _set_row(self, row_index: int, row: sqlite3.Row) -> None:
        values = [
            row["class_name"],
            row["subject_name"],
            row["teacher_full_name"],
            row["subgroup_label"],
            str(row["hours_per_week"]),
            str(row["lessons_placed"]),
        ]
        for col, value in enumerate(values):
            item = QTableWidgetItem(value)
            if col == 0:
                item.setData(_ID_ROLE, row["workload_id"])
            self._table.setItem(row_index, col, item)

    def _load_combos(self) -> None:
        self._classes = references.list_classes(self._db)
        self._class_combo.blockSignals(True)
        self._class_combo.clear()
        for class_row in self._classes:
            self._class_combo.addItem(class_row["class_name"], class_row["id"])
        self._class_combo.blockSignals(False)

        self._subjects_all = references.list_subjects_by_grade(self._db)
        self._set_subject_combo(self._subjects_all, show_grade=True)

        self._teacher_combo.blockSignals(True)
        self._teacher_combo.clear()
        for teacher in references.list_teachers(self._db):
            self._teacher_combo.addItem(teacher.full_name, teacher.id)
        self._teacher_combo.blockSignals(False)

        self._subgroup_combo.setCurrentIndex(0)

    def _set_subject_combo(self, rows: list[sqlite3.Row], *, show_grade: bool) -> None:
        current = self._subject_combo.currentData()
        self._subject_combo.blockSignals(True)
        self._subject_combo.clear()
        for row in rows:
            self._subject_combo.addItem(_subject_label(row, show_grade=show_grade), row["id"])
        self._subject_combo.blockSignals(False)
        if current is not None:
            index = self._subject_combo.findData(current)
            if index >= 0:
                self._subject_combo.setCurrentIndex(index)

    def _on_class_changed(self, _index: int) -> None:
        if not self._subjects_all:
            return
        class_id = self._class_combo.currentData()
        if class_id is None:
            self._set_subject_combo(self._subjects_all, show_grade=True)
            return

        grade = next((c["grade"] for c in self._classes if c["id"] == class_id), None)
        if grade is None:
            return

        filtered = [row for row in self._subjects_all if row["grade"] == grade]
        if filtered:
            self._set_subject_combo(filtered, show_grade=False)
        else:
            self._set_subject_combo(self._subjects_all, show_grade=True)

    def _on_subject_changed(self, _index: int) -> None:
        subject_by_grade_id = self._subject_combo.currentData()
        if subject_by_grade_id is None:
            return
        suggested_teacher_id = workload.suggest_teacher_for_subject(self._db, subject_by_grade_id)
        if suggested_teacher_id is None:
            return
        index = self._teacher_combo.findData(suggested_teacher_id)
        if index >= 0:
            self._teacher_combo.setCurrentIndex(index)

    def _on_add_clicked(self) -> None:
        class_id = self._class_combo.currentData()
        subject_by_grade_id = self._subject_combo.currentData()
        teacher_id = self._teacher_combo.currentData()
        if class_id is None or subject_by_grade_id is None or teacher_id is None:
            QMessageBox.warning(self, "Внимание", "Заполните все поля.")
            return

        hours = self._hours_spin.value()
        if hours <= 0:
            QMessageBox.warning(self, "Внимание", "Укажите корректное количество часов.")
            return

        subgroup_index = self._subgroup_combo.currentIndex()
        subgroup = Subgroup(subgroup_index) if subgroup_index > 0 else None

        try:
            workload.add_workload(
                self._db,
                teacher_id=teacher_id,
                class_id=class_id,
                subject_by_grade_id=subject_by_grade_id,
                hours_per_week=hours,
                subgroup=subgroup,
            )
        except SchedulyError as exc:
            QMessageBox.warning(self, "Внимание", str(exc))
            return

        self.reload()
        self._subject_combo.setFocus()

    def _on_delete_clicked(self) -> None:
        workload_id = self._selected_workload_id()
        if workload_id is None:
            return

        confirm = QMessageBox.question(
            self,
            "Подтверждение",
            "Удалить запись о нагрузке?\nСвязанные уроки в расписании тоже будут удалены.",
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return

        workload.delete_workload(self._db, workload_id)
        self.reload()

    def _on_bulk_fill_clicked(self) -> None:
        from scheduly.ui.dialogs.bulk_workload_dialog import BulkWorkloadDialog

        dialog = BulkWorkloadDialog(self._db, parent=self)
        dialog.exec()
        # Перезагружаем таблицу независимо от того, как закрылся диалог —
        # как и оригинал (buttonBulk_Click вызывает LoadWorkloadGrid()
        # сразу после ShowDialog(), не глядя на DialogResult).
        self.reload()

    def _on_import_clicked(self) -> None:
        from scheduly.ui.dialogs.import_workload_dialog import ImportWorkloadDialog

        dialog = ImportWorkloadDialog(self._db, parent=self)
        # В отличие от массового заполнения, здесь перезагружаем таблицу
        # только если диалог закрылся Accepted (то есть реально что-то
        # импортировано) — как и оригинал (LoadWorkloadGrid() вызывается
        # только при ShowDialog() == DialogResult.OK).
        if dialog.exec() == dialog.DialogCode.Accepted:
            self.reload()

    def _on_row_double_clicked(self, row: int, _column: int) -> None:
        workload_id = self._table.item(row, 0).data(_ID_ROLE)
        details = workload.get_workload_details(self._db, workload_id)
        if details is None:
            return

        class_index = self._class_combo.findData(details["class_id"])
        if class_index >= 0:
            self._class_combo.setCurrentIndex(class_index)

        subject_index = self._subject_combo.findData(details["subject_by_grade_id"])
        if subject_index >= 0:
            self._subject_combo.setCurrentIndex(subject_index)

        teacher_index = self._teacher_combo.findData(details["teacher_id"])
        if teacher_index >= 0:
            self._teacher_combo.setCurrentIndex(teacher_index)

        self._hours_spin.setValue(details["hours_per_week"] or 0)
        subgroup = details["subgroup"]
        self._subgroup_combo.setCurrentIndex(subgroup if subgroup is not None else 0)
        self._subject_combo.setFocus()

    def _selected_workload_id(self) -> int | None:
        row = self._table.currentRow()
        if row < 0:
            return None
        return self._table.item(row, 0).data(_ID_ROLE)

    def _on_search_changed(self, _text: str) -> None:
        self._apply_search_highlight()

    def _apply_search_highlight(self) -> None:
        query = self._search_edit.text().strip().lower()
        found = 0
        dim_fg = _SEARCH_DIM_FG[current_theme()]

        for row in range(self._table.rowCount()):
            match = bool(query) and any(
                query in (self._table.item(row, col).text() or "").lower()
                for col in range(self._table.columnCount())
            )
            if match:
                found += 1
            for col in range(self._table.columnCount()):
                item = self._table.item(row, col)
                if not query:
                    item.setBackground(_CLEAR_BRUSH)
                    item.setForeground(_CLEAR_BRUSH)
                elif match:
                    item.setBackground(_SEARCH_MATCH_BG)
                    item.setForeground(_SEARCH_MATCH_FG)
                else:
                    item.setBackground(_CLEAR_BRUSH)
                    item.setForeground(dim_fg)

        if not query:
            self._search_hint.setText("")
        else:
            self._search_hint.setText(f"Найдено: {found}" if found > 0 else "Не найдено")
            self._search_hint.setStyleSheet(f"color: {'seagreen' if found > 0 else 'crimson'};")


def _subject_label(row: sqlite3.Row, *, show_grade: bool) -> str:
    if show_grade:
        return f"{row['subject_name']} [{row['grade']} кл.] (сл.{row['difficulty']})"
    return f"{row['subject_name']} (сл.{row['difficulty']})"
