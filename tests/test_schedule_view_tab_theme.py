from scheduly.db.connection import Database
from scheduly.ui import theme
from scheduly.ui.widgets.schedule_cell_delegate import ENTRIES_ROLE
from scheduly.ui.widgets.schedule_view_tab import ScheduleViewTab


def test_class_label_background_follows_theme(qapp, db: Database) -> None:
    theme.apply_theme(qapp, theme.Theme.DARK)
    tab = ScheduleViewTab(db)  # дефолт — «Все классы»
    dark_bg = tab._table.item(0, 0).background().color()

    theme.apply_theme(qapp, theme.Theme.LIGHT)
    tab._rebuild_grid()
    light_bg = tab._table.item(0, 0).background().color()

    assert dark_bg != light_bg
    assert light_bg.lightness() > dark_bg.lightness()


def test_block_striping_background_follows_theme(qapp, db: Database) -> None:
    theme.apply_theme(qapp, theme.Theme.DARK)
    tab = ScheduleViewTab(db)
    # Пустая ячейка дня в первом блоке класса — полосатая заливка, не делегат.
    row = next(
        r for r in range(8)
        if tab._table.item(r, 2) is not None and not tab._table.item(r, 2).data(ENTRIES_ROLE)
    )
    dark_bg = tab._table.item(row, 2).background().color()

    theme.apply_theme(qapp, theme.Theme.LIGHT)
    tab._rebuild_grid()
    light_bg = tab._table.item(row, 2).background().color()

    assert dark_bg != light_bg
    assert light_bg.lightness() > dark_bg.lightness()
