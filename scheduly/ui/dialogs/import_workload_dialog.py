"""Диалог импорта нагрузки из Excel: перенос ImportWorkloadForm.cs (UI
поверх уже готового и протестированного scheduly.services.excel_import).

«Открыть .xlsx» парсит и валидирует файл целиком, окрашивая
предпросмотр по статусу строки (готово/дубль/ошибка) — импортируются
только зелёные («ok») строки. Диалог закрывается (Accepted) только
если реально что-то импортировано — так же, как в оригинале
(DialogResult = OK выставляется лишь при imported > 0), чтобы можно
было поправить файл и попробовать открыть заново, не закрывая окно.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from scheduly.db.connection import Database
from scheduly.services import excel_import
from scheduly.services.excel_import import ImportRow
from scheduly.ui.theme import Theme, current_theme

_COLUMNS = ["#", "Класс", "Предмет", "Сложн.", "Учитель", "Часов", "Подгр.", "Статус"]

# Светлая — буквальные ARGB оригинала (тот предпросмотр и был рассчитан
# под светлый WinForms-фон); тёмная — та же пара цветов, что и у
# соответствующих состояний в остальном приложении (ScheduleCellDelegate
# для конфликта, разница сложности дня для дублей/готово).
_ROW_COLORS: dict[Theme, dict[str, tuple[QColor, QColor]]] = {
    Theme.LIGHT: {
        "ok": (QColor("#F0FFF0"), QColor("#006400")),  # Honeydew / DarkGreen
        "duplicate": (QColor("#FFFFE0"), QColor("#B8860B")),  # LightYellow / DarkGoldenrod
        "error": (QColor("#FFE4E1"), QColor("#DC143C")),  # MistyRose / Crimson
        "imported": (QColor("#F0FFF0"), QColor("#006400")),
    },
    Theme.DARK: {
        "ok": (QColor(35, 60, 35), QColor(120, 200, 120)),
        "duplicate": (QColor(70, 65, 25), QColor(220, 200, 90)),
        "error": (QColor(100, 40, 40), QColor(255, 140, 140)),
        "imported": (QColor(35, 60, 35), QColor(120, 200, 120)),
    },
}


class ImportWorkloadDialog(QDialog):
    def __init__(self, db: Database, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._db = db
        self._rows: list[ImportRow] = []

        self.setWindowTitle("Импорт нагрузки из Excel")
        self.resize(760, 480)

        open_button = QPushButton("Открыть .xlsx")
        open_button.clicked.connect(self._on_open_clicked)
        template_button = QPushButton("Скачать шаблон")
        template_button.clicked.connect(self._on_template_clicked)
        self._path_label = QLabel()

        top_row = QHBoxLayout()
        top_row.addWidget(open_button)
        top_row.addWidget(template_button)
        top_row.addWidget(self._path_label)
        top_row.addStretch()

        self._table = QTableWidget(0, len(_COLUMNS))
        self._table.setHorizontalHeaderLabels(_COLUMNS)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)

        self._status_label = QLabel()

        self._import_button = QPushButton()
        self._import_button.clicked.connect(self._on_import_clicked)
        close_button = QPushButton("Закрыть")
        close_button.clicked.connect(self.reject)

        bottom_row = QHBoxLayout()
        bottom_row.addWidget(self._status_label)
        bottom_row.addStretch()
        bottom_row.addWidget(self._import_button)
        bottom_row.addWidget(close_button)

        layout = QVBoxLayout(self)
        layout.addLayout(top_row)
        layout.addWidget(self._table)
        layout.addLayout(bottom_row)

        self._update_status()

    def _on_open_clicked(self) -> None:
        path, _filter = QFileDialog.getOpenFileName(
            self, "Выберите файл нагрузки", "", "Excel файл (*.xlsx)"
        )
        if not path:
            return
        self.load_file(path)

    def load_file(self, path: str) -> None:
        self._path_label.setText(path)
        progress, on_progress = self._make_progress("Читаем и проверяем строки...")
        try:
            self._rows = excel_import.parse_file(self._db, path, on_progress=on_progress)
        except Exception as exc:
            progress.close()
            QMessageBox.critical(self, "Ошибка", f"Ошибка чтения файла:\n{exc}")
            return
        progress.close()
        self._build_preview()
        self._update_status()

    def _make_progress(self, label: str) -> tuple[QProgressDialog, Callable[[int, int], None]]:
        """Диалог прогресса для больших файлов: parse_file/import_rows
        читают/пишут построчно с запросами к БД на каждой строке, поэтому
        крупный файл (сотни-тысячи строк) заметно не мгновенен. Без
        отдельного потока (тут это оправданно — одно синхронное
        SQLite-соединение на всё приложение), поэтому индикатор двигается
        через processEvents() внутри callback'а самого парсинга/импорта.
        setMinimumDuration прячет диалог для быстрых файлов, чтобы он не
        мелькал попусту."""
        progress = QProgressDialog(label, None, 0, 0, self)
        progress.setWindowTitle("Импорт нагрузки")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(400)
        progress.setAutoClose(False)
        progress.setAutoReset(False)

        def on_progress(current: int, total: int) -> None:
            progress.setMaximum(total)
            progress.setValue(current)
            QApplication.processEvents()

        return progress, on_progress

    def _build_preview(self) -> None:
        self._table.setRowCount(len(self._rows))
        for row_index, row in enumerate(self._rows):
            self._set_preview_row(row_index, row)

    def _set_preview_row(self, row_index: int, row: ImportRow) -> None:
        values = [
            str(row.line_number),
            row.raw_class,
            row.raw_subject,
            row.raw_difficulty,
            row.raw_teacher,
            row.raw_hours,
            row.raw_subgroup or "—",
            row.status_text,
        ]
        bg, fg = _ROW_COLORS[current_theme()].get(row.status, (None, None))
        for col, value in enumerate(values):
            item = QTableWidgetItem(value)
            if bg is not None:
                item.setBackground(bg)
                item.setForeground(fg)
            self._table.setItem(row_index, col, item)

    def _update_status(self) -> None:
        if not self._rows:
            self._status_label.setText("Откройте .xlsx файл для предпросмотра")
        else:
            ok_count = sum(1 for r in self._rows if r.status == "ok")
            dup_count = sum(1 for r in self._rows if r.status == "duplicate")
            err_count = sum(1 for r in self._rows if r.status == "error")
            self._status_label.setText(
                f"Всего строк: {len(self._rows)}    ✓ Готово: {ok_count}    "
                f"⊘ Дублей: {dup_count}    ✗ Ошибок: {err_count}"
            )

        ok_count = sum(1 for r in self._rows if r.status == "ok")
        self._import_button.setEnabled(ok_count > 0)
        self._import_button.setText(
            f"▶  Импортировать {ok_count} строк" if ok_count > 0 else "▶  Нет строк для импорта"
        )

    def _on_import_clicked(self) -> None:
        if not any(r.status == "ok" for r in self._rows):
            return

        progress, on_progress = self._make_progress("Импортируем записи...")
        imported, skipped = excel_import.import_rows(self._db, self._rows, on_progress=on_progress)
        progress.close()

        self._build_preview()
        self._update_status()

        message = f"Импорт завершён.\nДобавлено записей: {imported}"
        if skipped > 0:
            message += f"\nПропущено (ошибок): {skipped}"
        QMessageBox.information(self, "Готово", message)

        if imported > 0:
            self.accept()

    def _on_template_clicked(self) -> None:
        path, _filter = QFileDialog.getSaveFileName(
            self, "Сохранить шаблон", "шаблон_нагрузки.xlsx", "Excel файл (*.xlsx)"
        )
        if not path:
            return
        try:
            excel_import.create_template(path)
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка", f"Ошибка сохранения:\n{exc}")
            return
        QMessageBox.information(self, "Готово", f"Шаблон сохранён:\n{path}")
