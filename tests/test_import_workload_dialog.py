from pathlib import Path
from unittest.mock import patch

from openpyxl import Workbook
from PySide6.QtWidgets import QDialog, QMessageBox, QProgressDialog

from scheduly.db.connection import Database
from scheduly.ui.dialogs.import_workload_dialog import ImportWorkloadDialog


def _build_mixed_workbook(db: Database, tmp_path: Path) -> Path:
    """Файл с одной валидной строкой (ok), одной дублирующей существующую
    нагрузку (duplicate) и одной с несуществующим классом (error)."""
    teacher = db.query_one("SELECT * FROM teachers LIMIT 1")
    existing = db.query_one(
        """
        SELECT w.*, gl.grade, cl.letter, sub.name AS subj, dl.value AS diff
        FROM workload w
        JOIN classes c ON w.class_id = c.id
        JOIN grade_levels gl ON c.grade_level_id = gl.id
        JOIN class_letters cl ON c.letter_id = cl.id
        JOIN subjects_by_grade sbg ON w.subject_by_grade_id = sbg.id
        JOIN subjects sub ON sbg.subject_id = sub.id
        JOIN difficulty_levels dl ON sbg.difficulty_id = dl.id
        WHERE w.subgroup IS NULL
        LIMIT 1
        """
    )
    existing_teacher = db.query_one("SELECT * FROM teachers WHERE id = ?", (existing["teacher_id"],))
    free = db.query_one(
        """
        SELECT c.id AS class_id, gl.grade, cl.letter, sub.name AS subj, dl.value AS diff
        FROM classes c
        JOIN grade_levels gl ON c.grade_level_id = gl.id
        JOIN class_letters cl ON c.letter_id = cl.id
        JOIN subjects_by_grade sbg ON sbg.grade_level_id = c.grade_level_id
        JOIN subjects sub ON sbg.subject_id = sub.id
        JOIN difficulty_levels dl ON sbg.difficulty_id = dl.id
        WHERE NOT EXISTS (
            SELECT 1 FROM workload w
            WHERE w.class_id = c.id AND w.subject_by_grade_id = sbg.id AND w.subgroup IS NULL
        )
        LIMIT 1
        """
    )

    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["Класс", "Предмет", "Сложность", "Учитель", "Часов/нед", "Подгруппа"])
    sheet.append([
        f"{free['grade']}{free['letter']}", free["subj"], free["diff"],
        f"{teacher['last_name']} {teacher['first_name']} {teacher['patronymic']}", 2, "",
    ])
    sheet.append([
        f"{existing['grade']}{existing['letter']}", existing["subj"], existing["diff"],
        f"{existing_teacher['last_name']} {existing_teacher['first_name'][0]}.{existing_teacher['patronymic'][0]}.",
        1, "",
    ])
    sheet.append(["99Я", "Несуществующий предмет", 5, "Пупкин П.П.", 1, ""])

    path = tmp_path / "mixed.xlsx"
    workbook.save(path)
    return path


def test_initial_state_shows_placeholder_and_disabled_button(qapp, db: Database) -> None:
    dlg = ImportWorkloadDialog(db)
    assert dlg._status_label.text() == "Откройте .xlsx файл для предпросмотра"
    assert not dlg._import_button.isEnabled()


def test_load_file_builds_colored_preview_with_correct_counts(qapp, db: Database, tmp_path: Path) -> None:
    from scheduly.ui import theme

    theme.apply_theme(qapp, theme.Theme.LIGHT)  # цвета предпросмотра зависят от темы
    path = _build_mixed_workbook(db, tmp_path)
    dlg = ImportWorkloadDialog(db)

    dlg.load_file(str(path))

    assert len(dlg._rows) == 3
    statuses = [row.status for row in dlg._rows]
    assert statuses == ["ok", "duplicate", "error"]
    assert "Готово: 1" in dlg._status_label.text()
    assert "Дублей: 1" in dlg._status_label.text()
    assert "Ошибок: 1" in dlg._status_label.text()
    assert dlg._import_button.isEnabled()
    assert dlg._import_button.text() == "▶  Импортировать 1 строк"

    assert dlg._table.item(0, 7).background().color().name() == "#f0fff0"
    assert dlg._table.item(1, 7).background().color().name() == "#ffffe0"
    assert dlg._table.item(2, 7).background().color().name() == "#ffe4e1"


def test_preview_colors_differ_between_themes(qapp, db: Database, tmp_path: Path) -> None:
    from scheduly.ui import theme

    path = _build_mixed_workbook(db, tmp_path)

    theme.apply_theme(qapp, theme.Theme.LIGHT)
    dlg_light = ImportWorkloadDialog(db)
    dlg_light.load_file(str(path))
    light_bg = dlg_light._table.item(0, 7).background().color()

    theme.apply_theme(qapp, theme.Theme.DARK)
    dlg_dark = ImportWorkloadDialog(db)
    dlg_dark.load_file(str(path))
    dark_bg = dlg_dark._table.item(0, 7).background().color()

    assert light_bg != dark_bg
    assert light_bg.lightness() > dark_bg.lightness()


