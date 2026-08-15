"""Общие fixtures для тестов: временная БД, инициализированная из schema.sql + seed.sql."""

from __future__ import annotations

from pathlib import Path

import pytest

from scheduly.db.connection import Database


@pytest.fixture
def db(tmp_path: Path) -> Database:
    database = Database(tmp_path / "test.db")
    database.ensure_created()
    return database
