from PySide6.QtGui import QFont, QFontMetrics

from scheduly.ui.widgets.schedule_cell_delegate import (
    compact_entry_height,
    full_entry_height,
    row_height_for_entry_counts,
)


def _metrics(qapp, point_size: int) -> QFontMetrics:
    font = QFont()
    font.setPointSize(point_size)
    return QFontMetrics(font)


def test_full_entry_height_grows_with_font_size(qapp) -> None:
    small = full_entry_height(_metrics(qapp, 8))
    large = full_entry_height(_metrics(qapp, 16))
    assert large > small


def test_compact_entry_height_is_smaller_than_full(qapp) -> None:
    metrics = _metrics(qapp, 10)
    assert compact_entry_height(metrics) < full_entry_height(metrics)


def test_row_height_for_entry_counts_scales_with_busiest_slot() -> None:
    assert row_height_for_entry_counts(40, [1, 1, 1]) == 40
    assert row_height_for_entry_counts(40, [1, 3, 2]) == 120


def test_row_height_for_entry_counts_treats_empty_slot_as_one() -> None:
    assert row_height_for_entry_counts(40, [0, 0]) == 40


def test_row_height_for_entry_counts_defaults_to_one_when_no_counts() -> None:
    assert row_height_for_entry_counts(40, []) == 40
