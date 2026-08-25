"""Диалог выбора действия при клике на конфликтующий урок: перенос
ConflictDialogForm.cs. Обычный QMessageBox не подходит — там нельзя
задать свой текст для трёх разных кнопок.
"""

from __future__ import annotations

from enum import Enum, auto

from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget


class ConflictChoice(Enum):
    EDIT_THIS = auto()
    """Изменить текущую запись (ту, по которой кликнули)."""

    EDIT_OTHER = auto()
    """Изменить конфликтующую запись (другой класс или урок)."""

    CANCEL = auto()
    """Закрыть без изменений."""


class ConflictDialog(QDialog):
    def __init__(self, description: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.choice = ConflictChoice.CANCEL

        self.setWindowTitle("Конфликт расписания")

        self._label = QLabel(f"Обнаружен конфликт:\n{description}\n\nЧто изменить?")
        self._label.setWordWrap(True)

        edit_this_button = QPushButton("Изменить этот урок")
        edit_this_button.setDefault(True)
        edit_this_button.clicked.connect(self._choose_edit_this)

        edit_other_button = QPushButton("Изменить другой урок")
        edit_other_button.clicked.connect(self._choose_edit_other)

        cancel_button = QPushButton("Отмена")
        cancel_button.clicked.connect(self._choose_cancel)

        buttons_row = QHBoxLayout()
        buttons_row.addWidget(edit_this_button)
        buttons_row.addWidget(edit_other_button)
        buttons_row.addWidget(cancel_button)

        layout = QVBoxLayout(self)
        layout.addWidget(self._label)
        layout.addLayout(buttons_row)

    def _choose_edit_this(self) -> None:
        self.choice = ConflictChoice.EDIT_THIS
        self.accept()

    def _choose_edit_other(self) -> None:
        self.choice = ConflictChoice.EDIT_OTHER
        self.accept()

    def _choose_cancel(self) -> None:
        self.choice = ConflictChoice.CANCEL
        self.reject()
