from unittest.mock import patch

from PySide6.QtWidgets import QDialog, QMessageBox

from scheduly.ui.dialogs.quick_edit_classroom_dialog import QuickEditClassroomDialog


def _types(db):
    from scheduly.services import references

    return references.list_classroom_types(db)


def test_prefills_fields_for_editing(qapp, db) -> None:
    types = _types(db)
    dialog = QuickEditClassroomDialog(types, number=5, capacity=25, type_id=types[1].id)
    assert dialog.windowTitle() == "Изменить кабинет"
    assert dialog.number == 5
    assert dialog.capacity == 25
    assert dialog.type_id == types[1].id


def test_defaults_title_for_new_classroom(qapp, db) -> None:
    dialog = QuickEditClassroomDialog(_types(db), number=0, capacity=30)
    assert dialog.windowTitle() == "Новый кабинет"


def test_zero_number_blocks_accept(qapp, db) -> None:
    dialog = QuickEditClassroomDialog(_types(db), number=0, capacity=30)
    with patch.object(QMessageBox, "warning") as warning:
        dialog._on_accept()
    warning.assert_called_once()
    assert dialog.result() != QDialog.DialogCode.Accepted


def test_positive_number_accepts(qapp, db) -> None:
    dialog = QuickEditClassroomDialog(_types(db), number=12, capacity=30)
    dialog._on_accept()
    assert dialog.result() == QDialog.DialogCode.Accepted
