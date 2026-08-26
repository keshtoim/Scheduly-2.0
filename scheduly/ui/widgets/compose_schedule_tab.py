"""Вкладка «Составление» (сетка класса): перенос BuildScheduleGrid /
FillGridFromDb из ComposeScheduleControl.cs.

Список классов слева, сетка 8 уроков × 5 дней справа + строка
суммарной сложности дня по СанПиН, переключатель чётности недели
(обе/нечётная/чётная). Левый клик по ячейке:
  • пустой слот              -> CellEditDialog без existing (добавление);
  • один урок, без конфликта -> CellEditDialog с existing (правка);
  • один урок, конфликт      -> ConflictDialog (этот/другой/отмена)
                                  перед тем же CellEditDialog;
  • несколько уроков в слоте -> контекстное меню.

Правый клик — то же контекстное меню при любом числе уроков в слоте
(новая возможность, которой в оригинале не было): «Изменить»/«Удалить»
на каждую запись напрямую (без похода в CellEditDialog ради удаления),
«Добавить чередующийся предмет»/«Добавить ещё один урок» и, если слот
конфликтный, — «Показать конфликт».

Список классов слева можно скрыть кнопкой-стрелкой (тоже новое) —
полезно на узком экране или когда нужна сетка пошире.

Перетаскивание (тоже новое, см. _ScheduleGridTable) — урок можно
перетащить мышью из одной ячейки в другую (тот же класс, другой
день/номер урока); работает только для ячеек ровно с одним уроком —
чередующиеся остаются доступны через меню, где явно видно, какую
запись меняешь.
"""

from __future__ import annotations

from collections import defaultdict

from PySide6.QtCore import QMimeData, Qt, Signal
from PySide6.QtGui import QColor, QDrag, QFontMetrics
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from scheduly.db.connection import Database
from scheduly.models import WeekParity
from scheduly.services import references, schedule
from scheduly.services.errors import SchedulyError
from scheduly.ui.theme import Theme, current_theme
from scheduly.ui.widgets.schedule_cell_delegate import (
    ENTRIES_ROLE,
    ScheduleCellDelegate,
    ScheduleCellEntry,
    full_entry_height,
    row_height_for_entry_counts,
)

_DAY_NAMES = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница"]
_LESSON_COUNT = 8
_DIFF_ROW = _LESSON_COUNT  # последняя строка таблицы — сумма сложности дня

_EMPTY_FG = {
    Theme.LIGHT: QColor(150, 150, 150),
    Theme.DARK: QColor(120, 120, 120),
}

# (фон, текст) по уровню суммарной сложности дня — светлая тема
# пастельная (тёмный текст на светлом), тёмная — наоборот.
_DIFF_COLORS = {
    Theme.LIGHT: {
        "empty": (QColor(235, 235, 235), QColor(120, 120, 120)),
        "easy": (QColor(220, 245, 220), QColor(35, 110, 35)),
        "medium": (QColor(255, 245, 195), QColor(140, 110, 10)),
        "hard": (QColor(255, 222, 200), QColor(165, 70, 15)),
    },
    Theme.DARK: {
        "empty": (QColor(40, 40, 40), QColor(130, 130, 130)),
        "easy": (QColor(35, 60, 35), QColor(120, 200, 120)),
        "medium": (QColor(70, 65, 25), QColor(220, 200, 90)),
        "hard": (QColor(75, 40, 20), QColor(230, 140, 80)),
    },
}


_DRAG_MIME_TYPE = "application/x-scheduly-lesson-cell"


