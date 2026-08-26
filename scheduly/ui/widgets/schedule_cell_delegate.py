"""Кастомная отрисовка ячейки расписания: перенос dataGrid_CellPainting
из ViewScheduleControl.cs / ComposeScheduleControl.cs.

Когда в одном слоте (день + номер урока) несколько уроков — из-за
чётности недели или подгруппы — они рисуются друг под другом цветными
блоками с разделительной линией, а не просто через перенос строки.
Один урок — просто подсвеченный фон на всю ячейку.

Цвета зависят от темы (theme.current_theme()) — Qt не применяет
QPalette к кастомному paint() автоматически, поэтому делегат сам
выбирает пару light/dark при каждой отрисовке. Для светлой темы взяты
буквальные ARGB оригинала (ColorOddWeek/ColorEvenWeek/MistyRose/Gold —
эта палитра и была рассчитана под светлый WinForms-фон); тёмная —
адаптация с тем же смыслом (нечётная неделя — синий, чётная —
фиолетовый, конфликт — красный, каждая чуть иначе, чтобы оставаться
читаемой на тёмном фоне).
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QFontMetrics
from PySide6.QtWidgets import QStyle, QStyledItemDelegate

from scheduly.ui.theme import Theme, current_theme

ENTRIES_ROLE = Qt.ItemDataRole.UserRole + 1


def full_entry_height(font_metrics: QFontMetrics) -> int:
    """Высота одной записи в «полном» формате (предмет / учитель /
    кабинет отдельными строками) — Составление и один класс в
    Расписании. Строки считаются от реальной высоты текущего шрифта
    (font_metrics.height()), а не захардкожены, чтобы при увеличении
    размера шрифта текст не обрезался."""
    return font_metrics.height() * 3 + 18


def compact_entry_height(font_metrics: QFontMetrics) -> int:
    """Высота одной записи в «компактном» формате (учитель/кабинет
    одной строкой) — режим «Все классы» в Расписании."""
    return font_metrics.height() * 2 + 14


def row_height_for_entry_counts(entry_height: int, counts: list[int]) -> int:
    """Высота строки сетки, вмещающая самый «многоурочный» слот в этой
    строке — раньше высота строки была фиксирована, а несколько уроков
    в одном слоте просто делили её поровну (см. paint(): part_height =
    rect.height() // count), из-за чего текст обрезался при 2+ уроках
    в слоте. Теперь строка растёт вместе с самым занятым слотом."""
    max_count = max(counts, default=1) or 1
    return entry_height * max_count

_SELECTION_TINT = QColor(10, 132, 255, 60)

_PALETTES: dict[Theme, dict[str, QColor]] = {
    Theme.LIGHT: {
        "odd_week_bg": QColor(218, 234, 255),
        "even_week_bg": QColor(235, 218, 255),
        "conflict_bg": QColor(255, 228, 225),
        "conflict_fg": QColor(139, 0, 0),
        "search_match_bg": QColor(255, 215, 0),
        "search_match_fg": QColor(0, 0, 0),
        "search_dim_fg": QColor(160, 160, 160),
        "divider": QColor(160, 160, 200),
    },
    Theme.DARK: {
        "odd_week_bg": QColor(40, 65, 100),
        "even_week_bg": QColor(70, 50, 95),
        "conflict_bg": QColor(100, 40, 40),
        "conflict_fg": QColor(255, 140, 140),
        "search_match_bg": QColor(120, 100, 10),
        "search_match_fg": QColor(255, 235, 150),
        "search_dim_fg": QColor(120, 120, 120),
        "divider": QColor(120, 120, 160),
    },
}


def _palette() -> dict[str, QColor]:
    return _PALETTES[current_theme()]


@dataclass(frozen=True, slots=True)
class ScheduleCellEntry:
    """Один урок внутри ячейки сетки расписания.

    matches_search/dimmed заполняются подсветкой поиска (перенос
    ApplySearch): matches_search красит фон под найденное — сильнее
    приоритета конфликта, как и в оригинале (Gold перекрывает даже
    MistyRose); dimmed — «поиск активен, но это не совпадение», гасит
    текст, если запись не конфликтная (конфликт всегда остаётся ярким).
    """

    text: str
    week_parity: int
    is_conflict: bool = False
    matches_search: bool = False
    dimmed: bool = False


class ScheduleCellDelegate(QStyledItemDelegate):
    """Ожидает список ScheduleCellEntry в ENTRIES_ROLE; без него рисует
    ячейку по умолчанию (пустой слот)."""

    def paint(self, painter, option, index) -> None:
        entries: list[ScheduleCellEntry] | None = index.data(ENTRIES_ROLE)
        if not entries:
            super().paint(painter, option, index)
            return

        colors = _palette()
        painter.save()
        rect = option.rect
        painter.fillRect(rect, option.palette.base())

        count = len(entries)
        part_height = rect.height() // count
        for i, entry in enumerate(entries):
            y = rect.y() + i * part_height
            height = (rect.bottom() - y + 1) if i == count - 1 else part_height
            part_rect = QRect(rect.x() + 1, y, rect.width() - 2, height)

            painter.fillRect(part_rect, self._background_for(entry, colors))

            if i > 0:
                painter.setPen(colors["divider"])
                painter.drawLine(rect.x() + 2, y, rect.right() - 2, y)

            painter.setPen(self._foreground_for(entry, option, colors))
            text_rect = part_rect.adjusted(6, 3, -6, -3)
            painter.drawText(
                text_rect,
                int(Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop),
                entry.text,
            )

        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(rect, _SELECTION_TINT)

        painter.setPen(option.palette.mid().color())
        painter.drawRect(rect.adjusted(0, 0, -1, -1))
        painter.restore()

    def sizeHint(self, option, index) -> QSize:
        entries: list[ScheduleCellEntry] | None = index.data(ENTRIES_ROLE)
        base = super().sizeHint(option, index)
        if not entries:
            return base
        per_entry = compact_entry_height(QFontMetrics(option.font))
        return QSize(base.width(), max(base.height(), per_entry * len(entries)))

    @staticmethod
    def _background_for(entry: ScheduleCellEntry, colors: dict[str, QColor]) -> QColor:
        if entry.matches_search:
            return colors["search_match_bg"]
        if entry.is_conflict:
            return colors["conflict_bg"]
        if entry.week_parity == 1:
            return colors["odd_week_bg"]
        if entry.week_parity == 2:
            return colors["even_week_bg"]
        return QColor(Qt.GlobalColor.transparent)

    @staticmethod
    def _foreground_for(entry: ScheduleCellEntry, option, colors: dict[str, QColor]) -> QColor:
        if entry.is_conflict:
            return colors["conflict_fg"]
        if entry.matches_search:
            return colors["search_match_fg"]
        if entry.dimmed:
            return colors["search_dim_fg"]
        return option.palette.text().color()
