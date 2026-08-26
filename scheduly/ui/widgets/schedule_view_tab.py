"""Вкладка «Расписание»: перенос ViewScheduleControl.cs.

Выбор «Все классы» в списке классов переключает сетку из
BuildSingleClassView (8 уроков × дни, один класс) в BuildAllClassesView
(класс + урок × дни, по 8 строк на класс, с фильтром по ступени
обучения, который сужает список классов). Фильтр по дню в обоих
режимах не просто прячет столбцы, а действительно убирает их — как и
в оригинале.

Поиск (перенос ApplySearch) срабатывает по кнопке/Enter, а не при
каждом нажатии клавиши — как и в оригинале (textSearch_TextChanged
сбрасывает подсветку только когда поле стало пустым; собственно поиск
запускают buttonSearch_Click/textSearch_KeyDown). Совпадение
проверяется по объединённому тексту всех уроков ячейки — если
попадание есть, подсвечивается вся ячейка, а не отдельный урок внутри
неё, так же, как cell.Value у оригинала — это единая строка на ячейку.

Фильтры здесь живые (пересчёт сразу при смене комбобокса), в отличие
от оригинала, где ни один из них не подключён к SelectedIndexChanged —
там нужно было явно жать «Применить» (buttonApplyFilter_Click).
Кнопка «Применить» поэтому не перенесена — она была бы лишней при
живом отклике; «Сбросить» и «Экспорт в Excel» перенесены как есть.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace

from PySide6.QtGui import QColor, QFont, QFontMetrics
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from scheduly.db.connection import Database
from scheduly.services import excel_export, references, schedule
from scheduly.ui.theme import Theme, current_theme
from scheduly.ui.widgets.schedule_cell_delegate import (
    ENTRIES_ROLE,
    ScheduleCellDelegate,
    ScheduleCellEntry,
    compact_entry_height,
    full_entry_height,
    row_height_for_entry_counts,
)

_DAY_NAMES = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница"]
_LESSON_COUNT = 8
_ALL_CLASSES_LABEL = "Все классы"

_LEVELS = ["Все ступени", "Начальная школа (1–4)", "Основная школа (5–9)", "Средняя школа (10–11)"]
_LEVEL_RANGES: list[tuple[int, int] | None] = [None, (1, 4), (5, 9), (10, 11)]

# Полосатая заливка блока класса в режиме «Все классы» — не через
# делегата (это обычные QTableWidgetItem), но так же зависит от темы,
# как и цвета ScheduleCellDelegate. Светлая — буквальные ARGB
# оригинала (там же светлый WinForms-фон), тёмная — адаптация.
_CLASS_LABEL_BG = {
    Theme.LIGHT: QColor(230, 240, 255),
    Theme.DARK: QColor(40, 55, 80),
}
_BLOCK_BG_EVEN = {
    Theme.LIGHT: QColor(255, 255, 255),
    Theme.DARK: QColor(35, 35, 40),
}
_BLOCK_BG_ODD = {
    Theme.LIGHT: QColor(248, 252, 255),
    Theme.DARK: QColor(28, 28, 32),
}


class ScheduleViewTab(QWidget):
    def __init__(self, db: Database, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._db = db

        # Фильтры живые (пересчёт сразу при смене), а не по кнопке
        # «Применить», как в оригинале (там ни у одного combo нет
        # SelectedIndexChanged — только buttonApplyFilter_Click) —
        # осознанное отступление: мгновенный отклик удобнее лишнего
        # клика на каждое изменение фильтра. Кнопка «Сброс» осталась.
        self._class_combo = QComboBox()
        self._class_combo.currentIndexChanged.connect(self._rebuild_grid)

        self._level_combo = QComboBox()
        self._level_combo.addItems(_LEVELS)
        self._level_combo.currentIndexChanged.connect(self._rebuild_grid)

        self._day_combo = QComboBox()
        self._day_combo.addItem("Все дни", None)
        for i, name in enumerate(_DAY_NAMES, start=1):
            self._day_combo.addItem(name, i)
        self._day_combo.currentIndexChanged.connect(self._rebuild_grid)

        self._teacher_combo = QComboBox()
        self._teacher_combo.currentIndexChanged.connect(self._rebuild_grid)

        self._week_combo = QComboBox()
        self._week_combo.addItems(["Обе недели", "Нечётная", "Чётная"])
        self._week_combo.currentIndexChanged.connect(self._rebuild_grid)

        reset_button = QPushButton("Сбросить")
        reset_button.clicked.connect(self._on_reset_clicked)

        filters_row = QHBoxLayout()
        filters_row.addWidget(QLabel("Класс:"))
        filters_row.addWidget(self._class_combo)
        filters_row.addWidget(QLabel("Ступень:"))
        filters_row.addWidget(self._level_combo)
        filters_row.addWidget(QLabel("День:"))
        filters_row.addWidget(self._day_combo)
        filters_row.addWidget(QLabel("Учитель:"))
        filters_row.addWidget(self._teacher_combo)
        filters_row.addWidget(QLabel("Неделя:"))
        filters_row.addWidget(self._week_combo)
        filters_row.addWidget(reset_button)
        filters_row.addStretch()

        self._search_edit = QLineEdit()
        self._search_edit.setPlaceholderText("Поиск...")
        self._search_edit.textChanged.connect(self._on_search_text_changed)
        self._search_edit.returnPressed.connect(self._apply_search_highlight)
        search_button = QPushButton("Найти")
        search_button.clicked.connect(self._apply_search_highlight)
        self._search_hint = QLabel()
        export_button = QPushButton("Экспорт в Excel")
        export_button.clicked.connect(self._on_export_clicked)

        search_row = QHBoxLayout()
        search_row.addWidget(self._search_edit)
        search_row.addWidget(search_button)
        search_row.addWidget(self._search_hint)
        search_row.addStretch()
        search_row.addWidget(export_button)

        self._day_column_start = 0

        self._table = QTableWidget()
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table.setItemDelegate(ScheduleCellDelegate())

        layout = QVBoxLayout(self)
        layout.addLayout(filters_row)
        layout.addLayout(search_row)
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
        self._class_combo.addItem(_ALL_CLASSES_LABEL, None)
        for row in references.list_classes(self._db):
            self._class_combo.addItem(row["class_name"], row["id"])
        index = self._class_combo.findData(current_id)
        self._class_combo.setCurrentIndex(index if index >= 0 else 0)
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

    def _visible_days(self) -> list[int]:
        day_filter = self._day_combo.currentData()
        return [day_filter] if day_filter is not None else list(range(1, 6))

    def _rebuild_grid(self) -> None:
        class_id = self._class_combo.currentData()
        if class_id is None:
            self._rebuild_all_classes_grid()
        else:
            self._rebuild_single_class_grid(class_id)

    def _rebuild_single_class_grid(self, class_id: int) -> None:
        days = self._visible_days()
        self._day_column_start = 0
        self._table.clear()
        self._table.setRowCount(_LESSON_COUNT)
        self._table.setColumnCount(len(days))
        self._table.setHorizontalHeaderLabels([_DAY_NAMES[d - 1] for d in days])
        self._table.setVerticalHeaderLabels([str(n) for n in range(1, _LESSON_COUNT + 1)])
        self._table.verticalHeader().setVisible(True)
        # Все столбцы — дни, поровну растягиваются на всю ширину. В
        # режиме «Все классы» первые два столбца были узкими
        # (ResizeToContents) — сбрасываем режим, иначе он утянется сюда.
        header = self._table.horizontalHeader()
        for col in range(len(days)):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Stretch)

        teacher_filter = self._teacher_combo.currentData()
        week_mode = self._week_combo.currentIndex()
        rows = schedule.get_class_schedule(self._db, class_id)
        conflict_slots = {
            (c["day_of_week_id"], c["lesson_number"]) for c in schedule.get_class_conflicts(self._db, class_id)
        }

        slots: dict[tuple[int, int], list[ScheduleCellEntry]] = defaultdict(list)
        for lesson in rows:
            if lesson["day_of_week_id"] not in days:
                continue
            if teacher_filter is not None and lesson["teacher_id"] != teacher_filter:
                continue
            if week_mode != 0 and lesson["week_parity"] not in (0, week_mode):
                continue
            key = (lesson["day_of_week_id"], lesson["lesson_number"])
            slots[key].append(
                ScheduleCellEntry(
                    text=_format_lesson(lesson, week_mode=week_mode),
                    week_parity=lesson["week_parity"],
                    is_conflict=key in conflict_slots,
                )
            )

        for (day_id, lesson_number), entries in slots.items():
            item = QTableWidgetItem()
            item.setData(ENTRIES_ROLE, entries)
            self._table.setItem(lesson_number - 1, days.index(day_id), item)

        entry_height = full_entry_height(QFontMetrics(self._table.font()))
        for lesson_number in range(1, _LESSON_COUNT + 1):
            counts = [len(slots.get((day_id, lesson_number), [])) for day_id in days]
            self._table.setRowHeight(
                lesson_number - 1, row_height_for_entry_counts(entry_height, counts)
            )

    def _rebuild_all_classes_grid(self) -> None:
        days = self._visible_days()
        self._day_column_start = 2
        level_range = _LEVEL_RANGES[self._level_combo.currentIndex()]
        classes = [
            c for c in references.list_classes(self._db)
            if level_range is None or level_range[0] <= c["grade"] <= level_range[1]
        ]

        self._table.clear()
        column_count = 2 + len(days)
        self._table.setColumnCount(column_count)
        self._table.setHorizontalHeaderLabels(["Класс", "Ур."] + [_DAY_NAMES[d - 1] for d in days])
        self._table.setRowCount(len(classes) * _LESSON_COUNT)
        self._table.verticalHeader().setVisible(False)

        # «Класс» и «Ур.» — узкие подписи (много ли места нужно тексту
        # «10А» или цифре «8»?), тянуть их наравне с колонками дней ни к
        # чему — раньше это оставляло гигантские пустые поля.
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        for col in range(2, column_count):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Stretch)

        teacher_filter = self._teacher_combo.currentData()
        week_mode = self._week_combo.currentIndex()
        conflict_slots = schedule.get_all_conflict_slots(self._db)
        bold_font = QFont()
        bold_font.setBold(True)
        theme = current_theme()
        class_label_bg = _CLASS_LABEL_BG[theme]
        block_bg_even = _BLOCK_BG_EVEN[theme]
        block_bg_odd = _BLOCK_BG_ODD[theme]

        for class_index, class_row in enumerate(classes):
            start = class_index * _LESSON_COUNT
            block_bg = block_bg_even if class_index % 2 == 0 else block_bg_odd

            for lesson_number in range(1, _LESSON_COUNT + 1):
                row = start + lesson_number - 1

                class_item = QTableWidgetItem(class_row["class_name"] if lesson_number == 1 else "")
                class_item.setBackground(class_label_bg)
                class_item.setFont(bold_font)
                self._table.setItem(row, 0, class_item)

                lesson_item = QTableWidgetItem(str(lesson_number))
                self._table.setItem(row, 1, lesson_item)

                for day_offset, _day_id in enumerate(days):
                    day_item = QTableWidgetItem()
                    day_item.setBackground(block_bg)
                    self._table.setItem(row, 2 + day_offset, day_item)

            entry_counts_by_lesson: dict[int, int] = defaultdict(int)
            lessons = schedule.get_class_schedule(self._db, class_row["id"])
            for lesson in lessons:
                if lesson["day_of_week_id"] not in days:
                    continue
                if teacher_filter is not None and lesson["teacher_id"] != teacher_filter:
                    continue
                if week_mode != 0 and lesson["week_parity"] not in (0, week_mode):
                    continue
                row = start + lesson["lesson_number"] - 1
                col = 2 + days.index(lesson["day_of_week_id"])
                key = (lesson["day_of_week_id"], lesson["lesson_number"])
                existing = self._table.item(row, col).data(ENTRIES_ROLE) or []
                entries = [
                    *existing,
                    ScheduleCellEntry(
                        text=_format_lesson(lesson, compact=True, week_mode=week_mode),
                        week_parity=lesson["week_parity"],
                        is_conflict=key in conflict_slots,
                    ),
                ]
                item = QTableWidgetItem()
                item.setData(ENTRIES_ROLE, entries)
                self._table.setItem(row, col, item)
                entry_counts_by_lesson[lesson["lesson_number"]] = max(
                    entry_counts_by_lesson[lesson["lesson_number"]], len(entries)
                )

            entry_height = compact_entry_height(QFontMetrics(self._table.font()))
            for lesson_number in range(1, _LESSON_COUNT + 1):
                row = start + lesson_number - 1
                self._table.setRowHeight(
                    row,
                    row_height_for_entry_counts(
                        entry_height, [entry_counts_by_lesson.get(lesson_number, 0)]
                    ),
                )

    def _on_search_text_changed(self, text: str) -> None:
        # Как и в оригинале, подсветка живёт, пока поле не очистили —
        # набор текста сам по себе поиск не запускает (только сброс при
        # опустошении поля); запускает Enter/кнопка «Найти».
        if not text.strip():
            self._apply_search_highlight()

    def _apply_search_highlight(self) -> None:
        query = self._search_edit.text().strip().lower()
        found = 0

        for row in range(self._table.rowCount()):
            for col in range(self._day_column_start, self._table.columnCount()):
                item = self._table.item(row, col)
                if item is None:
                    continue
                entries: list[ScheduleCellEntry] | None = item.data(ENTRIES_ROLE)
                if not entries:
                    continue

                combined_text = "\n".join(entry.text for entry in entries)
                match = bool(query) and query in combined_text.lower()
                if match:
                    found += 1

                item.setData(
                    ENTRIES_ROLE,
                    [
                        replace(entry, matches_search=match, dimmed=bool(query) and not match)
                        for entry in entries
                    ],
                )

        if not query:
            self._search_hint.setText("")
        else:
            self._search_hint.setText(f"Найдено: {found}" if found > 0 else "Не найдено")
            self._search_hint.setStyleSheet(f"color: {'seagreen' if found > 0 else 'crimson'};")

    def _on_reset_clicked(self) -> None:
        """Перенос buttonResetFilter_Click: все фильтры и поиск — к
        значениям по умолчанию, одним пересчётом сетки в конце (а не
        по одному на каждый комбобокс, раз они и так живые)."""
        for combo in (
            self._class_combo, self._level_combo, self._day_combo,
            self._teacher_combo, self._week_combo,
        ):
            combo.blockSignals(True)
            combo.setCurrentIndex(0)
            combo.blockSignals(False)
        self._search_edit.clear()
        self._rebuild_grid()

    def _on_export_clicked(self) -> None:
        path, _filter = QFileDialog.getSaveFileName(
            self, "Экспорт расписания", "Расписание.xlsx", "Excel файл (*.xlsx)"
        )
        if not path:
            return
        try:
            excel_export.export_schedule(self._db, path)
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка экспорта", str(exc))
            return
        QMessageBox.information(self, "Экспорт", f"Файл сохранён:\n{path}")


def _format_lesson(lesson, *, compact: bool = False, week_mode: int = 0) -> str:
    # Метка чётности недели скрывается, когда сам фильтр уже сузил вид
    # до одной чётности — она была бы избыточна на каждой записи (та же
    # логика, что и weekMode в FormatEntryPrefix оригинала).
    week_label = lesson["week_parity_label"] if week_mode == 0 else ""
    prefix = f"{week_label}{lesson['subgroup_label']}".strip()
    subject_line = f"{prefix} {lesson['subject_name']}" if prefix else lesson["subject_name"]
    if compact:
        return f"{subject_line}\n{lesson['teacher_full_name']}/{lesson['classroom_number']}"
    return f"{subject_line}\n{lesson['teacher_full_name']}\nКаб. {lesson['classroom_number']}"
