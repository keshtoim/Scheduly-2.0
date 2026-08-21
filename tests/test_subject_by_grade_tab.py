from unittest.mock import patch

from PySide6.QtWidgets import QDialog, QMessageBox

from scheduly.db.connection import Database
from scheduly.ui.widgets.subject_by_grade_tab import SubjectByGradeTab

_ID_ROLE = 256  # Qt.ItemDataRole.UserRole


def _row_for_link(tab: SubjectByGradeTab, link_id: int) -> int:
    return next(r for r in range(tab._table.rowCount()) if tab._table.item(r, 0).data(_ID_ROLE) == link_id)


def test_loads_all_links_from_seed(qapp, db: Database) -> None:
    tab = SubjectByGradeTab(db)
    assert tab._table.rowCount() == db.scalar("SELECT COUNT(*) FROM subjects_by_grade")


def test_add_new_link(qapp, db: Database) -> None:
    tab = SubjectByGradeTab(db)
    before = tab._table.rowCount()

    subject_id = db.scalar(
        "SELECT id FROM subjects WHERE id NOT IN "
        "(SELECT subject_id FROM subjects_by_grade WHERE grade_level_id = (SELECT id FROM grade_levels WHERE grade = 1))"
        " LIMIT 1"
    )
    tab._grade_combo.setCurrentIndex(tab._grade_combo.findText("1"))
    tab._subject_combo.setCurrentIndex(tab._subject_combo.findData(subject_id))
    tab._difficulty_spin.setValue(3)
    tab._on_add_clicked()

    assert tab._table.rowCount() == before + 1
    grade_id = db.scalar("SELECT id FROM grade_levels WHERE grade = 1")
    assert db.scalar(
        "SELECT COUNT(*) FROM subjects_by_grade WHERE subject_id = ? AND grade_level_id = ?",
        (subject_id, grade_id),
    ) == 1


def test_add_duplicate_link_is_blocked(qapp, db: Database) -> None:
    tab = SubjectByGradeTab(db)
    existing = db.query_one("SELECT * FROM subjects_by_grade LIMIT 1")
    grade = db.scalar("SELECT grade FROM grade_levels WHERE id = ?", (existing["grade_level_id"],))
    before = tab._table.rowCount()

    tab._grade_combo.setCurrentIndex(tab._grade_combo.findText(str(grade)))
    tab._subject_combo.setCurrentIndex(tab._subject_combo.findData(existing["subject_id"]))
    tab._difficulty_spin.setValue(5)

    with patch.object(QMessageBox, "warning") as warning:
        tab._on_add_clicked()

    warning.assert_called_once()
    assert tab._table.rowCount() == before


def test_add_with_no_selection_is_noop(qapp, db: Database) -> None:
    tab = SubjectByGradeTab(db)
    tab._grade_combo.setCurrentIndex(-1)
    before = tab._table.rowCount()
    tab._on_add_clicked()
    assert tab._table.rowCount() == before


def test_double_click_edits_link_in_place(qapp, db: Database) -> None:
    from scheduly.services import references

    tab = SubjectByGradeTab(db)
    link_id = tab._table.item(0, 0).data(_ID_ROLE)
    new_grade_id = db.scalar("SELECT id FROM grade_levels WHERE grade = 7")
    new_subject_id = db.scalar(
        "SELECT id FROM subjects WHERE id NOT IN "
        "(SELECT subject_id FROM subjects_by_grade WHERE grade_level_id = ?)",
        (new_grade_id,),
    )

    fake_dialog = type(
        "FakeDialog",
        (),
        {
            "DialogCode": QDialog.DialogCode,
            "__init__": lambda self, *a, **k: None,
            "exec": lambda self: QDialog.DialogCode.Accepted,
            "grade_level_id": new_grade_id,
            "subject_id": new_subject_id,
            "difficulty_value": 11,
        },
    )

    row = _row_for_link(tab, link_id)
    with patch(
        "scheduly.ui.dialogs.quick_edit_subject_by_grade_dialog.QuickEditSubjectByGradeDialog", fake_dialog
    ):
        tab._on_row_double_clicked(row, 0)

    updated = dict(db.query_one("SELECT * FROM subjects_by_grade WHERE id = ?", (link_id,)))
    assert updated["grade_level_id"] == new_grade_id
    assert updated["subject_id"] == new_subject_id
    difficulty = db.scalar("SELECT value FROM difficulty_levels WHERE id = ?", (updated["difficulty_id"],))
    assert difficulty == 11
    # editing did not touch the row count — this is an in-place update, not an insert
    assert tab._table.rowCount() == db.scalar("SELECT COUNT(*) FROM subjects_by_grade")


def test_double_click_edit_rejects_duplicate(qapp, db: Database) -> None:
    tab = SubjectByGradeTab(db)
    link_a, link_b = db.query("SELECT * FROM subjects_by_grade LIMIT 2")

    fake_dialog = type(
        "FakeDialog",
        (),
        {
            "DialogCode": QDialog.DialogCode,
            "__init__": lambda self, *a, **k: None,
            "exec": lambda self: QDialog.DialogCode.Accepted,
            "grade_level_id": link_b["grade_level_id"],
            "subject_id": link_b["subject_id"],
            "difficulty_value": 4,
        },
    )

    row = _row_for_link(tab, link_a["id"])
    with patch(
        "scheduly.ui.dialogs.quick_edit_subject_by_grade_dialog.QuickEditSubjectByGradeDialog", fake_dialog
    ), patch.object(QMessageBox, "warning") as warning:
        tab._on_row_double_clicked(row, 0)

    warning.assert_called_once()
    unchanged = dict(db.query_one("SELECT * FROM subjects_by_grade WHERE id = ?", (link_a["id"],)))
    assert unchanged["grade_level_id"] == link_a["grade_level_id"]
    assert unchanged["subject_id"] == link_a["subject_id"]


def test_delete_removes_link_without_workload(qapp, db: Database) -> None:
    from scheduly.services import references

    grade_id = db.scalar("SELECT id FROM grade_levels WHERE grade = 1")
    subject_id = db.scalar(
        "SELECT id FROM subjects WHERE id NOT IN "
        "(SELECT subject_id FROM subjects_by_grade WHERE grade_level_id = ?)",
        (grade_id,),
    )
    link_id = references.add_subject_by_grade(
        db, grade_level_id=grade_id, subject_id=subject_id, difficulty_value=2
    )

    tab = SubjectByGradeTab(db)
    before = tab._table.rowCount()
    row = _row_for_link(tab, link_id)
    tab._table.setCurrentCell(row, 0)

    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes), \
         patch.object(QMessageBox, "warning") as warning:
        tab._on_delete_clicked()

    warning.assert_not_called()
    assert tab._table.rowCount() == before - 1
    assert db.query_one("SELECT * FROM subjects_by_grade WHERE id = ?", (link_id,)) is None


def test_delete_blocked_when_link_used_in_workload(qapp, db: Database) -> None:
    tab = SubjectByGradeTab(db)
    used_id = db.scalar("SELECT subject_by_grade_id FROM workload LIMIT 1")
    before = tab._table.rowCount()
    row = _row_for_link(tab, used_id)
    tab._table.setCurrentCell(row, 0)

    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes), \
         patch.object(QMessageBox, "warning") as warning:
        tab._on_delete_clicked()

    warning.assert_called_once()
    assert tab._table.rowCount() == before
    assert db.query_one("SELECT * FROM subjects_by_grade WHERE id = ?", (used_id,)) is not None
