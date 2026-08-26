"""Личные настройки отображения — тема (светлая/тёмная) и размер
шрифта. Новая возможность, которой в оригинале не было (WinForms-
приложение всегда светлое, фиксированный системный шрифт).

Стиль приложения — Fusion: единственный стиль Qt, который одинаково
честно раскрашивается по QPalette на любой ОС (нативные стили вроде
"windows11" саму палитру во многом игнорируют, поэтому переключение
не сработало бы предсказуемо).

Оба значения хранятся в одном JSON рядом с проектом (не в
scheduly_settings.json — тот привязан к конкретному файлу БД и хранит
данные школы; эти же — личные настройки рабочего места, не должны
сбрасываться при переключении на другую базу). load/save читают и
пишут файл целиком через общие _load_settings_file/_save_settings_file,
чтобы сохранение темы не затирало уже сохранённый размер шрифта и
наоборот.

ScheduleCellDelegate и подобные места с ручной отрисовкой не читают
QPalette автоматически (Qt не умеет применить палитру к кастомному
paint()), поэтому они спрашивают current_theme() при каждой отрисовке
и сами выбирают нужный цвет из пары light/dark — обновляются перерисовкой
виджета после apply_theme(), а не подпиской на смену темы.
"""

from __future__ import annotations

import json
from enum import Enum
from pathlib import Path

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

_SETTINGS_PATH = Path(__file__).resolve().parents[2] / "scheduly_app_settings.json"


class Theme(str, Enum):
    LIGHT = "light"
    DARK = "dark"

    @property
    def other(self) -> "Theme":
        return Theme.DARK if self is Theme.LIGHT else Theme.LIGHT


DEFAULT_THEME = Theme.DARK
DEFAULT_FONT_SIZE = 10
_FONT_SIZE_MIN = 8
_FONT_SIZE_MAX = 16

_current_theme = DEFAULT_THEME


def _load_settings_file() -> dict:
    if not _SETTINGS_PATH.exists():
        return {}
    try:
        return json.loads(_SETTINGS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_settings_file(data: dict) -> None:
    _SETTINGS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def current_theme() -> Theme:
    """Тема, применённая последним вызовом apply_theme() — используется
    местами с ручной отрисовкой (delegate'ы), у которых нет доступа к
    QPalette напрямую."""
    return _current_theme


def load_theme() -> Theme:
    """Сохранённая тема, либо DEFAULT_THEME, если ничего не сохранено
    или файл повреждён."""
    try:
        return Theme(_load_settings_file().get("theme", DEFAULT_THEME.value))
    except ValueError:
        return DEFAULT_THEME


def save_theme(theme: Theme) -> None:
    data = _load_settings_file()
    data["theme"] = theme.value
    _save_settings_file(data)


def apply_theme(app: QApplication, theme: Theme) -> None:
    """Применяет тему ко всему приложению: стиль Fusion + палитра."""
    global _current_theme
    _current_theme = theme
    app.setStyle("Fusion")
    app.setPalette(_build_palette(theme))


def toggle_theme(app: QApplication) -> Theme:
    """Переключает на противоположную тему, применяет и сохраняет её."""
    new_theme = current_theme().other
    apply_theme(app, new_theme)
    save_theme(new_theme)
    return new_theme


def load_font_size() -> int:
    """Сохранённый размер шрифта, либо DEFAULT_FONT_SIZE, если ничего
    не сохранено, файл повреждён или значение вне разумных пределов."""
    size = _load_settings_file().get("font_size", DEFAULT_FONT_SIZE)
    if not isinstance(size, int) or not (_FONT_SIZE_MIN <= size <= _FONT_SIZE_MAX):
        return DEFAULT_FONT_SIZE
    return size


def save_font_size(size: int) -> None:
    data = _load_settings_file()
    data["font_size"] = size
    _save_settings_file(data)


def apply_font_size(app: QApplication, size: int) -> None:
    """Применяет размер шрифта ко всему приложению."""
    font = app.font()
    font.setPointSize(size)
    app.setFont(font)


def _build_palette(theme: Theme) -> QPalette:
    return _dark_palette() if theme is Theme.DARK else _light_palette()


def _light_palette() -> QPalette:
    palette = QPalette()
    window = QColor(240, 240, 240)
    base = QColor(255, 255, 255)
    alternate_base = QColor(246, 246, 246)
    text = QColor(20, 20, 20)
    button = QColor(233, 233, 233)
    disabled_text = QColor(150, 150, 150)
    highlight = QColor(10, 132, 255)

    palette.setColor(QPalette.ColorRole.Window, window)
    palette.setColor(QPalette.ColorRole.WindowText, text)
    palette.setColor(QPalette.ColorRole.Base, base)
    palette.setColor(QPalette.ColorRole.AlternateBase, alternate_base)
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(255, 255, 225))
    palette.setColor(QPalette.ColorRole.ToolTipText, text)
    palette.setColor(QPalette.ColorRole.Text, text)
    palette.setColor(QPalette.ColorRole.Button, button)
    palette.setColor(QPalette.ColorRole.ButtonText, text)
    palette.setColor(QPalette.ColorRole.BrightText, QColor(220, 0, 0))
    palette.setColor(QPalette.ColorRole.Link, highlight)
    palette.setColor(QPalette.ColorRole.Highlight, highlight)
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(255, 255, 255))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(140, 140, 140))

    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, disabled_text)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, disabled_text)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, disabled_text)
    return palette


def _dark_palette() -> QPalette:
    palette = QPalette()
    window = QColor(30, 30, 30)
    base = QColor(35, 35, 35)
    alternate_base = QColor(42, 42, 42)
    text = QColor(232, 232, 232)
    button = QColor(43, 43, 43)
    disabled_text = QColor(110, 110, 110)
    highlight = QColor(10, 132, 255)

    palette.setColor(QPalette.ColorRole.Window, window)
    palette.setColor(QPalette.ColorRole.WindowText, text)
    palette.setColor(QPalette.ColorRole.Base, base)
    palette.setColor(QPalette.ColorRole.AlternateBase, alternate_base)
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(43, 43, 43))
    palette.setColor(QPalette.ColorRole.ToolTipText, text)
    palette.setColor(QPalette.ColorRole.Text, text)
    palette.setColor(QPalette.ColorRole.Button, button)
    palette.setColor(QPalette.ColorRole.ButtonText, text)
    palette.setColor(QPalette.ColorRole.BrightText, QColor(255, 90, 90))
    palette.setColor(QPalette.ColorRole.Link, highlight)
    palette.setColor(QPalette.ColorRole.Highlight, highlight)
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(255, 255, 255))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(122, 122, 122))

    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, disabled_text)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, disabled_text)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, disabled_text)
    return palette
