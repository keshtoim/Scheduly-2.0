"""Вкладка «Расписание» (просмотр одного класса): перенос
BuildSingleClassView из ViewScheduleControl.cs, с фильтрами по дню и
учителю.

Режим «Все классы», фильтр по ступени/чётности и поиск — следующими
коммитами поверх этого же грида и делегата.
"""

from __future__ import annotations

from collections import defaultdict

from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from scheduly.db.connection import Database
from scheduly.services import references, schedule
from scheduly.ui.widgets.schedule_cell_delegate import (
    ENTRIES_ROLE,
    ScheduleCellDelegate,
    ScheduleCellEntry,
)

_DAY_NAMES = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница"]
_LESSON_COUNT = 8


class ScheduleViewTab(QWidget):
    def __init__(self, db: Database, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._db = db

        self._class_combo = QComboBox()
        self._class_combo.currentIndexChanged.connect(self._rebuild_grid)

        self._day_combo = QComboBox()
        self._day_combo.addItem("Все дни", None)
        for i, name in enumerate(_DAY_NAMES, start=1):
            self._day_combo.addItem(name, i)
        self._day_combo.currentIndexChanged.connect(self._rebuild_grid)

        self._teacher_combo = QComboBox()
        self._teacher_combo.currentIndexChanged.connect(self._rebuild_grid)

        filters_row = QHBoxLayout()
        filters_row.addWidget(QLabel("Класс:"))
        filters_row.addWidget(self._class_combo)
        filters_row.addWidget(QLabel("День:"))
        filters_row.addWidget(self._day_combo)
        filters_row.addWidget(QLabel("Учитель:"))
        filters_row.addWidget(self._teacher_combo)
        filters_row.addStretch()

        self._table = QTableWidget(_LESSON_COUNT, len(_DAY_NAMES))
        self._table.setHorizontalHeaderLabels(_DAY_NAMES)
        self._table.setVerticalHeaderLabels([str(n) for n in range(1, _LESSON_COUNT + 1)])
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table.setItemDelegate(ScheduleCellDelegate())
        for row in range(_LESSON_COUNT):
            self._table.setRowHeight(row, 64)

        layout = QVBoxLayout(self)
        layout.addLayout(filters_row)
        layout.addWidget(self._table)

        self.reload()

    def reload(self) -> None:
        self._reload_classes()
        self._reload_teachers()
        self._rebuild_grid()

    def _reload_classes(self) -> None:
        current_id = self._class_combo.currentData()
        self._class_combo.blockSignals(True)
        self._class_combo.clear()
        for row in references.list_classes(self._db):
            self._class_combo.addItem(row["class_name"], row["id"])
        if current_id is not None:
            index = self._class_combo.findData(current_id)
            if index >= 0:
                self._class_combo.setCurrentIndex(index)
        self._class_combo.blockSignals(False)

    def _reload_teachers(self) -> None:
        current_id = self._teacher_combo.currentData()
        self._teacher_combo.blockSignals(True)
        self._teacher_combo.clear()
        self._teacher_combo.addItem("Все учителя", None)
        for teacher in references.list_teachers(self._db):
            self._teacher_combo.addItem(teacher.full_name, teacher.id)
        if current_id is not None:
            index = self._teacher_combo.findData(current_id)
            if index >= 0:
                self._teacher_combo.setCurrentIndex(index)
        self._teacher_combo.blockSignals(False)

    def _rebuild_grid(self) -> None:
        self._table.clearContents()
        class_id = self._class_combo.currentData()
        if class_id is None:
            return

        day_filter = self._day_combo.currentData()
        teacher_filter = self._teacher_combo.currentData()

        rows = schedule.get_class_schedule(self._db, class_id)
        conflict_slots = {
            (c["day_of_week_id"], c["lesson_number"])
            for c in schedule.get_class_conflicts(self._db, class_id)
        }

        slots: dict[tuple[int, int], list[ScheduleCellEntry]] = defaultdict(list)
        for lesson in rows:
            if day_filter is not None and lesson["day_of_week_id"] != day_filter:
                continue
            if teacher_filter is not None and lesson["teacher_id"] != teacher_filter:
                continue
            key = (lesson["day_of_week_id"], lesson["lesson_number"])
            slots[key].append(
                ScheduleCellEntry(
                    text=_format_lesson(lesson),
                    week_parity=lesson["week_parity"],
                    is_conflict=key in conflict_slots,
                )
            )

        for (day_id, lesson_number), entries in slots.items():
            item = QTableWidgetItem()
            item.setData(ENTRIES_ROLE, entries)
            self._table.setItem(lesson_number - 1, day_id - 1, item)


def _format_lesson(lesson) -> str:
    prefix = f"{lesson['week_parity_label']}{lesson['subgroup_label']}".strip()
    subject_line = f"{prefix} {lesson['subject_name']}" if prefix else lesson["subject_name"]
    return f"{subject_line}\n{lesson['teacher_full_name']}\nКаб. {lesson['classroom_number']}"
