"""Диалог редактирования привязки «предмет — параллель — сложность».

Не имеет прямого аналога в оригинале — там двойной клик по строке
только подставлял значения в форму добавления, и повторная отправка
создавала дубликат вместо правки (см. docstring
scheduly.services.references.update_subject_by_grade). Здесь —
полноценное редактирование через диалог, как у QuickEditClassroomDialog.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from scheduly.models import GradeLevel, Subject


class QuickEditSubjectByGradeDialog(QDialog):
    def __init__(
        self,
        grade_levels: list[GradeLevel],
        subjects: list[Subject],
        *,
        grade_level_id: int,
        subject_id: int,
        difficulty_value: int,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Изменить привязку предмета к параллели")

        self._grade_combo = QComboBox()
        for grade_level in grade_levels:
            self._grade_combo.addItem(str(grade_level.grade), grade_level.id)
        grade_index = self._grade_combo.findData(grade_level_id)
        if grade_index >= 0:
            self._grade_combo.setCurrentIndex(grade_index)

        self._subject_combo = QComboBox()
        for subject in subjects:
            self._subject_combo.addItem(subject.name, subject.id)
        subject_index = self._subject_combo.findData(subject_id)
        if subject_index >= 0:
            self._subject_combo.setCurrentIndex(subject_index)

        self._difficulty_spin = QSpinBox()
        self._difficulty_spin.setRange(1, 13)
        self._difficulty_spin.setValue(difficulty_value)

        form = QFormLayout()
        form.addRow("Параллель:", self._grade_combo)
        form.addRow("Предмет:", self._subject_combo)
        form.addRow("Сложность:", self._difficulty_spin)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    @property
    def grade_level_id(self) -> int:
        return self._grade_combo.currentData()

    @property
    def subject_id(self) -> int:
        return self._subject_combo.currentData()

    @property
    def difficulty_value(self) -> int:
        return self._difficulty_spin.value()
