from unittest.mock import patch

from PySide6.QtWidgets import QMessageBox

from scheduly.db.connection import Database
from scheduly.ui.widgets.workload_tab import WorkloadTab

_ID_ROLE = 256  # Qt.ItemDataRole.UserRole


def _select_class(tab: WorkloadTab, class_name: str) -> None:
    index = next(i for i in range(tab._class_combo.count()) if tab._class_combo.itemText(i) == class_name)
    tab._class_combo.setCurrentIndex(index)


def test_loads_all_workload_rows_from_seed(qapp, db: Database) -> None:
    tab = WorkloadTab(db)
    assert tab._table.rowCount() == db.scalar("SELECT COUNT(*) FROM workload")


def test_selecting_class_filters_subjects_by_grade(qapp, db: Database) -> None:
    tab = WorkloadTab(db)
    unfiltered_count = tab._subject_combo.count()

    _select_class(tab, "5А")
    class_id = tab._class_combo.currentData()

    expected = db.scalar(
        "SELECT COUNT(*) FROM subjects_by_grade sbg "
        "JOIN classes c ON c.grade_level_id = sbg.grade_level_id "
        "WHERE c.id = ?",
        (class_id,),
    )
    assert tab._subject_combo.count() == expected
    assert tab._subject_combo.count() < unfiltered_count


def test_selecting_subject_suggests_most_used_teacher(qapp, db: Database) -> None:
    from scheduly.services import workload as workload_service

    tab = WorkloadTab(db)
    _select_class(tab, "5А")
    # После фильтрации по классу индекс 0 уже выбран по умолчанию — Qt
    # не эмитит currentIndexChanged на повторный тот же индекс, поэтому
    # вызываем обработчик напрямую, как и сам Qt сделал бы при реальном
    # пользовательском выборе другого предмета.
    tab._on_subject_changed(tab._subject_combo.currentIndex())

    subject_by_grade_id = tab._subject_combo.currentData()
    expected_teacher = workload_service.suggest_teacher_for_subject(db, subject_by_grade_id)

    assert tab._teacher_combo.currentData() == expected_teacher


def test_add_creates_workload_row_and_keeps_form_filled(qapp, db: Database) -> None:
    tab = WorkloadTab(db)
    _select_class(tab, "5А")
    class_id = tab._class_combo.currentData()

    free_index = next(
        i for i in range(tab._subject_combo.count())
        if db.query_one(
            "SELECT 1 FROM workload WHERE class_id = ? AND subject_by_grade_id = ? AND subgroup IS NULL",
            (class_id, tab._subject_combo.itemData(i)),
        ) is None
    )
    tab._subject_combo.setCurrentIndex(free_index)
    subject_by_grade_id = tab._subject_combo.currentData()
    teacher_id = tab._teacher_combo.currentData()
    before = tab._table.rowCount()

    tab._hours_spin.setValue(3)
    with patch.object(QMessageBox, "warning") as warning:
        tab._on_add_clicked()

    warning.assert_not_called()
    assert tab._table.rowCount() == before + 1
    assert db.query_one(
        "SELECT * FROM workload WHERE class_id = ? AND subject_by_grade_id = ? AND teacher_id = ?",
        (class_id, subject_by_grade_id, teacher_id),
    ) is not None
    # поля не сбрасываются
    assert tab._class_combo.currentData() == class_id
    assert tab._hours_spin.value() == 3


def test_add_duplicate_shows_warning_and_does_not_duplicate_row(qapp, db: Database) -> None:
    tab = WorkloadTab(db)
    existing = db.query_one("SELECT * FROM workload WHERE subgroup IS NULL LIMIT 1")
    class_name = db.scalar(
        "SELECT CAST(gl.grade AS TEXT) || cl.letter FROM classes c "
        "JOIN grade_levels gl ON c.grade_level_id = gl.id JOIN class_letters cl ON c.letter_id = cl.id "
        "WHERE c.id = ?",
        (existing["class_id"],),
    )
    _select_class(tab, class_name)
    subject_index = tab._subject_combo.findData(existing["subject_by_grade_id"])
    tab._subject_combo.setCurrentIndex(subject_index)
    before = tab._table.rowCount()

    with patch.object(QMessageBox, "warning") as warning:
        tab._on_add_clicked()

    warning.assert_called_once()
    assert "уже существует" in warning.call_args[0][2]
    assert tab._table.rowCount() == before


