from unittest.mock import patch

from PySide6.QtWidgets import QDialog

from scheduly.db.connection import Database
from scheduly.ui.widgets.workload_tab import WorkloadTab


def _fake_dialog(result):
    captured = {}

    def fake_init(self, database, parent=None):
        captured["db"] = database
        captured["parent"] = parent

    fake = type(
        "FakeDialog",
        (),
        {"DialogCode": QDialog.DialogCode, "__init__": fake_init, "exec": lambda self: result},
    )
    return fake, captured


def test_import_button_opens_dialog_with_correct_args(qapp, db: Database) -> None:
    tab = WorkloadTab(db)
    fake, captured = _fake_dialog(QDialog.DialogCode.Rejected)

    with patch("scheduly.ui.dialogs.import_workload_dialog.ImportWorkloadDialog", fake):
        tab._on_import_clicked()

    assert captured["db"] is db
    assert captured["parent"] is tab


def test_import_button_reloads_table_only_when_accepted(qapp, db: Database) -> None:
    """В отличие от массового заполнения (которое перечитывает таблицу
    всегда), импорт перезагружает её только если что-то реально
    импортировано — DialogResult.OK в оригинале выставляется лишь при
    imported > 0."""
    tab = WorkloadTab(db)
    reload_calls = []
    tab.reload = lambda: reload_calls.append(1)

    fake_rejected, _ = _fake_dialog(QDialog.DialogCode.Rejected)
    with patch("scheduly.ui.dialogs.import_workload_dialog.ImportWorkloadDialog", fake_rejected):
        tab._on_import_clicked()
    assert reload_calls == []

    fake_accepted, _ = _fake_dialog(QDialog.DialogCode.Accepted)
    with patch("scheduly.ui.dialogs.import_workload_dialog.ImportWorkloadDialog", fake_accepted):
        tab._on_import_clicked()
    assert reload_calls == [1]
