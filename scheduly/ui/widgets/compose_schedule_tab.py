"""Вкладка «Составление» (сетка класса): перенос BuildScheduleGrid /
FillGridFromDb из ComposeScheduleControl.cs.

Список классов слева, сетка 8 уроков × 5 дней справа + строка
суммарной сложности дня по СанПиН, переключатель чётности недели
(обе/нечётная/чётная). Клик по пустой ячейке или по слоту с одним
уроком открывает CellEditDialog; слоты с несколькими уроками
(подгруппы/чётность) и диалог выбора при конфликте — следующим
коммитом поверх этой же сетки.
"""

from __future__ import annotations

from collections import defaultdict

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from scheduly.db.connection import Database
from scheduly.models import WeekParity
from scheduly.services import references, schedule
from scheduly.ui.widgets.schedule_cell_delegate import (
    ENTRIES_ROLE,
    ScheduleCellDelegate,
    ScheduleCellEntry,
)

_DAY_NAMES = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница"]
_LESSON_COUNT = 8
_DIFF_ROW = _LESSON_COUNT  # последняя строка таблицы — сумма сложности дня

_EMPTY_FG = QColor(120, 120, 120)
_DIFF_EASY = (QColor(35, 60, 35), QColor(120, 200, 120))
_DIFF_MEDIUM = (QColor(70, 65, 25), QColor(220, 200, 90))
_DIFF_HARD = (QColor(75, 40, 20), QColor(230, 140, 80))
_DIFF_EMPTY = (QColor(40, 40, 40), QColor(130, 130, 130))


