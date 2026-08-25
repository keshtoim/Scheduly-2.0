from PySide6.QtWidgets import QDialog

from scheduly.ui.dialogs.conflict_dialog import ConflictChoice, ConflictDialog


def test_default_choice_is_cancel(qapp) -> None:
    dlg = ConflictDialog("описание")
    assert dlg.choice is ConflictChoice.CANCEL


def test_description_shown_in_label(qapp) -> None:
    dlg = ConflictDialog("Учитель занят у 5А.")
    assert "Учитель занят у 5А." in dlg._label.text()


def test_edit_this_accepts_with_correct_choice(qapp) -> None:
    dlg = ConflictDialog("описание")
    dlg._choose_edit_this()
    assert dlg.choice is ConflictChoice.EDIT_THIS
    assert dlg.result() == QDialog.DialogCode.Accepted


def test_edit_other_accepts_with_correct_choice(qapp) -> None:
    dlg = ConflictDialog("описание")
    dlg._choose_edit_other()
    assert dlg.choice is ConflictChoice.EDIT_OTHER
    assert dlg.result() == QDialog.DialogCode.Accepted


def test_cancel_rejects_with_correct_choice(qapp) -> None:
    dlg = ConflictDialog("описание")
    dlg._choose_cancel()
    assert dlg.choice is ConflictChoice.CANCEL
    assert dlg.result() == QDialog.DialogCode.Rejected
