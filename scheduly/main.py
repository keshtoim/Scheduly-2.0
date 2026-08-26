"""Точка входа Scheduly: перенос Program.cs.

Готовит БД (создаёт при первом запуске из schema.sql/seed.sql), затем
показывает диалог входа и, при успехе, главное окно — тот же порядок,
что и в оригинале (EnsureDatabase -> AuthForm -> MainForm). Тема и
размер шрифта применяются сразу после создания QApplication — до
диалога входа, чтобы он тоже открывался в выбранном оформлении, а не
мигал дефолтным перед переключением.
"""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication, QMessageBox

from scheduly.db.connection import Database
from scheduly.ui import theme
from scheduly.ui.dialogs.auth_dialog import AuthDialog
from scheduly.ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    theme.apply_theme(app, theme.load_theme())
    theme.apply_font_size(app, theme.load_font_size())

    db = Database()
    try:
        db.ensure_created()
    except Exception as exc:
        QMessageBox.critical(
            None, "Критическая ошибка", f"Не удалось подготовить базу данных:\n{exc}"
        )
        return 1

    auth_dialog = AuthDialog(db)
    if auth_dialog.exec() != AuthDialog.DialogCode.Accepted:
        return 0

    window = MainWindow(auth_dialog.authenticated_user, db)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
