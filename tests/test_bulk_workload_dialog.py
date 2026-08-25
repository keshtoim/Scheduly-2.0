from PySide6.QtCore import Qt

from scheduly.db.connection import Database
from scheduly.ui.dialogs.bulk_workload_dialog import BulkWorkloadDialog


def _select_grade(dlg: BulkWorkloadDialog, grade: str) -> None:
    dlg._grade_combo.setCurrentIndex(dlg._grade_combo.findText(grade))


def _first_free_subject_index(db: Database, dlg: BulkWorkloadDialog, class_ids: list[int]) -> int:
    for i in range(dlg._subject_combo.count()):
        sbg = dlg._subject_combo.itemData(i)
        dup = any(
            db.query_one(
                "SELECT 1 FROM workload WHERE class_id = ? AND subject_by_grade_id = ? AND subgroup IS NULL",
                (class_id, sbg),
            )
            for class_id in class_ids
        )
        if not dup:
            return i
    raise AssertionError("не нашлось свободного предмета для проверки")


def test_loads_all_classes_and_subjects(qapp, db: Database) -> None:
    dlg = BulkWorkloadDialog(db)
    assert dlg._class_list.count() == db.scalar("SELECT COUNT(*) FROM classes")
    assert dlg._subject_combo.count() == db.scalar("SELECT COUNT(*) FROM subjects_by_grade")


def test_selecting_grade_filters_subjects_and_checks_matching_classes(qapp, db: Database) -> None:
    dlg = BulkWorkloadDialog(db)
    unfiltered = dlg._subject_combo.count()

    _select_grade(dlg, "5")

    assert dlg._subject_combo.count() < unfiltered
    checked = {
        dlg._class_list.item(i).text()
        for i in range(dlg._class_list.count())
        if dlg._class_list.item(i).checkState() == Qt.CheckState.Checked
    }
    expected = {c["class_name"] for c in dlg._classes if c["grade"] == 5}
    assert checked == expected


def test_selecting_all_grades_shows_full_subject_list(qapp, db: Database) -> None:
    dlg = BulkWorkloadDialog(db)
    _select_grade(dlg, "5")
    _select_grade(dlg, "Все")
    assert dlg._subject_combo.count() == db.scalar("SELECT COUNT(*) FROM subjects_by_grade")


def test_select_all_and_clear_all_buttons(qapp, db: Database) -> None:
    dlg = BulkWorkloadDialog(db)
    dlg._set_all_checked(True)
    assert len(dlg._checked_class_ids()) == dlg._class_list.count()
    dlg._set_all_checked(False)
    assert len(dlg._checked_class_ids()) == 0


def test_add_without_teacher_shows_status(qapp, db: Database) -> None:
    dlg = BulkWorkloadDialog(db)
    dlg._teacher_combo.setCurrentIndex(-1)
    dlg._on_add_clicked()
    assert dlg._status_label.text() == "Выберите учителя и предмет."


def test_add_without_checked_classes_shows_status(qapp, db: Database) -> None:
    dlg = BulkWorkloadDialog(db)
    dlg._on_add_clicked()
    assert dlg._status_label.text() == "Отметьте хотя бы один класс."


def test_add_with_zero_hours_shows_status(qapp, db: Database) -> None:
    dlg = BulkWorkloadDialog(db)
    dlg._set_all_checked(True)
    dlg._hours_spin.setValue(0)
    dlg._on_add_clicked()
    assert dlg._status_label.text() == "Укажите часов в неделю (целое > 0)."


def test_add_creates_workload_for_each_checked_class(qapp, db: Database) -> None:
    dlg = BulkWorkloadDialog(db)
    _select_grade(dlg, "5")
    class_ids = [c["id"] for c in dlg._classes if c["grade"] == 5]
    free_index = _first_free_subject_index(db, dlg, class_ids)
    dlg._subject_combo.setCurrentIndex(free_index)
    subject_by_grade_id = dlg._subject_combo.currentData()
    teacher_id = dlg._teacher_combo.currentData()

    dlg._on_add_clicked()

    assert dlg._status_label.text() == f"Добавлено: {len(class_ids)}."
    for class_id in class_ids:
        assert db.query_one(
            "SELECT * FROM workload WHERE class_id = ? AND subject_by_grade_id = ? AND teacher_id = ?",
            (class_id, subject_by_grade_id, teacher_id),
        ) is not None


def test_add_skips_duplicates_and_reports_count(qapp, db: Database) -> None:
    dlg = BulkWorkloadDialog(db)
    _select_grade(dlg, "5")
    # Первый предмет в отфильтрованном списке — уже нагрузка у 5А и 5Б
    # с автоматически подставленным учителем (см. ручную проверку при
    # разработке), но чтобы не зависеть от порядка seed-данных, сначала
    # добавим сами, а потом попробуем ещё раз.
    class_ids = [c["id"] for c in dlg._classes if c["grade"] == 5]
    free_index = _first_free_subject_index(db, dlg, class_ids)
    dlg._subject_combo.setCurrentIndex(free_index)
    dlg._on_add_clicked()
    assert dlg._status_label.text() == f"Добавлено: {len(class_ids)}."

    dlg2 = BulkWorkloadDialog(db)
    _select_grade(dlg2, "5")
    dlg2._subject_combo.setCurrentIndex(dlg2._subject_combo.findData(dlg._subject_combo.currentData()))
    dlg2._teacher_combo.setCurrentIndex(dlg2._teacher_combo.findData(dlg._teacher_combo.currentData()))
    dlg2._on_add_clicked()

    assert dlg2._status_label.text() == f"Добавлено: 0. Пропущено (дубли): {len(class_ids)}."
