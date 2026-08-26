from pathlib import Path

from openpyxl import Workbook

from scheduly.db.connection import Database
from scheduly.services.excel_import import create_template, import_rows, parse_file


def _sample_workload_row(db: Database) -> dict:
    row = db.query_one(
        """
        SELECT gl.grade, cll.letter, sub.name AS subject, d.value AS difficulty,
               t.id AS teacher_id, t.last_name, t.first_name, t.patronymic
        FROM subjects_by_grade sbg
        JOIN subjects sub        ON sbg.subject_id = sub.id
        JOIN grade_levels gl     ON sbg.grade_level_id = gl.id
        JOIN difficulty_levels d ON sbg.difficulty_id = d.id
        JOIN classes cl          ON cl.grade_level_id = gl.id
        JOIN class_letters cll   ON cl.letter_id = cll.id
        JOIN teachers t ON 1 = 1
        LIMIT 1
        """
    )
    return dict(row)


def _write_xlsx(tmp_path: Path, rows: list[tuple]) -> Path:
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["Класс", "Предмет", "Сложность", "Учитель", "Часов/нед", "Подгруппа"])
    for row in rows:
        sheet.append(list(row))
    path = tmp_path / "workload.xlsx"
    workbook.save(path)
    return path


def test_create_template_has_two_sheets_with_examples(tmp_path: Path) -> None:
    path = tmp_path / "template.xlsx"
    create_template(path)

    from openpyxl import load_workbook

    workbook = load_workbook(path)
    assert workbook.sheetnames == ["Нагрузка", "Инструкция"]
    assert workbook["Нагрузка"]["A1"].value == "Класс"
    assert workbook["Нагрузка"]["A2"].value == "5А"


def test_parse_file_skips_blank_rows(db: Database, tmp_path: Path) -> None:
    sample = _sample_workload_row(db)
    class_name = f"{sample['grade']}{sample['letter']}"
    teacher = f"{sample['last_name']} {sample['first_name']} {sample['patronymic']}"
    path = _write_xlsx(
        tmp_path,
        [
            (class_name, sample["subject"], sample["difficulty"], teacher, 2, "1"),
            ("", "", "", "", "", ""),
        ],
    )
    rows = parse_file(db, path)
    assert len(rows) == 1


def test_parse_file_detects_existing_workload_as_duplicate(db: Database, tmp_path: Path) -> None:
    row = db.query_one("SELECT * FROM workload WHERE subgroup IS NULL LIMIT 1")
    class_row = db.query_one(
        """
        SELECT CAST(gl.grade AS TEXT) || cll.letter AS name FROM classes cl
        JOIN grade_levels gl   ON cl.grade_level_id = gl.id
        JOIN class_letters cll ON cl.letter_id = cll.id
        WHERE cl.id = ?
        """,
        (row["class_id"],),
    )
    subj = db.query_one(
        """
        SELECT sub.name AS subject, d.value AS difficulty FROM subjects_by_grade sbg
        JOIN subjects sub ON sbg.subject_id = sub.id
        JOIN difficulty_levels d ON sbg.difficulty_id = d.id
        WHERE sbg.id = ?
        """,
        (row["subject_by_grade_id"],),
    )
    teacher = db.query_one("SELECT * FROM teachers WHERE id = ?", (row["teacher_id"],))
    teacher_name = f"{teacher['last_name']} {teacher['first_name']} {teacher['patronymic']}"

    path = _write_xlsx(tmp_path, [(class_row["name"], subj["subject"], subj["difficulty"], teacher_name, 2, "")])
    parsed = parse_file(db, path)
    assert parsed[0].status == "duplicate"


def test_parse_file_matches_teacher_by_short_name(db: Database, tmp_path: Path) -> None:
    sample = _sample_workload_row(db)
    class_name = f"{sample['grade']}{sample['letter']}"
    short_name = f"{sample['last_name']} {sample['first_name'][0]}.{sample['patronymic'][0]}."
    path = _write_xlsx(
        tmp_path,
        [(class_name, sample["subject"], sample["difficulty"], short_name, 2, "2")],
    )
    rows = parse_file(db, path)
    assert rows[0].teacher_id == sample["teacher_id"]


