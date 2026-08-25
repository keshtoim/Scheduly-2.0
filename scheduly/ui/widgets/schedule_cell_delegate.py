"""Кастомная отрисовка ячейки расписания: перенос dataGrid_CellPainting
из ViewScheduleControl.cs / ComposeScheduleControl.cs.

Когда в одном слоте (день + номер урока) несколько уроков — из-за
чётности недели или подгруппы — они рисуются друг под другом цветными
блоками с разделительной линией, а не просто через перенос строки.
Один урок — просто подсвеченный фон на всю ячейку.

Цвета — не буквальный перенос ARGB из оригинала (там они подобраны под
светлую тему WinForms и на тёмном фоне этого приложения были бы
нечитаемы), а тот же смысл (нечётная неделя — синий, чётная —
фиолетовый, конфликт — красный), адаптированный под тёмную палитру.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QStyle, QStyledItemDelegate

ENTRIES_ROLE = Qt.ItemDataRole.UserRole + 1

_ODD_WEEK_BG = QColor(40, 65, 100)
_EVEN_WEEK_BG = QColor(70, 50, 95)
_CONFLICT_BG = QColor(100, 40, 40)
_CONFLICT_FG = QColor(255, 140, 140)
_DIVIDER = QColor(120, 120, 160)
_SELECTION_TINT = QColor(10, 132, 255, 60)


@dataclass(frozen=True, slots=True)
class ScheduleCellEntry:
    """Один урок внутри ячейки сетки расписания."""

    text: str
    week_parity: int
    is_conflict: bool = False


class ScheduleCellDelegate(QStyledItemDelegate):
    """Ожидает список ScheduleCellEntry в ENTRIES_ROLE; без него рисует
    ячейку по умолчанию (пустой слот)."""

    def paint(self, painter, option, index) -> None:
        entries: list[ScheduleCellEntry] | None = index.data(ENTRIES_ROLE)
        if not entries:
            super().paint(painter, option, index)
            return

        painter.save()
        rect = option.rect
        painter.fillRect(rect, option.palette.base())

        count = len(entries)
        part_height = rect.height() // count
        for i, entry in enumerate(entries):
            y = rect.y() + i * part_height
            height = (rect.bottom() - y + 1) if i == count - 1 else part_height
            part_rect = QRect(rect.x() + 1, y, rect.width() - 2, height)

            painter.fillRect(part_rect, self._background_for(entry))

            if i > 0:
                painter.setPen(_DIVIDER)
                painter.drawLine(rect.x() + 2, y, rect.right() - 2, y)

            painter.setPen(_CONFLICT_FG if entry.is_conflict else option.palette.text().color())
            text_rect = part_rect.adjusted(4, 2, -4, -2)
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
        return QSize(base.width(), max(base.height(), 24 * len(entries) + 12))

    @staticmethod
    def _background_for(entry: ScheduleCellEntry) -> QColor:
        if entry.is_conflict:
            return _CONFLICT_BG
        if entry.week_parity == 1:
            return _ODD_WEEK_BG
        if entry.week_parity == 2:
            return _EVEN_WEEK_BG
        return QColor(Qt.GlobalColor.transparent)
