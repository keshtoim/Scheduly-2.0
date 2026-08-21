"""Универсальный мини-диалог для добавления/редактирования простой записи.

Перенос QuickAddForm.cs: принимает список названий полей (и, опционально,
начальные значения — для режима редактирования) и после accept() отдаёт
введённые строки в том же порядке через self.values.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)


class QuickEditDialog(QDialog):
    def __init__(
        self,
        title: str,
        field_names: list[str],
        initial_values: list[str] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)

        self._edits: list[QLineEdit] = []
        form = QFormLayout()
        for i, field_name in enumerate(field_names):
            edit = QLineEdit()
            if initial_values is not None and i < len(initial_values):
                edit.setText(initial_values[i])
            form.addRow(f"{field_name}:", edit)
            self._edits.append(edit)

        if self._edits:
            self._edits[-1].returnPressed.connect(self.accept)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    @property
    def values(self) -> list[str]:
        return [edit.text() for edit in self._edits]
