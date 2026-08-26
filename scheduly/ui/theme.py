"""Переключение темы оформления (светлая/тёмная) — новая возможность,
которой в оригинале не было (WinForms-приложение всегда светлое).

Стиль приложения — Fusion: единственный стиль Qt, который одинаково
честно раскрашивается по QPalette на любой ОС (нативные стили вроде
"windows11" саму палитру во многом игнорируют, поэтому переключение
не сработало бы предсказуемо).

Выбор темы сохраняется в JSON рядом с проектом (не в scheduly_settings.json
— тот привязан к конкретному файлу БД и хранит данные школы; тема же
— личная настройка рабочего места, не должна сбрасываться при
переключении на другую базу).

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

_current_theme = DEFAULT_THEME


def current_theme() -> Theme:
    """Тема, применённая последним вызовом apply_theme() — используется
    местами с ручной отрисовкой (delegate'ы), у которых нет доступа к
    QPalette напрямую."""
    return _current_theme


def load_theme() -> Theme:
    """Сохранённая тема, либо DEFAULT_THEME, если ничего не сохранено
    или файл повреждён."""
    if not _SETTINGS_PATH.exists():
        return DEFAULT_THEME
    try:
        data = json.loads(_SETTINGS_PATH.read_text(encoding="utf-8"))
        return Theme(data.get("theme", DEFAULT_THEME.value))
    except (OSError, ValueError):
        return DEFAULT_THEME


def save_theme(theme: Theme) -> None:
    _SETTINGS_PATH.write_text(
        json.dumps({"theme": theme.value}, ensure_ascii=False, indent=2), encoding="utf-8"
    )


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
