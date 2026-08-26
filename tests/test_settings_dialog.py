from unittest.mock import patch

import pytest
from PySide6.QtWidgets import QMessageBox, QTabWidget

from scheduly.auth import AuthenticatedUser, authenticate
from scheduly.db.connection import Database
from scheduly.models import RoleId
from scheduly.services import settings
from scheduly.ui import theme
from scheduly.ui.dialogs.settings_dialog import SettingsDialog


@pytest.fixture(autouse=True)
def _restore_font_size(qapp):
    """Некоторые тесты меняют размер шрифта qapp взаправду
    (theme.apply_font_size) — общее для всей тестовой сессии
    состояние, возвращаем как было, чтобы не задеть раскладку в
    других тестовых файлах."""
    original = qapp.font().pointSize()
    yield
    theme.apply_font_size(qapp, original)


def _admin(db: Database) -> AuthenticatedUser:
    password = db.scalar("SELECT password FROM users WHERE username = 'kovaleva'")
    return authenticate(db, "kovaleva", password)


def _teacher(db: Database) -> AuthenticatedUser:
    row = db.query_one("SELECT username, password FROM users WHERE role_id = ? LIMIT 1", (RoleId.TEACHER,))
    return authenticate(db, row["username"], row["password"])


def _lesson_limits_table(dlg: SettingsDialog):
    return dlg._table


# ---------------------------------------------------------------------
# Структура: категории вкладок и доступ по роли.
# ---------------------------------------------------------------------

def test_can_edit_user_sees_both_categories(qapp, db: Database) -> None:
    dlg = SettingsDialog(db, _admin(db))
    outer = dlg.findChild(QTabWidget)
    assert [outer.tabText(i) for i in range(outer.count())] == ["Оформление", "Учебный процесс"]


def test_teacher_sees_only_appearance_category(qapp, db: Database) -> None:
    dlg = SettingsDialog(db, _teacher(db))
    outer = dlg.findChild(QTabWidget)
    assert [outer.tabText(i) for i in range(outer.count())] == ["Оформление"]


def test_academic_category_hosts_lesson_limits_references_and_workload(qapp, db: Database) -> None:
    dlg = SettingsDialog(db, _admin(db))
    outer = dlg.findChild(QTabWidget)
    academic = outer.widget(outer.indexOf(outer.widget(1)))
    assert [academic.tabText(i) for i in range(academic.count())] == [
        "Лимиты уроков", "Справочники", "Нагрузка",
    ]


def test_references_sub_tab_is_the_real_working_widget(qapp, db: Database) -> None:
    dlg = SettingsDialog(db, _admin(db))
    outer = dlg.findChild(QTabWidget)
    academic = outer.widget(1)
    references_widget = academic.widget(1)
    assert references_widget.tabText(0) == "Учителя"
    assert references_widget.widget(0)._table.rowCount() == db.scalar("SELECT COUNT(*) FROM teachers")


def test_workload_sub_tab_is_the_real_working_widget(qapp, db: Database) -> None:
    dlg = SettingsDialog(db, _admin(db))
    outer = dlg.findChild(QTabWidget)
    academic = outer.widget(1)
    workload_widget = academic.widget(2)
    assert workload_widget._table.rowCount() == db.scalar("SELECT COUNT(*) FROM workload")


# ---------------------------------------------------------------------
# Оформление: тема и размер шрифта.
# ---------------------------------------------------------------------

def test_theme_combo_preselects_current_theme(qapp, db: Database) -> None:
    theme.apply_theme(qapp, theme.Theme.LIGHT)
    dlg = SettingsDialog(db, _admin(db))
    assert dlg._theme_combo.currentText() == "Светлая"


