"""Диалог массового заполнения нагрузки: перенос BulkWorkloadForm.cs.

Параллель — первый выбор: она одновременно фильтрует список предметов
(client-side, как и SetSubjectsDataSource) и автоматически отмечает все
классы этой параллели в списке. Пользователь может доотметить/снять
классы вручную перед добавлением.

При добавлении по каждому отмеченному классу вызывается обычный
add_workload (та же процедура, что и в одиночном вводе): дубликаты
(SchedulyError с «существует» в тексте) считаются и пропускаются, а
любая другая ошибка останавливает цикл и показывается как есть — то же
поведение, что и в оригинале.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from scheduly.db.connection import Database
from scheduly.models import Subgroup
from scheduly.services import references, workload
from scheduly.services.errors import SchedulyError

_DEFAULT_HOURS = 2
_ALL_GRADES = "Все"


class BulkWorkloadDialog(QDialog):
    def __init__(self, db: Database, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._db = db
        self._classes: list = []
        self._subjects_all: list = []

        self.setWindowTitle("Массовое заполнение нагрузки")
        self.setMinimumWidth(420)

        self._grade_combo = QComboBox()
        self._grade_combo.addItem(_ALL_GRADES)
        for grade in range(1, 12):
            self._grade_combo.addItem(str(grade))
        self._grade_combo.currentIndexChanged.connect(self._on_grade_changed)

        self._subject_combo = QComboBox()
        self._teacher_combo = QComboBox()

        self._hours_spin = QSpinBox()
        self._hours_spin.setRange(0, 40)
        self._hours_spin.setValue(_DEFAULT_HOURS)

        self._subgroup_combo = QComboBox()
        self._subgroup_combo.addItems(["Весь класс", "Подгруппа 1", "Подгруппа 2"])

        form = QFormLayout()
        form.addRow("Параллель:", self._grade_combo)
        form.addRow("Предмет:", self._subject_combo)
        form.addRow("Учитель:", self._teacher_combo)
        form.addRow("Часов/нед:", self._hours_spin)
        form.addRow("Подгруппа:", self._subgroup_combo)

        self._class_list = QListWidget()

        select_all_button = QPushButton("Выбрать все")
        select_all_button.clicked.connect(lambda: self._set_all_checked(True))
        clear_all_button = QPushButton("Снять всё")
        clear_all_button.clicked.connect(lambda: self._set_all_checked(False))

        classes_buttons_row = QHBoxLayout()
        classes_buttons_row.addWidget(select_all_button)
        classes_buttons_row.addWidget(clear_all_button)
        classes_buttons_row.addStretch()

        self._status_label = QLabel()

        add_button = QPushButton("Добавить")
        add_button.clicked.connect(self._on_add_clicked)
        close_button = QPushButton("Закрыть")
        close_button.clicked.connect(self.accept)

        buttons_row = QHBoxLayout()
        buttons_row.addWidget(self._status_label)
        buttons_row.addStretch()
        buttons_row.addWidget(add_button)
        buttons_row.addWidget(close_button)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(QLabel("Классы:"))
        layout.addLayout(classes_buttons_row)
        layout.addWidget(self._class_list)
        layout.addLayout(buttons_row)

        self._load_data()

    def _load_data(self) -> None:
        self._teacher_combo.clear()
        for teacher in references.list_teachers(self._db):
            self._teacher_combo.addItem(teacher.full_name, teacher.id)

        self._subjects_all = references.list_subjects_by_grade(self._db)
        self._set_subject_combo(self._subjects_all)

        self._classes = references.list_classes(self._db)
        self._class_list.clear()
        for class_row in self._classes:
            item = QListWidgetItem(class_row["class_name"])
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Unchecked)
            self._class_list.addItem(item)

    def _set_subject_combo(self, rows: list) -> None:
        self._subject_combo.clear()
        for row in rows:
            self._subject_combo.addItem(f"{row['subject_name']} (сл.{row['difficulty']})", row["id"])

    def _on_grade_changed(self, index: int) -> None:
        if index <= 0:
            self._set_subject_combo(self._subjects_all)
            return

        grade = index  # индекс 1..11 соответствует параллели 1..11
        filtered = [row for row in self._subjects_all if row["grade"] == grade]
        self._set_subject_combo(filtered)

        for i, class_row in enumerate(self._classes):
            self._class_list.item(i).setCheckState(
                Qt.CheckState.Checked if class_row["grade"] == grade else Qt.CheckState.Unchecked
            )

    def _set_all_checked(self, checked: bool) -> None:
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for i in range(self._class_list.count()):
            self._class_list.item(i).setCheckState(state)

    def _checked_class_ids(self) -> list[int]:
        return [
            self._classes[i]["id"]
            for i in range(self._class_list.count())
            if self._class_list.item(i).checkState() == Qt.CheckState.Checked
        ]

    def _set_status(self, text: str, color: str) -> None:
        self._status_label.setText(text)
        self._status_label.setStyleSheet(f"color: {color};")

    def _on_add_clicked(self) -> None:
        self._set_status("", "gray")

        teacher_id = self._teacher_combo.currentData()
        subject_by_grade_id = self._subject_combo.currentData()
        if teacher_id is None or subject_by_grade_id is None:
            self._set_status("Выберите учителя и предмет.", "crimson")
            return

        hours = self._hours_spin.value()
        if hours <= 0:
            self._set_status("Укажите часов в неделю (целое > 0).", "crimson")
            return

        class_ids = self._checked_class_ids()
        if not class_ids:
            self._set_status("Отметьте хотя бы один класс.", "crimson")
            return

        subgroup_index = self._subgroup_combo.currentIndex()
        subgroup = Subgroup(subgroup_index) if subgroup_index > 0 else None

        added = 0
        skipped = 0
        for class_id in class_ids:
            try:
                workload.add_workload(
                    self._db,
                    teacher_id=teacher_id,
                    class_id=class_id,
                    subject_by_grade_id=subject_by_grade_id,
                    hours_per_week=hours,
                    subgroup=subgroup,
                )
                added += 1
            except SchedulyError as exc:
                if "существует" in str(exc):
                    skipped += 1
                else:
                    QMessageBox.critical(self, "Ошибка", str(exc))
                    break

        message = f"Добавлено: {added}."
        if skipped > 0:
            message += f" Пропущено (дубли): {skipped}."
        self._set_status(message, "seagreen" if added > 0 else "crimson")
