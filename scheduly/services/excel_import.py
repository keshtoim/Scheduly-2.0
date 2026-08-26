"""Импорт нагрузки из Excel: перенос бизнес-логики ImportWorkloadForm.cs
(парсинг, валидация построчно, шаблон) — без самого диалога, который
появится в UI-слое.

Парсинг отделён от импорта: parse_file() только читает и валидирует
файл, ничего не пишет в БД (кроме проверки дублей на чтение), а
import_rows() добавляет в БД только строки со статусом "ok" — так же,
как кнопка «Импортировать» в оригинале работала уже после того, как
пользователь увидел цветной предпросмотр.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Literal

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from scheduly.db.connection import Database
from scheduly.models import Subgroup
from scheduly.services.errors import SchedulyError
from scheduly.services.workload import add_workload

ImportStatus = Literal["ok", "duplicate", "error", "imported"]


@dataclass(slots=True)
class ImportRow:
    """Одна строка файла нагрузки — сырые значения ячеек плюс результат
    валидации. Разрешённые ссылки (class_id, teacher_id, ...) заполняются
    по мере прохождения проверок; на первой же ошибке валидация
    останавливается, а status/status_text описывают, что не так."""

    line_number: int
    raw_class: str
    raw_subject: str
    raw_difficulty: str
    raw_teacher: str
    raw_hours: str
    raw_subgroup: str
    class_id: int | None = None
    subject_by_grade_id: int | None = None
    teacher_id: int | None = None
    hours: int | None = None
    subgroup: int | None = None
    status: ImportStatus = "error"
    status_text: str = ""


def _cell_str(value: object) -> str:
    """Нормализует значение ячейки openpyxl в строку: целые числа —
    без ".0" на конце (openpyxl отдаёт числа как int/float, а не как
    отформatированный текст ячейки)."""
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        return str(int(value)) if float(value).is_integer() else str(value)
    return str(value).strip()


def _fail(row: ImportRow, message: str) -> None:
    row.status = "error"
    row.status_text = f"✗ {message}"


def _try_parse_class(db: Database, text: str) -> tuple[int, int] | None:
    """«5А» -> (class_id, 5). Класс ищется по параллели + букве."""
    text = text.strip().upper()
    i = 0
    while i < len(text) and text[i].isdigit():
        i += 1
    if i == 0 or i >= len(text):
        return None
    grade = int(text[:i])
    letter = text[i:].strip()

    row = db.query_one(
        """
        SELECT cl.id FROM classes cl
        JOIN grade_levels gl   ON cl.grade_level_id = gl.id
        JOIN class_letters cll ON cl.letter_id = cll.id
        WHERE gl.grade = ? AND cll.letter = ?
        """,
        (grade, letter),
    )
    return (row["id"], grade) if row is not None else None


def _subject_not_found_reason(db: Database, name: str, grade: int, difficulty: float) -> str:
    """Более точная причина отказа, чем просто «не найдено» — так же,
    как в оригинале, чтобы пользователь понимал, что именно поправить:
    справочник Предметы, «Предметы/Парал.» или значение сложности."""
    subject_exists = db.exists("SELECT COUNT(*) FROM subjects WHERE LOWER(name) = LOWER(?)", (name,))
    if not subject_exists:
        return f"Предмет «{name}» отсутствует в справочнике Предметы"

    in_grade = db.exists(
        """
        SELECT COUNT(*) FROM subjects_by_grade sbg
        JOIN subjects sub    ON sbg.subject_id = sub.id
        JOIN grade_levels gl ON sbg.grade_level_id = gl.id
        WHERE LOWER(sub.name) = LOWER(?) AND gl.grade = ?
        """,
        (name, grade),
    )
    if not in_grade:
        return f"Предмет «{name}» не добавлен в «Предметы/Парал.» для {grade} кл."

    return f"Предмет «{name}» есть для {grade} кл., но сложность {difficulty:g} не найдена"


def _try_find_subject_by_grade(db: Database, name: str, grade: int, difficulty: float) -> int | None:
    row = db.query_one(
        """
        SELECT sbg.id FROM subjects_by_grade sbg
        JOIN subjects sub        ON sbg.subject_id = sub.id
        JOIN grade_levels gl     ON sbg.grade_level_id = gl.id
        JOIN difficulty_levels d ON sbg.difficulty_id = d.id
        WHERE LOWER(sub.name) = LOWER(?) AND gl.grade = ? AND d.value = ?
        """,
        (name, grade, difficulty),
    )
    return row["id"] if row is not None else None


def _try_find_teacher(db: Database, name: str) -> int | None:
    """Три попытки, от точной к приблизительной:
    1) полное ФИО целиком; 2) «Фамилия И.О.» / «Фамилия И. О.»;
    3) одна фамилия — только если в БД ровно один такой учитель."""
    name = name.strip()
    if not name:
        return None

    row = db.query_one(
        "SELECT id FROM teachers WHERE LOWER(last_name || ' ' || first_name || ' ' || patronymic) = LOWER(?)",
        (name,),
    )
    if row is not None:
        return row["id"]

    parts = name.split(None, 1)
    if len(parts) == 2:
        surname, tail = parts
        initials = [p for p in re.split(r"[.\s]+", tail) if p]
        if len(initials) >= 2:
            row = db.query_one(
                """
                SELECT id FROM teachers
                WHERE LOWER(last_name) = LOWER(?)
                  AND UPPER(SUBSTR(first_name, 1, 1)) = ?
                  AND UPPER(SUBSTR(patronymic, 1, 1)) = ?
                """,
                (surname, initials[0][0].upper(), initials[1][0].upper()),
            )
            if row is not None:
                return row["id"]

    matches = db.query("SELECT id FROM teachers WHERE LOWER(last_name) = LOWER(?)", (name,))
    if len(matches) == 1:
        return matches[0]["id"]

    return None


def _validate(db: Database, row: ImportRow) -> None:
    parsed_class = _try_parse_class(db, row.raw_class)
    if parsed_class is None:
        _fail(row, f"Класс «{row.raw_class}» не найден в БД")
        return
    row.class_id, grade = parsed_class

    try:
        difficulty = float(row.raw_difficulty.strip().replace(",", "."))
    except ValueError:
        difficulty = 0.0
    if difficulty <= 0:
        _fail(row, f"Некорректная сложность «{row.raw_difficulty}»")
        return

    subject_by_grade_id = _try_find_subject_by_grade(db, row.raw_subject, grade, difficulty)
    if subject_by_grade_id is None:
        _fail(row, _subject_not_found_reason(db, row.raw_subject, grade, difficulty))
        return
    row.subject_by_grade_id = subject_by_grade_id

    teacher_id = _try_find_teacher(db, row.raw_teacher)
    if teacher_id is None:
        _fail(row, f"Учитель «{row.raw_teacher}» не найден в БД")
        return
    row.teacher_id = teacher_id

    try:
        hours = int(row.raw_hours)
    except ValueError:
        hours = 0
    if hours <= 0 or hours > 99:
        _fail(row, f"Некорректные часы «{row.raw_hours}»")
        return
    row.hours = hours

    subgroup_text = row.raw_subgroup.strip()
    if subgroup_text in ("", "-"):
        row.subgroup = None
    elif subgroup_text in ("1", "2"):
        row.subgroup = int(subgroup_text)
    else:
        _fail(row, f"Подгруппа: допустимы 1, 2 или пусто (получено «{subgroup_text}»)")
        return

    duplicate = db.exists(
        "SELECT COUNT(*) FROM workload WHERE class_id = ? AND subject_by_grade_id = ? AND subgroup IS ?",
        (row.class_id, row.subject_by_grade_id, row.subgroup),
    )
    if duplicate:
        row.status = "duplicate"
        row.status_text = "⊘ Уже существует (пропустим)"
        return

    row.status = "ok"
    row.status_text = "✓ Готово к импорту"


def parse_file(
    db: Database,
    path: str | Path,
    on_progress: Callable[[int, int], None] | None = None,
) -> list[ImportRow]:
    """Читает первый лист .xlsx начиная со 2-й строки (1-я — заголовок) и
    валидирует каждую непустую строку против текущего состояния БД.
    Строки, где пусты и класс, и предмет, пропускаются молча.

    on_progress(обработано, всего), если задан, вызывается после каждой
    строки листа — большие файлы валидируются построчными запросами к БД
    и заметно не мгновенны, UI использует это для индикатора прогресса."""
    workbook = load_workbook(path, data_only=True)
    sheet = workbook.worksheets[0]
    total = max(sheet.max_row - 1, 0)

    rows: list[ImportRow] = []
    for processed, (line_number, values) in enumerate(
        enumerate(sheet.iter_rows(min_row=2, max_col=6, values_only=True), start=2),
        start=1,
    ):
        raw_class, raw_subject, raw_difficulty, raw_teacher, raw_hours, raw_subgroup = (
            _cell_str(v) for v in values
        )
        if raw_class or raw_subject:
            row = ImportRow(
                line_number=line_number,
                raw_class=raw_class,
                raw_subject=raw_subject,
                raw_difficulty=raw_difficulty,
                raw_teacher=raw_teacher,
                raw_hours=raw_hours,
                raw_subgroup=raw_subgroup,
            )
            _validate(db, row)
            rows.append(row)
        if on_progress is not None:
            on_progress(processed, total)
    return rows


def import_rows(
    db: Database,
    rows: list[ImportRow],
    on_progress: Callable[[int, int], None] | None = None,
) -> tuple[int, int]:
    """Импортирует все строки со статусом "ok" через add_workload().
    Статус каждой строки обновляется на месте ("imported"/"error"),
    как и в оригинале, чтобы UI могло перерисовать тот же предпросмотр.

    on_progress(обработано, всего) — см. parse_file().

    Returns:
        (импортировано, пропущено из-за ошибки на самом импорте).
    """
    imported = skipped = 0
    total = len(rows)
    for processed, row in enumerate(rows, start=1):
        if row.status == "ok":
            try:
                add_workload(
                    db,
                    teacher_id=row.teacher_id,
                    class_id=row.class_id,
                    subject_by_grade_id=row.subject_by_grade_id,
                    hours_per_week=row.hours,
                    subgroup=Subgroup(row.subgroup) if row.subgroup is not None else None,
                )
                row.status = "imported"
                row.status_text = "✓ Импортировано"
                imported += 1
            except SchedulyError as exc:
                row.status = "error"
                row.status_text = f"✗ {exc}"
                skipped += 1
        if on_progress is not None:
            on_progress(processed, total)
    return imported, skipped


_TEMPLATE_HEADERS = ["Класс", "Предмет", "Сложность", "Учитель", "Часов/нед", "Подгруппа"]
_TEMPLATE_EXAMPLES: list[tuple[object, ...]] = [
    ("5А", "Математика", 2, "Иванов И.И.", 3, ""),
    ("5А", "Русский язык", 1, "Петрова А.В.", 4, ""),
    ("5Б", "Математика", 2, "Иванов И.И.", 3, ""),
    ("10А", "Информатика", 3, "Сидоров К.М.", 2, "1"),
    ("10А", "Информатика", 3, "Сидоров К.М.", 2, "2"),
]
_TEMPLATE_COLUMN_WIDTHS = [8, 22, 12, 22, 12, 12]
_TEMPLATE_TIPS = [
    "Класс       — название класса: 5А, 10Б и т.д. (буква кириллицей, регистр не важен)",
    "Предмет     — точное название из справочника Предметы (регистр не важен)",
    "Сложность   — числовое значение (например: 1, 2, 3)",
    "Учитель     — ФИО полностью: «Иванов Иван Иванович»",
    "              или сокращённо: «Иванов И.И.» или «Иванов И. И.»",
    "Часов/нед   — целое число (например: 2, 3, 4)",
    "Подгруппа   — 1, 2 или пусто (пусто = весь класс)",
    "",
    "Строки с незнакомыми данными будут отмечены красным в предпросмотре.",
    "Дубли (уже существующие записи) будут отмечены жёлтым и пропущены.",
    "Строка 1 (заголовок) всегда пропускается.",
]


def create_template(file_path: str | Path) -> None:
    """Создаёт шаблон .xlsx для импорта нагрузки: лист «Нагрузка» с
    заголовками и примерами + лист «Инструкция»."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Нагрузка"

    header_font = Font(bold=True)
    header_fill = PatternFill("solid", fgColor="B0C4DE")
    for col, text in enumerate(_TEMPLATE_HEADERS, start=1):
        cell = sheet.cell(row=1, column=col, value=text)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")

    for row_index, example in enumerate(_TEMPLATE_EXAMPLES, start=2):
        for col, value in enumerate(example, start=1):
            sheet.cell(row=row_index, column=col, value=value)

    for col, width in enumerate(_TEMPLATE_COLUMN_WIDTHS, start=1):
        sheet.column_dimensions[get_column_letter(col)].width = width

    help_sheet = workbook.create_sheet("Инструкция")
    title_cell = help_sheet.cell(row=1, column=1, value="ФОРМАТ ФАЙЛА")
    title_cell.font = Font(bold=True, size=14)
    for offset, tip in enumerate(_TEMPLATE_TIPS, start=2):
        help_sheet.cell(row=offset, column=1, value=tip)
    help_sheet.column_dimensions["A"].width = 75

    workbook.save(file_path)
