from scheduly.db.connection import Database
from scheduly.ui.widgets.schedule_cell_delegate import ENTRIES_ROLE
from scheduly.ui.widgets.schedule_view_tab import ScheduleViewTab


def _all_entries(tab: ScheduleViewTab):
    for row in range(tab._table.rowCount()):
        for col in range(tab._day_column_start, tab._table.columnCount()):
            item = tab._table.item(row, col)
            entries = item.data(ENTRIES_ROLE) if item is not None else None
            if entries:
                yield from entries


def test_search_matches_teacher_name_in_all_classes_mode(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)  # дефолт — «Все классы»
    teacher_name = db.query_one("SELECT last_name FROM teachers LIMIT 1")["last_name"]

    tab._search_edit.setText(teacher_name)
    tab._apply_search_highlight()

    matched = [e for e in _all_entries(tab) if e.matches_search]
    assert matched
    assert all(teacher_name.lower() in e.text.lower() for e in matched)
    assert tab._search_hint.text() == f"Найдено: {len(matched)}"


def test_search_dims_non_matching_entries(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    teacher_name = db.query_one("SELECT last_name FROM teachers LIMIT 1")["last_name"]

    tab._search_edit.setText(teacher_name)
    tab._apply_search_highlight()

    entries = list(_all_entries(tab))
    dimmed = [e for e in entries if e.dimmed]
    matched = [e for e in entries if e.matches_search]
    assert dimmed
    assert not (set(id(e) for e in dimmed) & set(id(e) for e in matched))


def test_search_no_match_sets_hint(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    tab._search_edit.setText("совершенно-несуществующий-текст-xyz")
    tab._apply_search_highlight()

    assert tab._search_hint.text() == "Не найдено"
    assert not any(e.matches_search for e in _all_entries(tab))


def test_clearing_search_field_resets_highlight(qapp, db: Database) -> None:
    tab = ScheduleViewTab(db)
    teacher_name = db.query_one("SELECT last_name FROM teachers LIMIT 1")["last_name"]
    tab._search_edit.setText(teacher_name)
    tab._apply_search_highlight()
    assert any(e.matches_search for e in _all_entries(tab))

    tab._search_edit.setText("")  # textChanged -> auto reset, как и в оригинале

    assert tab._search_hint.text() == ""
    assert not any(e.matches_search or e.dimmed for e in _all_entries(tab))


def test_typing_without_enter_does_not_apply_highlight(qapp, db: Database) -> None:
    """Оригинал не подсвечивает по каждому нажатию клавиши — только по
    Enter/кнопке «Найти» (или когда поле стало пустым)."""
    tab = ScheduleViewTab(db)
    teacher_name = db.query_one("SELECT last_name FROM teachers LIMIT 1")["last_name"]

    tab._search_edit.setText(teacher_name)  # textChanged срабатывает, но текст непустой

    assert not any(e.matches_search or e.dimmed for e in _all_entries(tab))
    assert tab._search_hint.text() == ""


def test_conflict_foreground_wins_over_search_dim(qapp, db: Database) -> None:
    from scheduly.services import workload as workload_service

    teacher_id = db.scalar("SELECT teacher_id FROM workload LIMIT 1")
    wl_a = db.query_one("SELECT * FROM workload WHERE teacher_id = ? LIMIT 1", (teacher_id,))
    other_class_id = db.scalar("SELECT id FROM classes WHERE id != ?", (wl_a["class_id"],))
    subject_by_grade_id = db.scalar(
        """
        SELECT sbg.id FROM subjects_by_grade sbg
        JOIN classes c ON c.grade_level_id = sbg.grade_level_id
        WHERE c.id = ? AND sbg.id NOT IN (
            SELECT subject_by_grade_id FROM workload WHERE class_id = ?
        )
        LIMIT 1
        """,
        (other_class_id, other_class_id),
    )
    wl_b = workload_service.add_workload(
        db, teacher_id=teacher_id, class_id=other_class_id,
        subject_by_grade_id=subject_by_grade_id, hours_per_week=1,
    )
    classroom_a, classroom_b = (r["id"] for r in db.query("SELECT id FROM classrooms LIMIT 2"))
    db.execute(
        "INSERT INTO schedule (workload_id, classroom_id, day_of_week_id, lesson_number_id, week_parity) "
        "VALUES (?, ?, 5, 8, 0)",
        (wl_b, classroom_a),
    )
    db.execute(
        "INSERT INTO schedule (workload_id, classroom_id, day_of_week_id, lesson_number_id, week_parity) "
        "VALUES (?, ?, 5, 8, 0)",
        (wl_a["id"], classroom_b),
    )

    tab = ScheduleViewTab(db)
    tab._search_edit.setText("совершенно-несуществующий-текст-xyz")
    tab._apply_search_highlight()

    conflict_entries = [e for e in _all_entries(tab) if e.is_conflict]
    assert conflict_entries
    assert all(e.dimmed for e in conflict_entries)  # флаг стоит...
    # ...но is_conflict в делегате имеет приоритет над dimmed при выборе цвета текста.
    from scheduly.ui.widgets.schedule_cell_delegate import ScheduleCellDelegate, _palette

    class _FakeOption:
        class palette:
            @staticmethod
            def text():
                class _C:
                    @staticmethod
                    def color():
                        return None
                return _C()

    expected_conflict_fg = _palette()["conflict_fg"]
    for entry in conflict_entries:
        assert ScheduleCellDelegate._foreground_for(entry, _FakeOption(), _palette()) == expected_conflict_fg
