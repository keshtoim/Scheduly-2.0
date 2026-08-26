"""Диалог добавления/редактирования урока: перенос CellEditForm.cs.

Занятые в этот слот учителя/кабинеты помечаются «⛔ ЗАНЯТ» и уходят в
конец списка (LoadTeachers/LoadClassrooms) — это подсказка, не запрет.
При сохранении:
  • превышение дневного лимита уроков (settings.get_lesson_limit) —
    мягкое предупреждение с правом продолжить (CheckDayLimit);
  • конфликт учителя — тоже мягкое предупреждение (CheckTeacherConflict);
    если пользователь всё равно подтвердит сохранение, а конфликт к
    этому моменту действительно есть, add_lesson/update_lesson
    заблокируют его жёстко — так же ведёт себя и оригинал (сначала
    необязательное предупреждение, потом обязательная проверка в
    sp_AddLesson/sp_UpdateLesson);
  • двойное бронирование кабинета — всегда жёсткая блокировка (триггер
    БД), права переопределить нет ни в оригинале, ни здесь.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from scheduly.db.connection import Database
from scheduly.models import Subgroup, WeekParity
from scheduly.services import references, schedule, settings, workload
from scheduly.services.errors import SchedulyError

_DAY_NAMES = ["", "Понедельник", "Вторник", "Среда", "Четверг", "Пятница"]
_BUSY_SUFFIX = "  ⛔ ЗАНЯТ"


class CellEditDialog(QDialog):
    def __init__(
        self,
        db: Database,
        *,
        class_id: int,
        day_of_week_id: int,
        lesson_number: int,
        existing=None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._db = db
        self._class_id = class_id
        self._day = day_of_week_id
        self._lesson = lesson_number
        self._existing = existing
        self._existing_schedule_id = existing["schedule_id"] if existing is not None else None

        self.setWindowTitle("Урок")
        self.setMinimumWidth(360)

        self._slot_label = QLabel(f"{_DAY_NAMES[day_of_week_id]}, урок {lesson_number}")

        self._subject_combo = QComboBox()
        self._teacher_combo = QComboBox()
        self._classroom_combo = QComboBox()

        form = QFormLayout()
        form.addRow("Предмет:", self._subject_combo)
        form.addRow("Учитель:", self._teacher_combo)
        form.addRow("Кабинет:", self._classroom_combo)

        self._radio_week_every = QRadioButton("Каждую неделю")
        self._radio_week_odd = QRadioButton("Нечётная")
        self._radio_week_even = QRadioButton("Чётная")
        self._radio_week_every.setChecked(True)
        week_row = QHBoxLayout()
        for button in (self._radio_week_every, self._radio_week_odd, self._radio_week_even):
            week_row.addWidget(button)

        self._radio_sub_all = QRadioButton("Весь класс")
        self._radio_sub_1 = QRadioButton("Подгруппа 1")
        self._radio_sub_2 = QRadioButton("Подгруппа 2")
        self._radio_sub_all.setChecked(True)
        sub_row = QHBoxLayout()
        for button in (self._radio_sub_all, self._radio_sub_1, self._radio_sub_2):
            sub_row.addWidget(button)

        save_button = QPushButton("Сохранить")
        save_button.setDefault(True)
        save_button.clicked.connect(self._on_save_clicked)

        self._delete_button = QPushButton("Удалить")
        self._delete_button.clicked.connect(self._on_delete_clicked)
        self._delete_button.setVisible(existing is not None)

        cancel_button = QPushButton("Отмена")
        cancel_button.clicked.connect(self.reject)

        buttons_row = QHBoxLayout()
        buttons_row.addWidget(self._delete_button)
        buttons_row.addStretch()
        buttons_row.addWidget(save_button)
        buttons_row.addWidget(cancel_button)

        layout = QVBoxLayout(self)
        layout.addWidget(self._slot_label)
        layout.addLayout(form)
        layout.addWidget(QLabel("Чётность недели:"))
        layout.addLayout(week_row)
        layout.addWidget(QLabel("Подгруппа:"))
        layout.addLayout(sub_row)
        layout.addLayout(buttons_row)

        self._reload_subjects()
        self._reload_teachers()
        self._reload_classrooms()
        self._preselect_existing()
        self._update_slot_tooltip()

    def _reload_subjects(self) -> None:
        current = self._subject_combo.currentData()
        self._subject_combo.clear()
        for row in workload.list_subjects_for_class(self._db, self._class_id):
            self._subject_combo.addItem(row["subject_name"], row["subject_by_grade_id"])
        if current is not None:
            index = self._subject_combo.findData(current)
            if index >= 0:
                self._subject_combo.setCurrentIndex(index)

    def _reload_teachers(self) -> None:
        self._teacher_combo.clear()
        busy = schedule.busy_teacher_ids(self._db, self._day, self._lesson, self._existing_schedule_id)
        teachers = workload.list_teachers_for_class(self._db, self._class_id)
        for teacher in sorted(teachers, key=lambda t: t.id in busy):
            label = teacher.full_name + (_BUSY_SUFFIX if teacher.id in busy else "")
            self._teacher_combo.addItem(label, teacher.id)

    def _reload_classrooms(self) -> None:
        self._classroom_combo.clear()
        busy = schedule.busy_classroom_ids(self._db, self._day, self._lesson, self._existing_schedule_id)
        rooms = references.list_classrooms(self._db)
        for room in sorted(rooms, key=lambda r: r["id"] in busy):
            label = f"{room['number']} ({room['classroom_type']})"
            if room["id"] in busy:
                label += _BUSY_SUFFIX
            self._classroom_combo.addItem(label, room["id"])

    def _preselect_existing(self) -> None:
        if self._existing is None:
            return

        subject_index = self._subject_combo.findData(self._existing["subject_by_grade_id"])
        if subject_index >= 0:
            self._subject_combo.setCurrentIndex(subject_index)

        teacher_index = self._teacher_combo.findData(self._existing["teacher_id"])
        if teacher_index >= 0:
            self._teacher_combo.setCurrentIndex(teacher_index)

        classroom_index = self._classroom_combo.findData(self._existing["classroom_id"])
        if classroom_index >= 0:
            self._classroom_combo.setCurrentIndex(classroom_index)

        parity = self._existing["week_parity"]
        if parity == WeekParity.ODD:
            self._radio_week_odd.setChecked(True)
        elif parity == WeekParity.EVEN:
            self._radio_week_even.setChecked(True)
        else:
            self._radio_week_every.setChecked(True)

        subgroup = self._existing["subgroup"]
        if subgroup == Subgroup.FIRST:
            self._radio_sub_1.setChecked(True)
        elif subgroup == Subgroup.SECOND:
            self._radio_sub_2.setChecked(True)
        else:
            self._radio_sub_all.setChecked(True)

    def _update_slot_tooltip(self) -> None:
        lessons = [
            row
            for row in schedule.get_class_schedule(self._db, self._class_id)
            if row["day_of_week_id"] == self._day
            and row["lesson_number"] == self._lesson
            and row["schedule_id"] != self._existing_schedule_id
        ]
        if not lessons:
            return

        lines = ["Уже в этом слоте:"]
        for row in lessons:
            prefix = f"{row['week_parity_label']}{row['subgroup_label']}".strip()
            prefix = f"{prefix} " if prefix else ""
            lines.append(
                f"• {prefix}{row['subject_name']} — {row['teacher_full_name']}, каб.{row['classroom_number']}"
            )
        self._slot_label.setToolTip("\n".join(lines))

    def _selected_week_parity(self) -> WeekParity:
        if self._radio_week_odd.isChecked():
            return WeekParity.ODD
        if self._radio_week_even.isChecked():
            return WeekParity.EVEN
        return WeekParity.EVERY

    def _selected_subgroup(self) -> Subgroup | None:
        if self._radio_sub_1.isChecked():
            return Subgroup.FIRST
        if self._radio_sub_2.isChecked():
            return Subgroup.SECOND
        return None

    def _on_save_clicked(self) -> None:
        subject_id = self._subject_combo.currentData()
        teacher_id = self._teacher_combo.currentData()
        classroom_id = self._classroom_combo.currentData()
        if subject_id is None or teacher_id is None or classroom_id is None:
            QMessageBox.warning(self, "Внимание", "Выберите предмет, учителя и кабинет.")
            return

        week_parity = self._selected_week_parity()
        subgroup = self._selected_subgroup()

        if not self._confirm_day_limit():
            return
        if not self._confirm_teacher_conflict(teacher_id, week_parity):
            return

        workload_id = workload.resolve_workload_id(
            self._db,
            class_id=self._class_id,
            subject_by_grade_id=subject_id,
            teacher_id=teacher_id,
            subgroup=subgroup,
        )

        try:
            if self._existing is None:
                schedule.add_lesson(
                    self._db,
                    workload_id=workload_id,
                    classroom_id=classroom_id,
                    day_of_week_id=self._day,
                    lesson_number_id=self._lesson,
                    week_parity=week_parity,
                )
            else:
                schedule.update_lesson(
                    self._db,
                    schedule_id=self._existing_schedule_id,
                    workload_id=workload_id,
                    classroom_id=classroom_id,
                    week_parity=week_parity,
                )
        except SchedulyError as exc:
            QMessageBox.critical(self, "Ошибка сохранения", str(exc))
            return

        self.accept()

    def _confirm_day_limit(self) -> bool:
        class_name = references.get_class_name(self._db, self._class_id)
        if class_name is None:
            return True
        limit = settings.get_lesson_limit(self._db, class_name)
        current = schedule.count_lessons_on_day(self._db, self._class_id, self._day, self._existing_schedule_id)
        if current < limit:
            return True
        answer = QMessageBox.question(
            self,
            "Превышение лимита",
            f"Для класса {class_name} установлен лимит {limit} уроков в день.\n"
            f"В этот день уже стоит {current} уроков.\n\nВсё равно добавить?",
        )
        return answer == QMessageBox.StandardButton.Yes

    def _confirm_teacher_conflict(self, teacher_id: int, week_parity: WeekParity) -> bool:
        description = schedule.teacher_conflict_description(
            self._db,
            teacher_id=teacher_id,
            day_of_week_id=self._day,
            lesson_number=self._lesson,
            week_parity=week_parity,
            exclude_schedule_id=self._existing_schedule_id,
        )
        if description is None:
            return True
        answer = QMessageBox.question(
            self,
            "Конфликт расписания",
            f"Обнаружен конфликт:\n{description}\n\nВсё равно сохранить?",
        )
        return answer == QMessageBox.StandardButton.Yes

    def _on_delete_clicked(self) -> None:
        if self._existing_schedule_id is None:
            return
        confirm = QMessageBox.question(self, "Подтверждение", "Удалить этот урок из расписания?")
        if confirm != QMessageBox.StandardButton.Yes:
            return
        schedule.delete_lesson(self._db, self._existing_schedule_id)
        self.accept()
