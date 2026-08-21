from PySide6.QtWidgets import QDialog

from scheduly.ui.dialogs.quick_edit_dialog import QuickEditDialog


def test_fields_created_in_order(qapp) -> None:
    dlg = QuickEditDialog("Заголовок", ["Фамилия", "Имя"])
    assert dlg.windowTitle() == "Заголовок"
    assert dlg.values == ["", ""]


def test_initial_values_prefill_fields(qapp) -> None:
    dlg = QuickEditDialog("Заголовок", ["Фамилия", "Имя"], ["Иванов", "Иван"])
    assert dlg.values == ["Иванов", "Иван"]


def test_last_field_enter_accepts_dialog(qapp) -> None:
    dlg = QuickEditDialog("Заголовок", ["Фамилия", "Имя"])
    dlg._edits[0].setText("Иванов")
    dlg._edits[-1].setText("Иван")
    dlg._edits[-1].returnPressed.emit()
    assert dlg.result() == QDialog.DialogCode.Accepted
    assert dlg.values == ["Иванов", "Иван"]