class _ScheduleGridTable(QTableWidget):
    """QTableWidget с перетаскиванием урока между ячейками — новая
    возможность (в оригинале урок можно было только удалить и
    добавить/изменить заново через диалог).

    Тащить можно только из ячейки РОВНО с одним уроком — многоурочная
    ячейка (чередование) неоднозначна: неясно, какую из записей хочет
    перетащить пользователь (для неё по-прежнему работает контекстное
    меню). Приземлиться можно на любую ячейку урока (не на строку
    «Сл.») — если там уже что-то есть, перетащенный урок станет ещё
    одной чередующейся записью в этом слоте; фактический перенос (с
    проверкой конфликта учителя) делает вызывающий код через
    lesson_dropped, а не сам виджет — он знает только про (строка, столбец).
    """

    lesson_dropped = Signal(int, int, int, int)  # source_row, source_col, target_row, target_col

    def __init__(self, rows: int, cols: int, parent: QWidget | None = None) -> None:
        super().__init__(rows, cols, parent)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)

    def startDrag(self, supportedActions) -> None:  # noqa: N802 (Qt override)
        index = self.currentIndex()
        if not index.isValid():
            return
        entries = index.data(ENTRIES_ROLE)
        if not entries or len(entries) != 1:
            return

        mime = QMimeData()
        mime.setData(_DRAG_MIME_TYPE, f"{index.row()},{index.column()}".encode("ascii"))
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.MoveAction)

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasFormat(_DRAG_MIME_TYPE):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasFormat(_DRAG_MIME_TYPE):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:  # noqa: N802
        if not event.mimeData().hasFormat(_DRAG_MIME_TYPE):
            event.ignore()
            return

        source_row, source_col = (
            int(part) for part in bytes(event.mimeData().data(_DRAG_MIME_TYPE)).decode("ascii").split(",")
        )
        target_index = self.indexAt(event.position().toPoint())
        if not target_index.isValid():
            event.ignore()
            return

        event.acceptProposedAction()
        self.lesson_dropped.emit(source_row, source_col, target_index.row(), target_index.column())


