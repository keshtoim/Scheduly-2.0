"""Лимит уроков в день на класс: перенос SettingsForm.cs (Defaults/GetLimit
+ сохранение переопределений).

В оригинале переопределения хранятся в app.config через
ConfigurationManager (Windows-специфичный API); здесь — в JSON-файле
рядом с БД (scheduly_settings.json), тот же смысл — простое
key-value хранилище, переживающее перезапуск приложения.
"""

from __future__ import annotations

import json
from pathlib import Path

from scheduly.db.connection import Database

DEFAULT_LESSON_LIMITS: dict[str, int] = {
    "1А": 5, "1Б": 5, "2А": 5, "2Б": 5,
    "3А": 5, "3Б": 5, "4А": 5, "4Б": 5,
    "5А": 6, "5Б": 6,
    "6А": 7, "6Б": 7,
    "7А": 7, "7Б": 7,
    "8А": 7, "8Б": 7,
    "9А": 7, "9Б": 7,
    "10А": 7, "10Б": 7,
    "11А": 7,
}

_FALLBACK_LIMIT = 7


def _settings_path(db: Database) -> Path:
    return db.path.with_name("scheduly_settings.json")


def load_overrides(db: Database) -> dict[str, int]:
    """Сохранённые пользователем переопределения лимитов, если есть."""
    path = _settings_path(db)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    return {name: int(limit) for name, limit in data.get("lesson_limits", {}).items()}


def save_overrides(db: Database, overrides: dict[str, int]) -> None:
    """Сохраняет лимиты — перенос buttonSave_Click. Полностью заменяет
    предыдущий файл (как и оригинал, который на каждое сохранение
    перезаписывает ключ для каждого класса из грида, а не только
    изменившиеся)."""
    path = _settings_path(db)
    path.write_text(
        json.dumps({"lesson_limits": overrides}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def get_lesson_limit(db: Database, class_name: str) -> int:
    """Лимит уроков в день для класса — перенос GetLimit: сохранённое
    переопределение, если задано и положительное, иначе значение по
    умолчанию из реального расписания школы, иначе 7."""
    override = load_overrides(db).get(class_name)
    if override is not None and override > 0:
        return override
    return DEFAULT_LESSON_LIMITS.get(class_name, _FALLBACK_LIMIT)