class ComposeScheduleTab(QWidget):
    def __init__(self, db: Database, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._db = db
        self._week_view = WeekParity.EVERY

        self._class_list = QListWidget()
        self._class_list.setMaximumWidth(160)
        self._class_list.currentRowChanged.connect(self._on_class_changed)

        self._radio_every = QRadioButton("Обе недели")
        self._radio_odd = QRadioButton("Нечётная")
        self._radio_even = QRadioButton("Чётная")
        self._radio_every.setChecked(True)
        week_group = QButtonGroup(self)
        for button in (self._radio_every, self._radio_odd, self._radio_even):
            week_group.addButton(button)
        week_group.buttonToggled.connect(self._on_week_view_changed)

        week_row = QHBoxLayout()
        week_row.addWidget(QLabel("Неделя:"))
        week_row.addWidget(self._radio_every)
        week_row.addWidget(self._radio_odd)
        week_row.addWidget(self._radio_even)
        week_row.addStretch()

        self._table = QTableWidget(_LESSON_COUNT + 1, len(_DAY_NAMES))
        self._table.setHorizontalHeaderLabels(_DAY_NAMES)
        self._table.setVerticalHeaderLabels([str(n) for n in range(1, _LESSON_COUNT + 1)] + ["Сл."])
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table.setItemDelegate(ScheduleCellDelegate())
        self._table.cellClicked.connect(self._on_cell_clicked)
        for row in range(_LESSON_COUNT):
            self._table.setRowHeight(row, 64)
        self._table.setRowHeight(_DIFF_ROW, 28)

        self._slot_lessons: dict[tuple[int, int], list] = {}

        right_column = QVBoxLayout()
        right_column.addLayout(week_row)
        right_column.addWidget(self._table)

        layout = QHBoxLayout(self)
        layout.addWidget(self._class_list)
        layout.addLayout(right_column)

        self.reload()

    def reload(self) -> None:
        self._reload_classes()
        self._rebuild_grid()

    def _reload_classes(self) -> None:
        current_id = self._current_class_id()
        self._class_list.blockSignals(True)
        self._class_list.clear()
        for row in references.list_classes(self._db):
            list_item = QListWidgetItem(row["class_name"])
            list_item.setData(Qt.ItemDataRole.UserRole, row["id"])
            self._class_list.addItem(list_item)
        if current_id is not None:
            for i in range(self._class_list.count()):
                if self._class_list.item(i).data(Qt.ItemDataRole.UserRole) == current_id:
                    self._class_list.setCurrentRow(i)
                    break
            else:
                if self._class_list.count() > 0:
                    self._class_list.setCurrentRow(0)
        elif self._class_list.count() > 0:
            self._class_list.setCurrentRow(0)
        self._class_list.blockSignals(False)

    def _current_class_id(self) -> int | None:
        item = self._class_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else None

    def _on_class_changed(self, _row: int) -> None:
        self._rebuild_grid()

    def _on_week_view_changed(self) -> None:
        if self._radio_odd.isChecked():
            self._week_view = WeekParity.ODD
        elif self._radio_even.isChecked():
            self._week_view = WeekParity.EVEN
        else:
            self._week_view = WeekParity.EVERY
        self._rebuild_grid()

    def _rebuild_grid(self) -> None:
        self._table.clearContents()
        self._slot_lessons = {}
        class_id = self._current_class_id()
        if class_id is None:
            self._clear_empty_slots()
            return

        rows = schedule.get_class_schedule(self._db, class_id)
        if self._week_view is not WeekParity.EVERY:
            rows = [r for r in rows if r["week_parity"] in (0, int(self._week_view))]

        conflict_slots = {
            (c["day_of_week_id"], c["lesson_number"])
            for c in schedule.get_class_conflicts(self._db, class_id)
        }

        slots: dict[tuple[int, int], list[ScheduleCellEntry]] = defaultdict(list)
        self._slot_lessons = defaultdict(list)
        for lesson in rows:
            key = (lesson["day_of_week_id"], lesson["lesson_number"])
            self._slot_lessons[key].append(lesson)
            slots[key].append(
                ScheduleCellEntry(
                    text=_format_lesson(lesson, self._week_view),
                    week_parity=lesson["week_parity"],
                    is_conflict=key in conflict_slots,
                )
            )

        difficulty_by_day: dict[int, int] = defaultdict(int)
        for lesson in rows:
            difficulty_by_day[lesson["day_of_week_id"]] += lesson["difficulty"]

        self._fill_empty_slots(slots)
        for (day_id, lesson_number), entries in slots.items():
            item = QTableWidgetItem()
            item.setData(ENTRIES_ROLE, entries)
            self._table.setItem(lesson_number - 1, day_id - 1, item)

        self._fill_difficulty_row(difficulty_by_day)

    def _fill_empty_slots(self, slots: dict[tuple[int, int], list[ScheduleCellEntry]]) -> None:
        for lesson_number in range(1, _LESSON_COUNT + 1):
            for day_id in range(1, len(_DAY_NAMES) + 1):
                if (day_id, lesson_number) in slots:
                    continue
                item = QTableWidgetItem("+")
                item.setForeground(_EMPTY_FG)
                self._table.setItem(lesson_number - 1, day_id - 1, item)

    def _clear_empty_slots(self) -> None:
        for lesson_number in range(1, _LESSON_COUNT + 1):
            for day_id in range(1, len(_DAY_NAMES) + 1):
                item = QTableWidgetItem("+")
                item.setForeground(_EMPTY_FG)
                self._table.setItem(lesson_number - 1, day_id - 1, item)

    def _fill_difficulty_row(self, difficulty_by_day: dict[int, int]) -> None:
        for day_id in range(1, len(_DAY_NAMES) + 1):
            total = difficulty_by_day.get(day_id, 0)
            item = QTableWidgetItem(str(total) if total > 0 else "—")
            bg, fg = _difficulty_colors(total)
            item.setBackground(bg)
            item.setForeground(fg)
            item.setToolTip(_difficulty_tooltip(total))
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self._table.setItem(_DIFF_ROW, day_id - 1, item)

    def _on_cell_clicked(self, row: int, col: int) -> None:
        if row == _DIFF_ROW:
            return
        class_id = self._current_class_id()
        if class_id is None:
            return

        day_id = col + 1
        lesson_number = row + 1
        lessons = self._slot_lessons.get((day_id, lesson_number), [])

        from scheduly.ui.dialogs.cell_edit_dialog import CellEditDialog

        if len(lessons) == 0:
            dialog = CellEditDialog(
                self._db, class_id=class_id, day_of_week_id=day_id, lesson_number=lesson_number, parent=self
            )
        elif len(lessons) == 1:
            dialog = CellEditDialog(
                self._db, class_id=class_id, day_of_week_id=day_id, lesson_number=lesson_number,
                existing=lessons[0], parent=self,
            )
        else:
            # Несколько уроков в слоте (подгруппы/чётность) — выбор через
            # контекстное меню появится следующим коммитом; пока клик по
            # такому слоту ничего не делает, как и по строке сложности.
            return

        if dialog.exec() == dialog.DialogCode.Accepted:
            self._rebuild_grid()


def _format_lesson(lesson, week_view: WeekParity) -> str:
    if week_view is not WeekParity.EVERY:
        prefix = lesson["subgroup_label"]
    else:
        prefix = f"{lesson['week_parity_label']}{lesson['subgroup_label']}"
    prefix = prefix.strip()
    subject_line = f"{prefix} {lesson['subject_name']}" if prefix else lesson["subject_name"]
    return f"{subject_line}\n{lesson['teacher_full_name']}/{lesson['classroom_number']}"


def _difficulty_colors(total: int) -> tuple[QColor, QColor]:
    if total <= 0:
        return _DIFF_EMPTY
    if total <= 14:
        return _DIFF_EASY
    if total <= 25:
        return _DIFF_MEDIUM
    return _DIFF_HARD


def _difficulty_tooltip(total: int) -> str:
    if total <= 0:
        return ""
    if total <= 14:
        return f"Суммарная сложность дня: {total} — лёгкий день"
    if total <= 25:
        return f"Суммарная сложность дня: {total} — средняя нагрузка"
    return f"Суммарная сложность дня: {total} — высокая нагрузка (СанПиН: не рекомендуется)"
