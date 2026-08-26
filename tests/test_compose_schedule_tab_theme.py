from scheduly.db.connection import Database
from scheduly.ui import theme
from scheduly.ui.widgets.compose_schedule_tab import ComposeScheduleTab, _difficulty_colors


def test_difficulty_colors_differ_between_themes(qapp, db: Database) -> None:
    theme.apply_theme(qapp, theme.Theme.DARK)
    dark_bg, dark_fg = _difficulty_colors(20)

    theme.apply_theme(qapp, theme.Theme.LIGHT)
    light_bg, light_fg = _difficulty_colors(20)

    assert dark_bg != light_bg
    assert dark_fg != light_fg
    assert light_bg.lightness() > dark_bg.lightness()


def test_difficulty_colors_respect_thresholds_in_both_themes(qapp, db: Database) -> None:
    for active_theme in (theme.Theme.LIGHT, theme.Theme.DARK):
        theme.apply_theme(qapp, active_theme)
        assert _difficulty_colors(0) == _difficulty_colors(0)  # стабильно (empty)
        assert _difficulty_colors(10) != _difficulty_colors(0)  # easy != empty
        assert _difficulty_colors(20) != _difficulty_colors(10)  # medium != easy
        assert _difficulty_colors(30) != _difficulty_colors(20)  # hard != medium


def _find_empty_slot(tab: ComposeScheduleTab) -> tuple[int, int]:
    for row in range(8):
        for col in range(5):
            item = tab._table.item(row, col)
            if item is not None and item.text() == "+":
                return row, col
    raise AssertionError("нет ни одного пустого слота у первого класса в seed-данных")


def test_empty_slot_placeholder_color_follows_theme(qapp, db: Database) -> None:
    theme.apply_theme(qapp, theme.Theme.DARK)
    tab = ComposeScheduleTab(db)
    row, col = _find_empty_slot(tab)
    dark_color = tab._table.item(row, col).foreground().color()

    theme.apply_theme(qapp, theme.Theme.LIGHT)
    tab.reload()
    light_color = tab._table.item(row, col).foreground().color()

    assert dark_color != light_color