def test_changing_theme_combo_applies_and_saves(qapp, db: Database, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(theme, "_SETTINGS_PATH", tmp_path / "app_settings.json")
    theme.apply_theme(qapp, theme.Theme.DARK)
    dlg = SettingsDialog(db, _admin(db))

    light_index = dlg._theme_combo.findData(theme.Theme.LIGHT.value)
    dlg._theme_combo.setCurrentIndex(light_index)

    assert theme.current_theme() == theme.Theme.LIGHT
    assert theme.load_theme() == theme.Theme.LIGHT


def test_font_size_spin_starts_from_saved_value(qapp, db: Database, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(theme, "_SETTINGS_PATH", tmp_path / "app_settings.json")
    theme.save_font_size(14)
    dlg = SettingsDialog(db, _admin(db))
    assert dlg._font_size_spin.value() == 14


def test_changing_font_size_applies_and_saves(qapp, db: Database, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(theme, "_SETTINGS_PATH", tmp_path / "app_settings.json")
    dlg = SettingsDialog(db, _admin(db))

    dlg._font_size_spin.setValue(15)

    assert qapp.font().pointSize() == 15
    assert theme.load_font_size() == 15


def test_appearance_available_to_teacher_too(qapp, db: Database, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(theme, "_SETTINGS_PATH", tmp_path / "app_settings.json")
    dlg = SettingsDialog(db, _teacher(db))
    assert dlg._theme_combo is not None
    assert dlg._font_size_spin is not None


# ---------------------------------------------------------------------
# Лимиты уроков — та же логика, что и раньше, теперь во вложенной вкладке.
# ---------------------------------------------------------------------

def test_loads_one_row_per_class_with_current_limits(qapp, db: Database) -> None:
    dlg = SettingsDialog(db, _admin(db))
    table = _lesson_limits_table(dlg)
    assert table.rowCount() == db.scalar("SELECT COUNT(*) FROM classes")

    row = next(r for r in range(table.rowCount()) if table.item(r, 0).text() == "5А")
    assert table.cellWidget(row, 1).value() == 6


def test_loads_saved_override_instead_of_default(qapp, db: Database) -> None:
    settings.save_overrides(db, {"1А": 3})
    dlg = SettingsDialog(db, _admin(db))
    table = _lesson_limits_table(dlg)

    row = next(r for r in range(table.rowCount()) if table.item(r, 0).text() == "1А")
    assert table.cellWidget(row, 1).value() == 3


def test_class_name_column_is_read_only(qapp, db: Database) -> None:
    from PySide6.QtCore import Qt

    dlg = SettingsDialog(db, _admin(db))
    item = _lesson_limits_table(dlg).item(0, 0)
    assert not item.flags() & Qt.ItemFlag.ItemIsEditable


def test_spinbox_range_prevents_invalid_values(qapp, db: Database) -> None:
    dlg = SettingsDialog(db, _admin(db))
    spin = _lesson_limits_table(dlg).cellWidget(0, 1)
    spin.setValue(0)
    assert spin.value() >= 1
    spin.setValue(999)
    assert spin.value() <= 8


def test_save_persists_all_rows_and_shows_confirmation(qapp, db: Database) -> None:
    dlg = SettingsDialog(db, _admin(db))
    table = _lesson_limits_table(dlg)
    table.cellWidget(0, 1).setValue(3)

    with patch.object(QMessageBox, "information") as info:
        dlg._on_save_clicked()

    info.assert_called_once()
    saved = settings.load_overrides(db)
    assert len(saved) == table.rowCount()
    assert saved[table.item(0, 0).text()] == 3


def test_save_reflects_in_get_lesson_limit(qapp, db: Database) -> None:
    dlg = SettingsDialog(db, _admin(db))
    table = _lesson_limits_table(dlg)
    row = next(r for r in range(table.rowCount()) if table.item(r, 0).text() == "5А")
    table.cellWidget(row, 1).setValue(4)

    with patch.object(QMessageBox, "information"):
        dlg._on_save_clicked()

    assert settings.get_lesson_limit(db, "5А") == 4


def test_defaults_button_resets_without_saving(qapp, db: Database) -> None:
    dlg = SettingsDialog(db, _admin(db))
    table = _lesson_limits_table(dlg)
    row = next(r for r in range(table.rowCount()) if table.item(r, 0).text() == "1А")
    table.cellWidget(row, 1).setValue(2)

    dlg._on_defaults_clicked()

    assert table.cellWidget(row, 1).value() == 5  # дефолт для 1А
    assert settings.load_overrides(db) == {}  # ничего не сохранено


def test_defaults_button_falls_back_to_seven_for_unknown_class(qapp, db: Database) -> None:
    from scheduly.services import references

    references.add_class(
        db,
        grade_level_id=db.scalar("SELECT id FROM grade_levels WHERE grade = 11"),
        letter_id=references.add_class_letter(db, "В"),
    )
    dlg = SettingsDialog(db, _admin(db))
    table = _lesson_limits_table(dlg)
    row = next(r for r in range(table.rowCount()) if table.item(r, 0).text() == "11В")
    table.cellWidget(row, 1).setValue(2)

    dlg._on_defaults_clicked()

    assert table.cellWidget(row, 1).value() == 7
