"""Экспорт расписания в Excel: перенос ScheduleExporter.cs (openpyxl вместо
ClosedXML, но та же раскладка листов и цвета).

Книга получает лист «Всё расписание» (сводная сетка класс×день×урок) и
по одному листу на каждый класс. Ячейки, попадающие в конфликт
(conflicts_view), подсвечиваются красным — как в оригинале.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.worksheet import Worksheet

from scheduly.db.connection import Database

_HEADER_BG = "2E75B6"
_HEADER_FG = "FFFFFF"
_CONFLICT_BG = "FFE0E0"
_CONFLICT_FG = "C00000"
_EVEN_ROW_BG = "F8FCFF"
_CLASS_HDR_BG = "E6F0FA"
_WHITE = "FFFFFF"

_DAY_NAMES = ["", "Понедельник", "Вторник", "Среда", "Четверг", "Пятница"]
_LESSON_NUMBERS = range(1, 9)

_CLASSES_QUERY = """
    SELECT cl.id AS class_id, CAST(gl.grade AS TEXT) || cll.letter AS class_name
    FROM classes cl
    JOIN grade_levels gl   ON cl.grade_level_id = gl.id
    JOIN class_letters cll ON cl.letter_id = cll.id
    ORDER BY gl.grade, cll.letter
"""


def export_schedule(db: Database, file_path: str | Path) -> None:
    """Экспортирует расписание в .xlsx: лист «Всё расписание» + отдельный
    лист на каждый класс."""
    classes = db.query(_CLASSES_QUERY)
    conflict_slots = {
        (row["day_of_week_id"], row["lesson_number"])
        for row in db.query("SELECT DISTINCT day_of_week_id, lesson_number FROM conflicts_view")
    }

    workbook = Workbook()
    summary_sheet = workbook.active
    summary_sheet.title = "Всё расписание"
    _build_summary_sheet(summary_sheet, db, classes, conflict_slots)

    for cls in classes:
        class_name = cls["class_name"].strip()
        sheet = workbook.create_sheet(class_name)
        _build_class_sheet(sheet, db, cls["class_id"], class_name, conflict_slots)

    workbook.save(file_path)


def _entry_prefix(row) -> str:
    prefix = (row["week_parity_label"] + row["subgroup_label"]).strip()
    return f"{prefix} " if prefix else ""


def _is_conflict(conflict_slots: set[tuple[int, int]], day_of_week_id: int, lesson_number: int) -> bool:
    return (day_of_week_id, lesson_number) in conflict_slots


def _fill(color: str) -> PatternFill:
    return PatternFill("solid", fgColor=color)


def _schedule_by_slot(db: Database, class_id: int, *, room_prefix: str) -> dict[tuple[int, int], list[str]]:
    """Группирует уроки класса по (день, номер урока) — несколько уроков
    в одной ячейке (подгруппы / разная чётность недели) выводятся списком."""
    by_slot: dict[tuple[int, int], list[str]] = {}
    for row in db.query("SELECT * FROM schedule_view WHERE class_id = ?", (class_id,)):
        key = (row["day_of_week_id"], row["lesson_number"])
        text = (
            f"{_entry_prefix(row)}{row['subject_name']}\n"
            f"{row['teacher_full_name']}\n"
            f"{room_prefix}{row['classroom_number']}"
        )
        by_slot.setdefault(key, []).append(text)
    return by_slot


def _apply_outside_border(ws: Worksheet, min_row: int, min_col: int, max_row: int, max_col: int) -> None:
    """openpyxl не умеет ставить рамку только по внешнему периметру
    диапазона одним вызовом (в отличие от ClosedXML) — расставляем
    стороны вручную по крайним строкам/столбцам."""
    medium = Side(style="medium")
    for col in range(min_col, max_col + 1):
        top_cell = ws.cell(row=min_row, column=col)
        top_cell.border = top_cell.border + Border(top=medium)
        bottom_cell = ws.cell(row=max_row, column=col)
        bottom_cell.border = bottom_cell.border + Border(bottom=medium)
    for row in range(min_row, max_row + 1):
        left_cell = ws.cell(row=row, column=min_col)
        left_cell.border = left_cell.border + Border(left=medium)
        right_cell = ws.cell(row=row, column=max_col)
        right_cell.border = right_cell.border + Border(right=medium)


def _build_summary_sheet(
    ws: Worksheet,
    db: Database,
    classes: list,
    conflict_slots: set[tuple[int, int]],
) -> None:
    ws.cell(row=1, column=1, value="Школьное расписание").font = Font(bold=True, size=16, color=_HEADER_BG)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=7)

    ws.cell(row=2, column=1, value=f"Сформировано: {datetime.now():%d.%m.%Y %H:%M}")
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=7)

    header_row = 4
    headers = ["Класс", "Урок", *_DAY_NAMES[1:]]
    header_font = Font(bold=True, color=_HEADER_FG)
    header_fill = _fill(_HEADER_BG)
    for col, text in enumerate(headers, start=1):
        cell = ws.cell(row=header_row, column=col, value=text)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")
    ws.row_dimensions[header_row].height = 20

    current_row = header_row + 1
    for index, cls in enumerate(classes):
        class_id = cls["class_id"]
        class_name = cls["class_name"].strip()
        block_start = current_row
        row_fill = _fill(_WHITE if index % 2 == 0 else _EVEN_ROW_BG)
        by_slot = _schedule_by_slot(db, class_id, room_prefix="Каб.")

        for lesson in _LESSON_NUMBERS:
            ws.cell(row=current_row, column=1, value=class_name if lesson == 1 else None)
            lesson_cell = ws.cell(row=current_row, column=2, value=lesson)
            lesson_cell.alignment = Alignment(horizontal="center")

            for day in range(1, 6):
                cell = ws.cell(row=current_row, column=day + 2)
                cell.fill = row_fill
                cell.alignment = Alignment(wrap_text=True, vertical="center")
                texts = by_slot.get((day, lesson))
                if texts:
                    cell.value = "\n──\n".join(texts)
                if _is_conflict(conflict_slots, day, lesson):
                    cell.fill = _fill(_CONFLICT_BG)
                    cell.font = Font(color=_CONFLICT_FG)
            ws.row_dimensions[current_row].height = 42
            current_row += 1

        class_col_font = Font(bold=True)
        class_col_fill = _fill(_CLASS_HDR_BG)
        class_col_alignment = Alignment(horizontal="center", vertical="center")
        for row in range(block_start, current_row):
            cell = ws.cell(row=row, column=1)
            cell.font = class_col_font
            cell.fill = class_col_fill
            cell.alignment = class_col_alignment
        _apply_outside_border(ws, block_start, 1, current_row - 1, 1)
        ws.merge_cells(start_row=block_start, start_column=1, end_row=current_row - 1, end_column=1)

    ws.column_dimensions["A"].width = 8
    ws.column_dimensions["B"].width = 6
    for col in "CDEFG":
        ws.column_dimensions[col].width = 28
    ws.freeze_panes = f"A{header_row + 1}"


def _build_class_sheet(
    ws: Worksheet,
    db: Database,
    class_id: int,
    class_name: str,
    conflict_slots: set[tuple[int, int]],
) -> None:
    ws.cell(row=1, column=1, value=f"Расписание класса {class_name}").font = Font(bold=True, size=14)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=6)

    header_row = 3
    ws.cell(row=header_row, column=1, value="Урок")
    for day in range(1, 6):
        ws.cell(row=header_row, column=day + 1, value=_DAY_NAMES[day])
    header_font = Font(bold=True, color=_HEADER_FG)
    header_fill = _fill(_HEADER_BG)
    for col in range(1, 7):
        cell = ws.cell(row=header_row, column=col)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")
    ws.row_dimensions[header_row].height = 22

    by_slot = _schedule_by_slot(db, class_id, room_prefix="Каб. ")

    for lesson in _LESSON_NUMBERS:
        row_index = lesson + header_row
        lesson_cell = ws.cell(row=row_index, column=1, value=lesson)
        lesson_cell.font = Font(bold=True)
        lesson_cell.fill = _fill(_CLASS_HDR_BG)
        lesson_cell.alignment = Alignment(horizontal="center")
        row_fill = _fill(_EVEN_ROW_BG if lesson % 2 == 0 else _WHITE)

        for day in range(1, 6):
            cell = ws.cell(row=row_index, column=day + 1)
            cell.fill = row_fill
            cell.alignment = Alignment(wrap_text=True, vertical="center")
            texts = by_slot.get((day, lesson))
            if texts:
                cell.value = "\n──\n".join(texts)
            if _is_conflict(conflict_slots, day, lesson):
                cell.fill = _fill(_CONFLICT_BG)
                cell.font = Font(color=_CONFLICT_FG)
        ws.row_dimensions[row_index].height = 42

    _apply_outside_border(ws, header_row, 1, header_row + 8, 6)
    ws.column_dimensions["A"].width = 6
    for col in "BCDEF":
        ws.column_dimensions[col].width = 30
    ws.freeze_panes = f"A{header_row + 1}"
