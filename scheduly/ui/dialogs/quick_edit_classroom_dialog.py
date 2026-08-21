"""Мини-диалог добавления/редактирования кабинета: перенос QuickAddClassroomForm.cs.

В отличие от QuickEditDialog содержит выпадающий список типа кабинета,
поэтому не укладывается в общий текстовый паттерн.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QMessageBox,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from scheduly.models import ClassroomType


class QuickEditClassroomDialog(QDialog):
    def __init__(
        self,
        classroom_types: list[ClassroomType],
        *,
        number: int = 0,
        capacity: int = 30,
        type_id: int | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Изменить кабинет" if number > 0 else "Новый кабинет")

        self._number_spin = QSpinBox()
        self._number_spin.setRange(0, 999)
        self._number_spin.setValue(number)

        self._capacity_spin = QSpinBox()
        self._capacity_spin.setRange(0, 200)
        self._capacity_spin.setValue(capacity)

        self._type_combo = QComboBox()
        for classroom_type in classroom_types:
            self._type_combo.addItem(classroom_type.name, classroom_type.id)
        if type_id is not None:
            index = self._type_combo.findData(type_id)
            if index >= 0:
                self._type_combo.setCurrentIndex(index)

        form = QFormLayout()
        form.addRow("Номер:", self._number_spin)
        form.addRow("Вместимость:", self._capacity_spin)
        form.addRow("Тип:", self._type_combo)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _on_accept(self) -> None:
        if self._number_spin.value() <= 0:
            QMessageBox.warning(self, "Внимание", "Введите номер кабинета.")
            return
        self.accept()

    @property
    def number(self) -> int:
        return self._number_spin.value()

    @property
    def capacity(self) -> int:
        return self._capacity_spin.value()

    @property
    def type_id(self) -> int:
        return self._type_combo.currentData()
