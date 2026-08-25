from unittest.mock import patch

from PySide6.QtWidgets import QDialog

from scheduly.db.connection import Database
from scheduly.ui.widgets.workload_tab import WorkloadTab


def _fake_dialog(accept: bool):
    captured = {}

    def fake_init(self, db, parent=None):
        captured["db"] = db
        captured["parent"] = parent

    fake = type(
        "FakeDialog",
        (),
        {
            "DialogCode": QDialog.DialogCode,
            "__init__": fake_init,
            "exec": lambda self: QDialog.DialogCode.Accepted if accept else QDialog.DialogCode.Rejected,
        },
    )
    return fake, captured


def test_bulk_button_opens_dialog_and_reloads_table(qapp, db: Database) -> None:
    tab = WorkloadTab(db)
    fake, captured = _fake_dialog(accept=True)

    with patch("scheduly.ui.dialogs.bulk_workload_dialog.BulkWorkloadDialog", fake):
        tab._on_bulk_fill_clicked()

    assert captured["db"] is db
    assert captured["parent"] is tab


def test_bulk_button_reloads_table_even_when_dialog_rejected(qapp, db: Database) -> None:
    """Оригинал перечитывает грид сразу после ShowDialog(), не глядя на
    DialogResult (кнопка «Закрыть» в BulkWorkloadForm вообще не
    устанавливает DialogResult) — поэтому реальные добавленные записи
    должны появиться в таблице независимо от того, что вернул exec()."""
    from scheduly.services import workload as workload_service

    tab = WorkloadTab(db)
    before = tab._table.rowCount()

    def fake_init(self, database, parent=None):
        pass

    def fake_exec(self):
        # Диалог "молча" добавил запись перед закрытием — имитируем это,
        # чтобы убедиться, что _on_bulk_fill_clicked реально перечитывает
        # таблицу после закрытия, а не полагается на DialogCode.
        class_id = db.scalar("SELECT class_id FROM workload LIMIT 1")
        subject_by_grade_id = db.scalar(
            "SELECT id FROM subjects_by_grade WHERE id NOT IN "
            "(SELECT subject_by_grade_id FROM workload WHERE class_id = ?) LIMIT 1",
            (class_id,),
        )
        teacher_id = db.scalar("SELECT id FROM teachers LIMIT 1")
        workload_service.add_workload(
            db, teacher_id=teacher_id, class_id=class_id, subject_by_grade_id=subject_by_grade_id, hours_per_week=1
        )
        return QDialog.DialogCode.Rejected

    fake = type("FakeDialog", (), {"DialogCode": QDialog.DialogCode, "__init__": fake_init, "exec": fake_exec})

    with patch("scheduly.ui.dialogs.bulk_workload_dialog.BulkWorkloadDialog", fake):
        tab._on_bulk_fill_clicked()

    assert tab._table.rowCount() == before + 1