def test_add_with_zero_hours_shows_warning(qapp, db: Database) -> None:
    tab = WorkloadTab(db)
    tab._hours_spin.setValue(0)
    with patch.object(QMessageBox, "warning") as warning:
        tab._on_add_clicked()
    warning.assert_called_once()
    assert "часов" in warning.call_args[0][2].lower()


def test_add_without_class_selected_shows_warning(qapp, db: Database) -> None:
    tab = WorkloadTab(db)
    tab._class_combo.setCurrentIndex(-1)
    with patch.object(QMessageBox, "warning") as warning:
        tab._on_add_clicked()
    warning.assert_called_once()


def test_delete_removes_row_and_cascades_schedule(qapp, db: Database) -> None:
    tab = WorkloadTab(db)
    busiest = db.query_one(
        "SELECT workload_id, COUNT(*) c FROM schedule s "
        "JOIN workload w ON s.workload_id = w.id GROUP BY workload_id ORDER BY c DESC LIMIT 1"
    )
    row = next(r for r in range(tab._table.rowCount()) if tab._table.item(r, 0).data(_ID_ROLE) == busiest["workload_id"])
    tab._table.setCurrentCell(row, 0)
    before = tab._table.rowCount()

    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
        tab._on_delete_clicked()

    assert tab._table.rowCount() == before - 1
    assert db.query_one("SELECT * FROM workload WHERE id = ?", (busiest["workload_id"],)) is None
    assert db.scalar("SELECT COUNT(*) FROM schedule WHERE workload_id = ?", (busiest["workload_id"],)) == 0


def test_delete_declined_keeps_row(qapp, db: Database) -> None:
    tab = WorkloadTab(db)
    workload_id = tab._table.item(0, 0).data(_ID_ROLE)
    tab._table.setCurrentCell(0, 0)
    before = tab._table.rowCount()

    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
        tab._on_delete_clicked()

    assert tab._table.rowCount() == before
    assert db.query_one("SELECT * FROM workload WHERE id = ?", (workload_id,)) is not None


def test_double_click_prefills_form_from_row(qapp, db: Database) -> None:
    tab = WorkloadTab(db)
    existing = db.query_one("SELECT * FROM workload LIMIT 1")
    row = next(r for r in range(tab._table.rowCount()) if tab._table.item(r, 0).data(_ID_ROLE) == existing["id"])

    tab._on_row_double_clicked(row, 0)

    assert tab._class_combo.currentData() == existing["class_id"]
    assert tab._subject_combo.currentData() == existing["subject_by_grade_id"]
    assert tab._teacher_combo.currentData() == existing["teacher_id"]
    assert tab._hours_spin.value() == existing["hours_per_week"]
    assert tab._subgroup_combo.currentIndex() == (existing["subgroup"] or 0)


def test_search_highlights_matching_rows_and_clears_on_empty(qapp, db: Database) -> None:
    tab = WorkloadTab(db)
    tab._search_edit.setText("5А")
    gold_rows = sum(
        1 for r in range(tab._table.rowCount())
        if tab._table.item(r, 0).background().color().name() == "#ffd700"
    )
    assert gold_rows > 0
    assert "Найдено" in tab._search_hint.text()

    tab._search_edit.setText("")
    gold_rows_after = sum(
        1 for r in range(tab._table.rowCount())
        if tab._table.item(r, 0).background().color().name() == "#ffd700"
    )
    assert gold_rows_after == 0
    assert tab._search_hint.text() == ""


def test_search_no_match_shows_not_found_hint(qapp, db: Database) -> None:
    tab = WorkloadTab(db)
    tab._search_edit.setText("совершенно точно нет такого текста нигде")
    assert tab._search_hint.text() == "Не найдено"


def test_search_dim_color_differs_between_themes(qapp, db: Database) -> None:
    from scheduly.ui import theme

    theme.apply_theme(qapp, theme.Theme.DARK)
    tab = WorkloadTab(db)
    tab._search_edit.setText("5А")
    tab._apply_search_highlight()
    dark_dim = next(
        tab._table.item(r, 1).foreground().color()
        for r in range(tab._table.rowCount())
        if tab._table.item(r, 0).background().color().name() != "#ffd700"
    )

    theme.apply_theme(qapp, theme.Theme.LIGHT)
    tab._apply_search_highlight()
    light_dim = next(
        tab._table.item(r, 1).foreground().color()
        for r in range(tab._table.rowCount())
        if tab._table.item(r, 0).background().color().name() != "#ffd700"
    )

    assert dark_dim != light_dim