class ComposeScheduleTab(QWidget):
    def __init__(self, db: Database, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._db = db
        self._week_view = WeekParity.EVERY

        self._class_list = QListWidget()
        # Ширина под ~6 символов ("11В" с запасом) от РЕАЛЬНОГО шрифта
        # списка, а не захардкоженный пиксель — иначе при увеличении
        # размера шрифта в Настройках названия классов обрезались бы.
        self._class_list.setMaximumWidth(self._class_list.fontMetrics().horizontalAdvance("XXXXXX") + 40)
        self._class_list.currentRowChanged.connect(self._on_class_changed)

        # Список классов можно скрыть, если сетка нужна во всю ширину —
        # кнопка-стрелка остаётся видимой в узкой полоске, чтобы список
        # можно было вернуть обратно.
        self._sidebar_toggle = QPushButton("◀")
        toggle_metrics = self._sidebar_toggle.fontMetrics()
        toggle_width = max(toggle_metrics.horizontalAdvance("◀"), toggle_metrics.horizontalAdvance("▶")) + 16
        self._sidebar_toggle.setFixedWidth(toggle_width)
        self._sidebar_toggle.setToolTip("Скрыть список классов")
        self._sidebar_toggle.clicked.connect(self._on_sidebar_toggle_clicked)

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

        self._table = _ScheduleGridTable(_LESSON_COUNT + 1, len(_DAY_NAMES))
        self._table.setHorizontalHeaderLabels(_DAY_NAMES)
        self._table.setVerticalHeaderLabels([str(n) for n in range(1, _LESSON_COUNT + 1)] + ["Сл."])
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table.setItemDelegate(ScheduleCellDelegate())
        self._table.cellClicked.connect(self._on_cell_clicked)
        self._table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._table.customContextMenuRequested.connect(self._on_cell_context_menu)
        self._table.lesson_dropped.connect(self._on_lesson_dropped)
        # Реальная высота строк выставляется в _rebuild_grid() (зависит
        # от текущего шрифта и от того, сколько уроков в самом занятом
        # слоте строки) — здесь только на случай, если сетка ещё пуста.
        for row in range(_LESSON_COUNT):
            self._table.setRowHeight(row, 64)
        self._table.setRowHeight(_DIFF_ROW, 28)

        self._slot_lessons: dict[tuple[int, int], list] = {}
        self._conflict_slots: set[tuple[int, int]] = set()

        right_column = QVBoxLayout()
        right_column.addLayout(week_row)
        right_column.addWidget(self._table)

        layout = QHBoxLayout(self)
        layout.addWidget(self._sidebar_toggle)
        layout.addWidget(self._class_list)
        layout.addLayout(right_column)

        self.reload()

    def _on_sidebar_toggle_clicked(self) -> None:
        visible = not self._class_list.isVisible()
        self._class_list.setVisible(visible)
        self._sidebar_toggle.setText("◀" if visible else "▶")
        self._sidebar_toggle.setToolTip("Скрыть список классов" if visible else "Показать список классов")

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
        self._conflict_slots = set()
        class_id = self._current_class_id()
        if class_id is None:
            self._clear_empty_slots()
            self._apply_row_heights({})
            return

        rows = schedule.get_class_schedule(self._db, class_id)
        if self._week_view is not WeekParity.EVERY:
            rows = [r for r in rows if r["week_parity"] in (0, int(self._week_view))]

        self._conflict_slots = {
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
                    is_conflict=key in self._conflict_slots,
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

        self._apply_row_heights(slots)
        self._fill_difficulty_row(difficulty_by_day)

    def _apply_row_heights(self, slots: dict[tuple[int, int], list[ScheduleCellEntry]]) -> None:
        """Высота каждой строки урока подстраивается под самый занятый
        слот в этой строке (чередующиеся предметы не обрезаются) и под
        текущий размер шрифта — см. row_height_for_entry_counts()."""
        entry_height = full_entry_height(QFontMetrics(self._table.font()))
        day_count = len(_DAY_NAMES)
        for lesson_number in range(1, _LESSON_COUNT + 1):
            counts = [
                len(slots.get((day_id, lesson_number), []))
                for day_id in range(1, day_count + 1)
            ]
            self._table.setRowHeight(
                lesson_number - 1, row_height_for_entry_counts(entry_height, counts)
            )

    def _fill_empty_slots(self, slots: dict[tuple[int, int], list[ScheduleCellEntry]]) -> None:
        empty_fg = _EMPTY_FG[current_theme()]
        for lesson_number in range(1, _LESSON_COUNT + 1):
            for day_id in range(1, len(_DAY_NAMES) + 1):
                if (day_id, lesson_number) in slots:
                    continue
                item = QTableWidgetItem("+")
                item.setForeground(empty_fg)
                self._table.setItem(lesson_number - 1, day_id - 1, item)

    def _clear_empty_slots(self) -> None:
        empty_fg = _EMPTY_FG[current_theme()]
        for lesson_number in range(1, _LESSON_COUNT + 1):
            for day_id in range(1, len(_DAY_NAMES) + 1):
                item = QTableWidgetItem("+")
                item.setForeground(empty_fg)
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

        if len(lessons) == 0:
            self._open_edit_dialog(class_id, day_id, lesson_number, existing=None)
            return

        if len(lessons) > 1:
            from PySide6.QtGui import QCursor

            menu = self._build_context_menu(class_id, day_id, lesson_number, lessons)
            menu.exec(QCursor.pos())
            return

        existing = lessons[0]
        if (day_id, lesson_number) in self._conflict_slots:
            self._handle_conflict_click(class_id, day_id, lesson_number, existing)
            return

        self._open_edit_dialog(class_id, day_id, lesson_number, existing=existing)

    def _on_cell_context_menu(self, pos) -> None:
        index = self._table.indexAt(pos)
        if not index.isValid() or index.row() == _DIFF_ROW:
            return
        class_id = self._current_class_id()
        if class_id is None:
            return

        day_id = index.column() + 1
        lesson_number = index.row() + 1
        lessons = self._slot_lessons.get((day_id, lesson_number), [])

        menu = self._build_context_menu(class_id, day_id, lesson_number, lessons)
        menu.exec(self._table.viewport().mapToGlobal(pos))

    def _on_lesson_dropped(self, source_row: int, source_col: int, target_row: int, target_col: int) -> None:
        if source_row == _DIFF_ROW or target_row == _DIFF_ROW:
            return
        if (source_row, source_col) == (target_row, target_col):
            return
        class_id = self._current_class_id()
        if class_id is None:
            return

        source_day, source_lesson = source_col + 1, source_row + 1
        target_day, target_lesson = target_col + 1, target_row + 1
        lessons = self._slot_lessons.get((source_day, source_lesson), [])
        if len(lessons) != 1:
            return
        entry = lessons[0]

        try:
            schedule.move_lesson(
                self._db,
                schedule_id=entry["schedule_id"],
                day_of_week_id=target_day,
                lesson_number_id=target_lesson,
            )
        except SchedulyError as exc:
            QMessageBox.critical(self, "Ошибка переноса", str(exc))
            return

        self._rebuild_grid()

    def _open_edit_dialog(self, class_id: int, day_id: int, lesson_number: int, *, existing) -> None:
        from scheduly.ui.dialogs.cell_edit_dialog import CellEditDialog

        dialog = CellEditDialog(
            self._db, class_id=class_id, day_of_week_id=day_id, lesson_number=lesson_number,
            existing=existing, parent=self,
        )
        if dialog.exec() == dialog.DialogCode.Accepted:
            self._rebuild_grid()

    def _handle_conflict_click(self, class_id: int, day_id: int, lesson_number: int, existing) -> None:
        from scheduly.ui.dialogs.conflict_dialog import ConflictChoice, ConflictDialog

        description = schedule.conflict_description(self._db, existing["schedule_id"])
        conflict_dialog = ConflictDialog(description, parent=self)
        conflict_dialog.exec()

        if conflict_dialog.choice is ConflictChoice.CANCEL:
            return

        if conflict_dialog.choice is ConflictChoice.EDIT_OTHER:
            other = schedule.find_conflicting_lesson(self._db, existing["schedule_id"])
            if other is None:
                return
            # «Другой» урок может принадлежать другому классу — открываем
            # его всё равно в контексте текущего выбранного класса, как и
            # оригинальный CellEditForm(_selectedClassId, ...): известное
            # ограничение, не исправляется в рамках функционального переноса.
            self._open_edit_dialog(class_id, other["day_of_week_id"], other["lesson_number"], existing=other)
            return

        self._open_edit_dialog(class_id, day_id, lesson_number, existing=existing)

    def _build_context_menu(self, class_id: int, day_id: int, lesson_number: int, lessons: list):
        """Меню действий с ячейкой — общее для левого клика по
        многоурочному слоту и правого клика по любой ячейке."""
        from PySide6.QtGui import QAction
        from PySide6.QtWidgets import QMenu

        menu = QMenu(self._table)

        if not lessons:
            add_action = QAction("➕ Добавить урок", menu)
            add_action.triggered.connect(
                lambda _checked=False: self._open_edit_dialog(class_id, day_id, lesson_number, existing=None)
            )
            menu.addAction(add_action)
            return menu

        for lesson in lessons:
            label = _entry_menu_label(lesson)

            edit_action = QAction(f"✎ Изменить: {label}", menu)
            edit_action.triggered.connect(
                lambda _checked=False, entry=lesson: self._open_edit_dialog(
                    class_id, day_id, lesson_number, existing=entry
                )
            )
            menu.addAction(edit_action)

            delete_action = QAction(f"🗑 Удалить: {label}", menu)
            delete_action.triggered.connect(
                lambda _checked=False, entry=lesson: self._on_delete_entry_clicked(entry)
            )
            menu.addAction(delete_action)

        menu.addSeparator()
        add_label = "➕ Добавить чередующийся предмет" if len(lessons) == 1 else "➕ Добавить ещё один урок в этот слот"
        add_action = QAction(add_label, menu)
        add_action.triggered.connect(
            lambda _checked=False: self._open_edit_dialog(class_id, day_id, lesson_number, existing=None)
        )
        menu.addAction(add_action)

        if len(lessons) == 1 and (day_id, lesson_number) in self._conflict_slots:
            menu.addSeparator()
            conflict_action = QAction("⚠ Показать конфликт", menu)
            conflict_action.triggered.connect(
                lambda _checked=False, entry=lessons[0]: self._handle_conflict_click(
                    class_id, day_id, lesson_number, entry
                )
            )
            menu.addAction(conflict_action)

        return menu

    def _on_delete_entry_clicked(self, entry) -> None:
        confirm = QMessageBox.question(
            self, "Подтверждение", f"Удалить урок «{_entry_menu_label(entry)}»?"
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        schedule.delete_lesson(self._db, entry["schedule_id"])
        self._rebuild_grid()


def _format_lesson(lesson, week_view: WeekParity) -> str:
    if week_view is not WeekParity.EVERY:
        prefix = lesson["subgroup_label"]
    else:
        prefix = f"{lesson['week_parity_label']}{lesson['subgroup_label']}"
    prefix = prefix.strip()
    subject_line = f"{prefix} {lesson['subject_name']}" if prefix else lesson["subject_name"]
    return f"{subject_line}\n{lesson['teacher_full_name']}/{lesson['classroom_number']}"


def _entry_menu_label(lesson) -> str:
    prefix = f"{lesson['week_parity_label']}{lesson['subgroup_label']}".strip()
    prefix = f"{prefix} " if prefix else ""
    return f"{prefix}{lesson['subject_name']} — {lesson['teacher_full_name']}"


def _difficulty_colors(total: int) -> tuple[QColor, QColor]:
    colors = _DIFF_COLORS[current_theme()]
    if total <= 0:
        return colors["empty"]
    if total <= 14:
        return colors["easy"]
    if total <= 25:
        return colors["medium"]
    return colors["hard"]


def _difficulty_tooltip(total: int) -> str:
    if total <= 0:
        return ""
    if total <= 14:
        return f"Суммарная сложность дня: {total} — лёгкий день"
    if total <= 25:
        return f"Суммарная сложность дня: {total} — средняя нагрузка"
    return f"Суммарная сложность дня: {total} — высокая нагрузка (СанПиН: не рекомендуется)"
