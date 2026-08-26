"""Диалог «Настройки»: перенос SettingsForm.cs — лимит уроков в день
на класс, единственная настройка приложения на сегодня.

QSpinBox с min=1 делает per-строчную валидацию оригинала (TryParse +
проверка < 1, с сообщением об ошибке и отменой всего сохранения)
попросту невозможной — некорректное значение нельзя ввести в принципе,
поэтому она не перенесена.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from scheduly.db.connection import Database
from scheduly.services import references, settings

_COLUMNS = ["Класс", "Лимит уроков в день"]
_MIN_LIMIT = 1
_MAX_LIMIT = 8


class SettingsDialog(QDialog):
    def __init__(self, db: Database, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._db = db

        self.setWindowTitle("Настройки")
        self.setMinimumSize(360, 500)

        self._table = QTableWidget(0, len(_COLUMNS))
        self._table.setHorizontalHeaderLabels(_COLUMNS)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)

        defaults_button = QPushButton("По умолчанию")
        defaults_button.clicked.connect(self._on_defaults_clicked)
        save_button = QPushButton("Сохранить")
        save_button.clicked.connect(self._on_save_clicked)
        close_button = QPushButton("Закрыть")
        close_button.clicked.connect(self.reject)

        buttons_row = QHBoxLayout()
        buttons_row.addWidget(defaults_button)
        buttons_row.addStretch()
        buttons_row.addWidget(save_button)
        buttons_row.addWidget(close_button)

        layout = QVBoxLayout(self)
        layout.addWidget(self._table)
        layout.addLayout(buttons_row)

        self._load_rows()

    def _load_rows(self) -> None:
        classes = references.list_classes(self._db)
        self._table.setRowCount(len(classes))
        for row_index, class_row in enumerate(classes):
            class_name = class_row["class_name"]

            name_item = QTableWidgetItem(class_name)
            name_item.setFlags(name_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self._table.setItem(row_index, 0, name_item)

            spin = QSpinBox()
            spin.setRange(_MIN_LIMIT, _MAX_LIMIT)
            spin.setValue(settings.get_lesson_limit(self._db, class_name))
            self._table.setCellWidget(row_index, 1, spin)

    def _on_defaults_clicked(self) -> None:
        for row in range(self._table.rowCount()):
            class_name = self._table.item(row, 0).text()
            spin: QSpinBox = self._table.cellWidget(row, 1)
            spin.setValue(settings.DEFAULT_LESSON_LIMITS.get(class_name, 7))

    def _on_save_clicked(self) -> None:
        overrides = {
            self._table.item(row, 0).text(): self._table.cellWidget(row, 1).value()
            for row in range(self._table.rowCount())
        }
        settings.save_overrides(self._db, overrides)
        QMessageBox.information(self, "Готово", "Настройки сохранены.")
