from scheduly.db.connection import Database
from scheduly.ui.widgets.compose_schedule_tab import ComposeScheduleTab


def test_sidebar_visible_by_default(qapp, db: Database) -> None:
    tab = ComposeScheduleTab(db)
    tab.show()
    assert tab._class_list.isVisible()
    assert tab._sidebar_toggle.text() == "◀"


def test_toggle_hides_and_shows_sidebar(qapp, db: Database) -> None:
    tab = ComposeScheduleTab(db)
    tab.show()

    tab._on_sidebar_toggle_clicked()
    assert not tab._class_list.isVisible()
    assert tab._sidebar_toggle.text() == "▶"

    tab._on_sidebar_toggle_clicked()
    assert tab._class_list.isVisible()
    assert tab._sidebar_toggle.text() == "◀"


def test_toggle_button_stays_visible_when_sidebar_hidden(qapp, db: Database) -> None:
    tab = ComposeScheduleTab(db)
    tab.show()
    tab._on_sidebar_toggle_clicked()
    assert tab._sidebar_toggle.isVisible()


def test_hiding_sidebar_does_not_affect_selected_class(qapp, db: Database) -> None:
    tab = ComposeScheduleTab(db)
    tab.show()
    class_id_before = tab._current_class_id()

    tab._on_sidebar_toggle_clicked()

    assert tab._current_class_id() == class_id_before
