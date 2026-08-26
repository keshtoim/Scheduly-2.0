import pytest

from scheduly.ui import theme


@pytest.fixture(autouse=True)
def _isolated_settings_path(tmp_path, monkeypatch):
    """Каждый тест пишет в свой временный файл, а не в реальный
    scheduly_app_settings.json рядом с проектом, и не наследует
    _current_theme от предыдущего теста (модульный глобал)."""
    monkeypatch.setattr(theme, "_SETTINGS_PATH", tmp_path / "settings.json")
    monkeypatch.setattr(theme, "_current_theme", theme.DEFAULT_THEME)
    yield


def test_theme_other_flips_between_light_and_dark() -> None:
    assert theme.Theme.LIGHT.other is theme.Theme.DARK
    assert theme.Theme.DARK.other is theme.Theme.LIGHT


def test_load_theme_defaults_when_no_file() -> None:
    assert theme.load_theme() == theme.DEFAULT_THEME


def test_save_and_load_theme_round_trip() -> None:
    theme.save_theme(theme.Theme.LIGHT)
    assert theme.load_theme() == theme.Theme.LIGHT

    theme.save_theme(theme.Theme.DARK)
    assert theme.load_theme() == theme.Theme.DARK


def test_load_theme_survives_corrupted_file() -> None:
    theme._SETTINGS_PATH.write_text("не json", encoding="utf-8")
    assert theme.load_theme() == theme.DEFAULT_THEME


def test_apply_theme_updates_current_theme(qapp) -> None:
    theme.apply_theme(qapp, theme.Theme.LIGHT)
    assert theme.current_theme() == theme.Theme.LIGHT

    theme.apply_theme(qapp, theme.Theme.DARK)
    assert theme.current_theme() == theme.Theme.DARK


def test_apply_theme_sets_fusion_style(qapp) -> None:
    theme.apply_theme(qapp, theme.Theme.DARK)
    assert qapp.style().objectName().lower() == "fusion"


def test_light_and_dark_palettes_differ(qapp) -> None:
    theme.apply_theme(qapp, theme.Theme.LIGHT)
    light_window = qapp.palette().window().color()

    theme.apply_theme(qapp, theme.Theme.DARK)
    dark_window = qapp.palette().window().color()

    assert light_window != dark_window
    assert light_window.lightness() > dark_window.lightness()


def test_toggle_theme_flips_applies_and_saves(qapp) -> None:
    theme.apply_theme(qapp, theme.Theme.DARK)

    new_theme = theme.toggle_theme(qapp)

    assert new_theme == theme.Theme.LIGHT
    assert theme.current_theme() == theme.Theme.LIGHT
    assert theme.load_theme() == theme.Theme.LIGHT


def test_toggle_theme_twice_returns_to_original(qapp) -> None:
    theme.apply_theme(qapp, theme.Theme.DARK)
    theme.toggle_theme(qapp)
    result = theme.toggle_theme(qapp)
    assert result == theme.Theme.DARK
