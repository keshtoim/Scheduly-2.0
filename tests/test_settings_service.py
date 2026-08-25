from scheduly.services import settings


def test_known_class_returns_default_from_real_schedule() -> None:
    assert settings.get_lesson_limit("1А") == 5
    assert settings.get_lesson_limit("5А") == 6
    assert settings.get_lesson_limit("11А") == 7


def test_unknown_class_falls_back_to_seven() -> None:
    assert settings.get_lesson_limit("99Я") == 7
