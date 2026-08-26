from scheduly.db.connection import Database
from scheduly.services import settings


def test_known_class_returns_default_from_real_schedule(db: Database) -> None:
    assert settings.get_lesson_limit(db, "1А") == 5
    assert settings.get_lesson_limit(db, "5А") == 6
    assert settings.get_lesson_limit(db, "11А") == 7


def test_unknown_class_falls_back_to_seven(db: Database) -> None:
    assert settings.get_lesson_limit(db, "99Я") == 7


def test_load_overrides_empty_when_no_file(db: Database) -> None:
    assert settings.load_overrides(db) == {}


def test_save_and_load_overrides_round_trip(db: Database) -> None:
    settings.save_overrides(db, {"1А": 4, "5А": 8})
    assert settings.load_overrides(db) == {"1А": 4, "5А": 8}


def test_positive_override_takes_precedence_over_default(db: Database) -> None:
    settings.save_overrides(db, {"1А": 4})
    assert settings.get_lesson_limit(db, "1А") == 4


def test_zero_or_negative_override_falls_back_to_default(db: Database) -> None:
    settings.save_overrides(db, {"1А": 0})
    assert settings.get_lesson_limit(db, "1А") == 5  # дефолт для 1А, не 0

    settings.save_overrides(db, {"1А": -3})
    assert settings.get_lesson_limit(db, "1А") == 5


def test_save_overrides_fully_replaces_previous_file(db: Database) -> None:
    settings.save_overrides(db, {"1А": 4, "5А": 8})
    settings.save_overrides(db, {"2Б": 6})
    assert settings.load_overrides(db) == {"2Б": 6}


def test_load_overrides_survives_corrupted_file(db: Database) -> None:
    settings._settings_path(db).write_text("не json", encoding="utf-8")
    assert settings.load_overrides(db) == {}
