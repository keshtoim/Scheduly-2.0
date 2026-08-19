"""Общие fixtures для тестов: временная БД и headless QApplication."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from scheduly.db.connection import Database

# Тесты UI не должны открывать настоящие окна и не должны зависеть от
# того, есть ли у машины, на которой их запускают, дисплей (CI и т.п.).
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def db(tmp_path: Path) -> Database:
    database = Database(tmp_path / "test.db")
    database.ensure_created()
    return database


@pytest.fixture(scope="session")
def qapp():
    """QApplication — на процесс можно создать только один экземпляр."""
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app