def test_parse_file_reports_specific_error_reasons(db: Database, tmp_path: Path) -> None:
    sample = _sample_workload_row(db)
    class_name = f"{sample['grade']}{sample['letter']}"
    teacher = f"{sample['last_name']} {sample['first_name']} {sample['patronymic']}"
    path = _write_xlsx(
        tmp_path,
        [
            ("99Я", sample["subject"], sample["difficulty"], teacher, 2, ""),
            (class_name, "НесуществующийПредмет", 1, teacher, 2, ""),
            (class_name, sample["subject"], sample["difficulty"], "Неизвестный Учителевич", 2, ""),
            (class_name, sample["subject"], sample["difficulty"], teacher, 0, ""),
            (class_name, sample["subject"], sample["difficulty"], teacher, 2, "3"),
        ],
    )
    rows = parse_file(db, path)
    assert [r.status for r in rows] == ["error"] * 5
    assert "не найден в БД" in rows[0].status_text  # класс
    assert "справочнике Предметы" in rows[1].status_text
    assert "Учитель" in rows[2].status_text
    assert "часы" in rows[3].status_text
    assert "Подгруппа" in rows[4].status_text


def test_import_rows_only_imports_ok_status_and_updates_it(db: Database, tmp_path: Path) -> None:
    sample = _sample_workload_row(db)
    class_name = f"{sample['grade']}{sample['letter']}"
    teacher = f"{sample['last_name']} {sample['first_name']} {sample['patronymic']}"
    path = _write_xlsx(
        tmp_path,
        [(class_name, sample["subject"], sample["difficulty"], teacher, 2, "1")],
    )
    rows = parse_file(db, path)
    assert rows[0].status == "ok"

    imported, skipped = import_rows(db, rows)
    assert (imported, skipped) == (1, 0)
    assert rows[0].status == "imported"
    assert db.exists(
        "SELECT COUNT(*) FROM workload WHERE class_id = ? AND subject_by_grade_id = ? AND subgroup = 1",
        (rows[0].class_id, rows[0].subject_by_grade_id),
    )


def test_parse_file_reports_progress_per_row(db: Database, tmp_path: Path) -> None:
    sample = _sample_workload_row(db)
    class_name = f"{sample['grade']}{sample['letter']}"
    teacher = f"{sample['last_name']} {sample['first_name']} {sample['patronymic']}"
    path = _write_xlsx(
        tmp_path,
        [
            (class_name, sample["subject"], sample["difficulty"], teacher, 2, "1"),
            (class_name, sample["subject"], sample["difficulty"], teacher, 2, "2"),
            ("", "", "", "", "", ""),
        ],
    )
    calls: list[tuple[int, int]] = []
    parse_file(db, path, on_progress=lambda current, total: calls.append((current, total)))

    assert calls == [(1, 3), (2, 3), (3, 3)]


def test_import_rows_reports_progress_per_row(db: Database, tmp_path: Path) -> None:
    sample = _sample_workload_row(db)
    class_name = f"{sample['grade']}{sample['letter']}"
    teacher = f"{sample['last_name']} {sample['first_name']} {sample['patronymic']}"
    path = _write_xlsx(
        tmp_path,
        [
            (class_name, sample["subject"], sample["difficulty"], teacher, 2, "1"),
            (class_name, sample["subject"], sample["difficulty"], teacher, 2, "2"),
        ],
    )
    rows = parse_file(db, path)
    assert [r.status for r in rows] == ["ok", "ok"]

    calls: list[tuple[int, int]] = []
    import_rows(db, rows, on_progress=lambda current, total: calls.append((current, total)))

    assert calls == [(1, 2), (2, 2)]
