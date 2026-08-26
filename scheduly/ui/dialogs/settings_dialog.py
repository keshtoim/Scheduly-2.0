"""Диалог «Настройки»: перенос SettingsForm.cs (лимит уроков в день),
расширенный двумя категориями — новая возможность, которой в оригинале
не было вовсе:

  • «Оформление» — тема и размер шрифта, доступно всем ролям (личная
    настройка отображения, не действие над данными);
  • «Учебный процесс» — лимиты уроков, «Справочники» и «Нагрузка»
    (переехали сюда из отдельных вкладок главного окна: это
    административная настройка школьных данных, а не повседневный
    экран вроде «Расписание»/«Составление»), доступно только can_edit.

QSpinBox с min=1 делает per-строчную валидацию оригинала для лимитов
(TryParse + проверка < 1, с сообщением об ошибке и отменой всего
сохранения) попросту невозможной — некорректное значение нельзя
ввести в принципе, поэтому она не перенесена.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from scheduly.auth import AuthenticatedUser
from scheduly.db.connection import Database
from scheduly.services import references, settings
from scheduly.ui import theme
from scheduly.ui.widgets.references_widget import ReferencesWidget
from scheduly.ui.widgets.workload_tab import WorkloadTab

_COLUMNS = ["Класс", "Лимит уроков в день"]
_MIN_LIMIT = 1
_MAX_LIMIT = 8


class SettingsDialog(QDialog):
    def __init__(self, db: Database, user: AuthenticatedUser, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._db = db
        self._user = user

        self.setWindowTitle("Настройки")
        self.resize(760, 560)

        tabs = QTabWidget()
        tabs.addTab(self._build_appearance_tab(), "Оформление")
        if user.can_edit:
            tabs.addTab(self._build_academic_tab(), "Учебный процесс")

        close_button = QPushButton("Закрыть")
        close_button.clicked.connect(self.accept)
        bottom_row = QHBoxLayout()
        bottom_row.addStretch()
        bottom_row.addWidget(close_button)

        layout = QVBoxLayout(self)
        layout.addWidget(tabs)
        layout.addLayout(bottom_row)

    # ------------------------------------------------------------------
    # Оформление — тема и шрифт, применяются сразу же при изменении.
    # ------------------------------------------------------------------

    def _build_appearance_tab(self) -> QWidget:
        widget = QWidget()

        # itemData хранит theme.value (обычная str), а не сам Theme —
        # PySide6 через QVariant «разворачивает» Theme(str, Enum) обратно
        # в plain str при чтении (currentData/findData), теряя тип enum;
        # проще сразу работать со строковым value и восстанавливать
        # Theme(...) там, где он нужен.
        self._theme_combo = QComboBox()
        self._theme_combo.addItem("Тёмная", theme.Theme.DARK.value)
        self._theme_combo.addItem("Светлая", theme.Theme.LIGHT.value)
        current_index = self._theme_combo.findData(theme.current_theme().value)
        if current_index >= 0:
            self._theme_combo.setCurrentIndex(current_index)
        self._theme_combo.currentIndexChanged.connect(self._on_theme_changed)

        theme_row = QHBoxLayout()
        theme_row.addWidget(QLabel("Тема оформления:"))
        theme_row.addWidget(self._theme_combo)
        theme_row.addStretch()

        self._font_size_spin = QSpinBox()
        self._font_size_spin.setRange(theme.FONT_SIZE_MIN, theme.FONT_SIZE_MAX)
        self._font_size_spin.setValue(theme.load_font_size())
        self._font_size_spin.valueChanged.connect(self._on_font_size_changed)

        font_row = QHBoxLayout()
        font_row.addWidget(QLabel("Размер шрифта:"))
        font_row.addWidget(self._font_size_spin)
        font_row.addStretch()

        layout = QVBoxLayout(widget)
        layout.addLayout(theme_row)
        layout.addLayout(font_row)
        layout.addStretch()
        return widget

    def _on_theme_changed(self, _index: int) -> None:
        selected = theme.Theme(self._theme_combo.currentData())
        app = QApplication.instance()
        theme.apply_theme(app, selected)
        theme.save_theme(selected)

    def _on_font_size_changed(self, value: int) -> None:
        app = QApplication.instance()
        theme.apply_font_size(app, value)
        theme.save_font_size(value)

    # ------------------------------------------------------------------
    # Учебный процесс — лимиты уроков + справочники + нагрузка.
    # ------------------------------------------------------------------

    def _build_academic_tab(self) -> QWidget:
        inner_tabs = QTabWidget()
        inner_tabs.addTab(self._build_lesson_limits_tab(), "Лимиты уроков")
        inner_tabs.addTab(ReferencesWidget(self._db), "Справочники")
        inner_tabs.addTab(WorkloadTab(self._db), "Нагрузка")
        return inner_tabs

    def _build_lesson_limits_tab(self) -> QWidget:
        widget = QWidget()

        self._table = QTableWidget(0, len(_COLUMNS))
        self._table.setHorizontalHeaderLabels(_COLUMNS)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)

        defaults_button = QPushButton("По умолчанию")
        defaults_button.clicked.connect(self._on_defaults_clicked)
        save_button = QPushButton("Сохранить")
        save_button.clicked.connect(self._on_save_clicked)

        buttons_row = QHBoxLayout()
        buttons_row.addWidget(defaults_button)
        buttons_row.addStretch()
        buttons_row.addWidget(save_button)

        layout = QVBoxLayout(widget)
        layout.addWidget(self._table)
        layout.addLayout(buttons_row)

        self._load_rows()
        return widget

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
