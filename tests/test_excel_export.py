import sqlite3
from pathlib import Path

import openpyxl

from scheduly.db.connection import Database
from scheduly.services.excel_export import export_schedule


def test_export_creates_one_sheet_per_class_plus_summary(db: Database, tmp_path: Path) -> None:
    out = tmp_path / "schedule.xlsx"
    export_schedule(db, out)

    workbook = openpyxl.load_workbook(out)
    class_count = db.scalar("SELECT COUNT(*) FROM classes")
    assert len(workbook.sheetnames) == class_count + 1
    assert workbook.sheetnames[0] == "Всё расписание"


def test_summary_sheet_header_row(db: Database, tmp_path: Path) -> None:
    out = tmp_path / "schedule.xlsx"
    export_schedule(db, out)

    ws = openpyxl.load_workbook(out)["Всё расписание"]
    assert ws["A1"].value == "Школьное расписание"
    assert [ws.cell(row=4, column=c).value for c in range(1, 8)] == [
        "Класс", "Урок", "Понедельник", "Вторник", "Среда", "Четверг", "Пятница",
    ]


def test_class_sheet_contains_a_real_lesson(db: Database, tmp_path: Path) -> None:
    out = tmp_path / "schedule.xlsx"
    export_schedule(db, out)

    workbook = openpyxl.load_workbook(out)
    class_name = workbook.sheetnames[1]
    ws = workbook[class_name]
    values = [ws.cell(row=r, column=c).value for r in range(4, 12) for c in range(2, 7)]
    assert any(v for v in values)


def test_conflicting_cell_is_highlighted_and_lessons_are_stacked(db: Database, tmp_path: Path) -> None:
    lesson = db.query_one("SELECT * FROM schedule LIMIT 1")
    other_workload_id = db.scalar(
        "SELECT id FROM workload WHERE id != ? LIMIT 1", (lesson["workload_id"],)
    )

    # Триггер trg_prevent_double_booking мешал бы это сделать через
    # публичный сервис — здесь он специально снят, чтобы получить на
    # тестовой БД синтетический конфликт (в реальных seed-данных
    # согласованное расписание конфликтов не содержит).
    conn = sqlite3.connect(db.path)
    conn.execute("DROP TRIGGER trg_prevent_double_booking")
    conn.execute(
        """
        INSERT INTO schedule (workload_id, classroom_id, day_of_week_id, lesson_number_id, week_parity)
        VALUES (?, ?, ?, ?, 0)
        """,
        (other_workload_id, lesson["classroom_id"], lesson["day_of_week_id"], lesson["lesson_number_id"]),
    )
    conn.commit()
    conn.close()
    assert db.scalar("SELECT COUNT(*) FROM conflicts_view") == 1

    out = tmp_path / "schedule.xlsx"
    export_schedule(db, out)

    class_id = db.scalar("SELECT class_id FROM workload WHERE id = ?", (lesson["workload_id"],))
    class_name = db.scalar(
        """
        SELECT CAST(gl.grade AS TEXT) || cl.letter FROM classes c
        JOIN grade_levels gl ON c.grade_level_id = gl.id
        JOIN class_letters cl ON c.letter_id = cl.id
        WHERE c.id = ?
        """,
        (class_id,),
    )
    lesson_number = db.scalar("SELECT number FROM lesson_numbers WHERE id = ?", (lesson["lesson_number_id"],))
    ws = openpyxl.load_workbook(out)[class_name]
    cell = ws.cell(row=lesson_number + 3, column=lesson["day_of_week_id"] + 1)

    assert "──" in cell.value
    assert cell.fill.fgColor.rgb == "00FFE0E0"
    assert cell.font.color.rgb == "00C00000"