def test_load_invalid_file_shows_error_and_keeps_rows_empty(qapp, db: Database, tmp_path: Path) -> None:
    bad_file = tmp_path / "bad.xlsx"
    bad_file.write_text("not actually an xlsx file")
    dlg = ImportWorkloadDialog(db)

    with patch.object(QMessageBox, "critical") as critical:
        dlg.load_file(str(bad_file))

    critical.assert_called_once()
    assert "Ошибка чтения файла" in critical.call_args[0][2]
    assert dlg._rows == []


def test_import_click_with_no_valid_rows_is_noop(qapp, db: Database) -> None:
    dlg = ImportWorkloadDialog(db)
    with patch.object(QMessageBox, "information") as info:
        dlg._on_import_clicked()
    info.assert_not_called()
    assert dlg.result() != QDialog.DialogCode.Accepted


def test_import_click_imports_ok_rows_and_accepts_dialog(qapp, db: Database, tmp_path: Path) -> None:
    path = _build_mixed_workbook(db, tmp_path)
    dlg = ImportWorkloadDialog(db)
    dlg.load_file(str(path))
    before = db.scalar("SELECT COUNT(*) FROM workload")

    with patch.object(QMessageBox, "information") as info:
        dlg._on_import_clicked()

    after = db.scalar("SELECT COUNT(*) FROM workload")
    assert after == before + 1
    assert dlg.result() == QDialog.DialogCode.Accepted
    info.assert_called_once()
    assert "Добавлено записей: 1" in info.call_args[0][2]

    statuses = [row.status for row in dlg._rows]
    assert statuses == ["imported", "duplicate", "error"]
    assert "Готово: 0" in dlg._status_label.text()


def test_import_click_does_not_accept_when_nothing_imported(qapp, db: Database, tmp_path: Path) -> None:
    """Все три строки — дубли/ошибки, ok-строк нет вовсе; кнопка была бы
    задизейблена в реальном UI, но проверяем сам метод на случай прямого
    вызова (например, из другого места)."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["Класс", "Предмет", "Сложность", "Учитель", "Часов/нед", "Подгруппа"])
    sheet.append(["99Я", "Несуществующий", 5, "Пупкин П.П.", 1, ""])
    path = tmp_path / "only_errors.xlsx"
    workbook.save(path)

    dlg = ImportWorkloadDialog(db)
    dlg.load_file(str(path))
    assert not dlg._import_button.isEnabled()

    with patch.object(QMessageBox, "information") as info:
        dlg._on_import_clicked()

    info.assert_not_called()
    assert dlg.result() != QDialog.DialogCode.Accepted


def test_template_button_creates_file_and_shows_confirmation(qapp, db: Database, tmp_path: Path) -> None:
    out_path = tmp_path / "template.xlsx"
    dlg = ImportWorkloadDialog(db)

    with patch("PySide6.QtWidgets.QFileDialog.getSaveFileName", return_value=(str(out_path), "")), \
         patch.object(QMessageBox, "information") as info:
        dlg._on_template_clicked()

    assert out_path.exists()
    info.assert_called_once()


def test_make_progress_callback_advances_the_dialog(qapp, db: Database) -> None:
    """Индикатор прогресса для больших файлов (parse_file/import_rows
    получают on_progress построчно) — сам callback реально двигает
    QProgressDialog, а не просто существует."""
    dlg = ImportWorkloadDialog(db)

    progress, on_progress = dlg._make_progress("Читаем файл...")
    on_progress(1, 3)
    assert (progress.value(), progress.maximum()) == (1, 3)
    on_progress(3, 3)
    assert (progress.value(), progress.maximum()) == (3, 3)
    progress.close()


def test_load_file_closes_progress_dialog_when_done(qapp, db: Database, tmp_path: Path) -> None:
    seen: list[QProgressDialog] = []
    original = ImportWorkloadDialog._make_progress

    def spying_make_progress(self, label):
        progress, on_progress = original(self, label)
        seen.append(progress)
        return progress, on_progress

    path = _build_mixed_workbook(db, tmp_path)
    dlg = ImportWorkloadDialog(db)

    with patch.object(ImportWorkloadDialog, "_make_progress", spying_make_progress):
        dlg.load_file(str(path))

    assert len(seen) == 1
    assert not seen[0].isVisible()


def test_import_click_closes_progress_dialog_when_done(qapp, db: Database, tmp_path: Path) -> None:
    seen: list[QProgressDialog] = []
    original = ImportWorkloadDialog._make_progress

    def spying_make_progress(self, label):
        progress, on_progress = original(self, label)
        seen.append(progress)
        return progress, on_progress

    path = _build_mixed_workbook(db, tmp_path)
    dlg = ImportWorkloadDialog(db)
    dlg.load_file(str(path))

    with patch.object(ImportWorkloadDialog, "_make_progress", spying_make_progress), \
         patch.object(QMessageBox, "information"):
        dlg._on_import_clicked()

    assert len(seen) == 1
    assert not seen[0].isVisible()
    assert dlg.result() == QDialog.DialogCode.Accepted


def test_template_button_cancelled_dialog_does_nothing(qapp, db: Database, tmp_path: Path) -> None:
    dlg = ImportWorkloadDialog(db)
    with patch("PySide6.QtWidgets.QFileDialog.getSaveFileName", return_value=("", "")), \
         patch.object(QMessageBox, "information") as info:
        dlg._on_template_clicked()
    info.assert_not_called()
