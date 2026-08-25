"""Операции со справочниками: перенос ReferencesControl.cs и sp_AddTeacher /
sp_AddClassroom из StoredProcedures.cs.

Удаление учителя/кабинета/предмета отражает поведение исходной БД:
триггеры trg_prevent_teacher_deletion / trg_prevent_classroom_deletion /
trg_prevent_subject_deletion дают понятное русское сообщение об ошибке.
Классы и «предмет по параллели» такими триггерами не защищены — при
попытке удалить запись, на которую есть ссылки, всплывает обычное
сообщение SQLite о нарушении внешнего ключа (так же было и в оригинале:
ReferencesControl.cs удаляет любую таблицу одним универсальным
DeleteSelected() и просто показывает ex.Message).
"""

from __future__ import annotations

import sqlite3

from scheduly.db.connection import Database
from scheduly.models import ClassLetter, ClassroomType, GradeLevel, Subject, Teacher
from scheduly.services.errors import SchedulyError

_INVALID_RATE_MESSAGE = "Ставка должна быть положительным числом!"
_DUPLICATE_CLASSROOM_NUMBER_MESSAGE = "Кабинет с таким номером уже существует!"
_INVALID_DIFFICULTY_MESSAGE = "Укажите корректное значение сложности (число > 0)."
_INVALID_LETTER_LENGTH_MESSAGE = "Введите одну заглавную букву кириллицы."
_INVALID_LETTER_RANGE_MESSAGE = "Допустимы только заглавные буквы кириллицы (А-Я)."

# Ставка/вместимость по умолчанию, если пользователь ввёл 0 или не ввёл
# ничего — так же молча подставлялось в ReferencesControl.cs при
# редактировании (в отличие от sp_AddTeacher, который на нуле отказывает).
_DEFAULT_RATE = 1.0
_DEFAULT_CAPACITY = 30


def _wrap_integrity_error(exc: sqlite3.IntegrityError) -> SchedulyError:
    return SchedulyError(str(exc))


# ============================================================
#  Учителя
# ============================================================

def list_teachers(db: Database) -> list[Teacher]:
    rows = db.query("SELECT * FROM teachers ORDER BY last_name, first_name")
    return [Teacher.from_row(row) for row in rows]


def add_teacher(
    db: Database,
    *,
    last_name: str,
    first_name: str,
    patronymic: str,
    rate: float,
) -> int:
    """Добавляет учителя, возвращает id новой записи.

    Raises:
        SchedulyError: ставка не положительна.
    """
    if rate <= 0:
        raise SchedulyError(_INVALID_RATE_MESSAGE)

    with db.transaction() as conn:
        cur = conn.execute(
            "INSERT INTO teachers (last_name, first_name, patronymic, rate) VALUES (?, ?, ?, ?)",
            (last_name, first_name, patronymic, rate),
        )
        return cur.lastrowid


def update_teacher(
    db: Database,
    teacher_id: int,
    *,
    last_name: str,
    first_name: str,
    patronymic: str,
    rate: float,
) -> bool:
    """Обновляет ФИО и ставку учителя. Некорректная ставка (<= 0)
    молча заменяется значением по умолчанию, а не отклоняется — как и
    в форме редактирования оригинала."""
    if rate <= 0:
        rate = _DEFAULT_RATE
    return db.execute(
        "UPDATE teachers SET last_name = ?, first_name = ?, patronymic = ?, rate = ? WHERE id = ?",
        (last_name, first_name, patronymic, rate, teacher_id),
    ) > 0


def delete_teacher(db: Database, teacher_id: int) -> bool:
    """Удаляет учителя.

    Raises:
        SchedulyError: у учителя есть активная нагрузка
            (trg_prevent_teacher_deletion).
    """
    try:
        return db.execute("DELETE FROM teachers WHERE id = ?", (teacher_id,)) > 0
    except sqlite3.IntegrityError as exc:
        raise _wrap_integrity_error(exc) from exc


# ============================================================
#  Предметы
# ============================================================

def list_subjects(db: Database) -> list[Subject]:
    rows = db.query("SELECT * FROM subjects ORDER BY name")
    return [Subject.from_row(row) for row in rows]


def add_subject(db: Database, name: str) -> int:
    return db.insert("INSERT INTO subjects (name) VALUES (?)", (name,))


def update_subject(db: Database, subject_id: int, name: str) -> bool:
    return db.execute("UPDATE subjects SET name = ? WHERE id = ?", (name, subject_id)) > 0


def delete_subject(db: Database, subject_id: int) -> bool:
    """Удаляет предмет.

    Raises:
        SchedulyError: предмет используется в программе по параллелям
            (trg_prevent_subject_deletion).
    """
    try:
        return db.execute("DELETE FROM subjects WHERE id = ?", (subject_id,)) > 0
    except sqlite3.IntegrityError as exc:
        raise _wrap_integrity_error(exc) from exc


# ============================================================
#  Предметы по параллелям (subjects_by_grade)
# ============================================================

_SUBJECTS_BY_GRADE_QUERY = """
    SELECT sbg.id, gl.grade, sub.name AS subject_name, dl.value AS difficulty
    FROM subjects_by_grade sbg
    JOIN subjects sub      ON sbg.subject_id = sub.id
    JOIN grade_levels gl   ON sbg.grade_level_id = gl.id
    JOIN difficulty_levels dl ON sbg.difficulty_id = dl.id
    ORDER BY gl.grade, sub.name
"""


def list_subjects_by_grade(db: Database) -> list[sqlite3.Row]:
    """Связки предмет-параллель-сложность, с расшифровкой для таблицы."""
    return db.query(_SUBJECTS_BY_GRADE_QUERY)


_DUPLICATE_SUBJECT_BY_GRADE_MESSAGE = "Этот предмет уже привязан к этой параллели!"


def _find_or_create_difficulty_id(conn: sqlite3.Connection, value: int) -> int:
    row = conn.execute("SELECT id FROM difficulty_levels WHERE value = ?", (value,)).fetchone()
    if row is not None:
        return row["id"]
    try:
        cur = conn.execute("INSERT INTO difficulty_levels (value) VALUES (?)", (value,))
    except sqlite3.IntegrityError as exc:
        raise _wrap_integrity_error(exc) from exc
    return cur.lastrowid


def add_subject_by_grade(
    db: Database,
    *,
    grade_level_id: int,
    subject_id: int,
    difficulty_value: int,
) -> int:
    """Привязывает предмет к параллели с баллом сложности.

    Балл сложности ищется в справочнике difficulty_levels, а если
    такого значения ещё нет — создаётся. Улучшение по сравнению с
    оригиналом: повторная привязка того же предмета к той же
    параллели отклоняется вместо тихого создания дубликата (в
    ReferencesControl.cs двойной клик по строке только подставлял
    значения в форму, и повторное нажатие «Добавить» создавало новую
    запись с тем же предметом и параллелью).

    Raises:
        SchedulyError: балл сложности вне допустимого диапазона
            СанПиН 1-13, либо такая привязка уже существует.
    """
    if difficulty_value <= 0:
        raise SchedulyError(_INVALID_DIFFICULTY_MESSAGE)

    with db.transaction() as conn:
        duplicate = conn.execute(
            "SELECT COUNT(*) FROM subjects_by_grade WHERE subject_id = ? AND grade_level_id = ?",
            (subject_id, grade_level_id),
        ).fetchone()[0]
        if duplicate > 0:
            raise SchedulyError(_DUPLICATE_SUBJECT_BY_GRADE_MESSAGE)

        difficulty_id = _find_or_create_difficulty_id(conn, difficulty_value)
        cur = conn.execute(
            """
            INSERT INTO subjects_by_grade (subject_id, grade_level_id, difficulty_id)
            VALUES (?, ?, ?)
            """,
            (subject_id, grade_level_id, difficulty_id),
        )
        return cur.lastrowid


def update_subject_by_grade(
    db: Database,
    subject_by_grade_id: int,
    *,
    grade_level_id: int,
    subject_id: int,
    difficulty_value: int,
) -> bool:
    """Изменяет привязку предмета к параллели и/или балл сложности.

    Не имеет прямого аналога в оригинале (там правки не было вовсе,
    см. add_subject_by_grade) — добавлено для полноценного
    редактирования вместо накопления дублей через повторное
    добавление.

    Raises:
        SchedulyError: балл сложности вне допустимого диапазона,
            либо такая привязка уже существует у другой записи.
    """
    if difficulty_value <= 0:
        raise SchedulyError(_INVALID_DIFFICULTY_MESSAGE)

    with db.transaction() as conn:
        duplicate = conn.execute(
            """
            SELECT COUNT(*) FROM subjects_by_grade
            WHERE subject_id = ? AND grade_level_id = ? AND id != ?
            """,
            (subject_id, grade_level_id, subject_by_grade_id),
        ).fetchone()[0]
        if duplicate > 0:
            raise SchedulyError(_DUPLICATE_SUBJECT_BY_GRADE_MESSAGE)

        difficulty_id = _find_or_create_difficulty_id(conn, difficulty_value)
        cur = conn.execute(
            """
            UPDATE subjects_by_grade
            SET subject_id = ?, grade_level_id = ?, difficulty_id = ?
            WHERE id = ?
            """,
            (subject_id, grade_level_id, difficulty_id, subject_by_grade_id),
        )
        return cur.rowcount > 0


def delete_subject_by_grade(db: Database, subject_by_grade_id: int) -> bool:
    """Удаляет связку предмет-параллель.

    Raises:
        SchedulyError: связка используется в нагрузке (обычное
            нарушение внешнего ключа — здесь нет отдельного триггера,
            как и в оригинале).
    """
    try:
        return db.execute(
            "DELETE FROM subjects_by_grade WHERE id = ?", (subject_by_grade_id,)
        ) > 0
    except sqlite3.IntegrityError as exc:
        raise _wrap_integrity_error(exc) from exc


# ============================================================
#  Кабинеты
# ============================================================

def list_classroom_types(db: Database) -> list[ClassroomType]:
    rows = db.query("SELECT * FROM classroom_types ORDER BY name")
    return [ClassroomType.from_row(row) for row in rows]


def list_classrooms(db: Database) -> list[sqlite3.Row]:
    return db.query(
        """
        SELECT cr.id, cr.number, cr.capacity, ct.name AS classroom_type
        FROM classrooms cr
        JOIN classroom_types ct ON cr.classroom_type_id = ct.id
        ORDER BY cr.number
        """
    )


def add_classroom(
    db: Database,
    *,
    number: int,
    capacity: int,
    classroom_type_id: int,
) -> int:
    """Добавляет кабинет, возвращает id новой записи.

    Raises:
        SchedulyError: кабинет с таким номером уже существует.
    """
    with db.transaction() as conn:
        duplicate = conn.execute(
            "SELECT COUNT(*) FROM classrooms WHERE number = ?", (number,)
        ).fetchone()[0]
        if duplicate > 0:
            raise SchedulyError(_DUPLICATE_CLASSROOM_NUMBER_MESSAGE)

        cur = conn.execute(
            "INSERT INTO classrooms (number, capacity, classroom_type_id) VALUES (?, ?, ?)",
            (number, capacity, classroom_type_id),
        )
        return cur.lastrowid


def update_classroom(
    db: Database,
    classroom_id: int,
    *,
    number: int,
    capacity: int,
    classroom_type_id: int,
) -> bool:
    """Обновляет кабинет. Некорректная вместимость (<= 0) молча
    заменяется значением по умолчанию, как и в оригинале."""
    if capacity <= 0:
        capacity = _DEFAULT_CAPACITY
    return db.execute(
        "UPDATE classrooms SET number = ?, capacity = ?, classroom_type_id = ? WHERE id = ?",
        (number, capacity, classroom_type_id, classroom_id),
    ) > 0


def delete_classroom(db: Database, classroom_id: int) -> bool:
    """Удаляет кабинет.

    Raises:
        SchedulyError: кабинет используется в расписании
            (trg_prevent_classroom_deletion).
    """
    try:
        return db.execute("DELETE FROM classrooms WHERE id = ?", (classroom_id,)) > 0
    except sqlite3.IntegrityError as exc:
        raise _wrap_integrity_error(exc) from exc


# ============================================================
#  Классы (параллель + буква)
# ============================================================

_CLASSES_QUERY = """
    SELECT cl.id, gl.grade, cll.letter, CAST(gl.grade AS TEXT) || cll.letter AS class_name
    FROM classes cl
    JOIN grade_levels gl  ON cl.grade_level_id = gl.id
    JOIN class_letters cll ON cl.letter_id = cll.id
    ORDER BY gl.grade, cll.letter
"""


def list_classes(db: Database) -> list[sqlite3.Row]:
    return db.query(_CLASSES_QUERY)


def get_class_name(db: Database, class_id: int) -> str | None:
    """Отображаемое имя класса (например, «5А») по его id."""
    row = db.query_one(
        """
        SELECT CAST(gl.grade AS TEXT) || cll.letter AS class_name
        FROM classes cl
        JOIN grade_levels gl   ON cl.grade_level_id = gl.id
        JOIN class_letters cll ON cl.letter_id      = cll.id
        WHERE cl.id = ?
        """,
        (class_id,),
    )
    return row["class_name"] if row is not None else None


def list_grade_levels(db: Database) -> list[GradeLevel]:
    rows = db.query("SELECT * FROM grade_levels ORDER BY grade")
    return [GradeLevel.from_row(row) for row in rows]


def list_class_letters(db: Database) -> list[ClassLetter]:
    rows = db.query("SELECT * FROM class_letters ORDER BY letter")
    return [ClassLetter.from_row(row) for row in rows]


def add_class(db: Database, *, grade_level_id: int, letter_id: int) -> int:
    return db.insert(
        "INSERT INTO classes (grade_level_id, letter_id) VALUES (?, ?)",
        (grade_level_id, letter_id),
    )


def update_class(db: Database, class_id: int, *, grade_level_id: int, letter_id: int) -> bool:
    return db.execute(
        "UPDATE classes SET grade_level_id = ?, letter_id = ? WHERE id = ?",
        (grade_level_id, letter_id, class_id),
    ) > 0


def delete_class(db: Database, class_id: int) -> bool:
    """Удаляет класс.

    Raises:
        SchedulyError: у класса есть нагрузка (обычное нарушение
            внешнего ключа — здесь нет отдельного триггера).
    """
    try:
        return db.execute("DELETE FROM classes WHERE id = ?", (class_id,)) > 0
    except sqlite3.IntegrityError as exc:
        raise _wrap_integrity_error(exc) from exc


def add_class_letter(db: Database, letter: str) -> int:
    """Добавляет новую букву класса в справочник.

    Raises:
        SchedulyError: буква не одна, не заглавная кириллица (А-Я),
            либо такая буква уже есть в справочнике.
    """
    letter = letter.strip().upper()
    if len(letter) != 1:
        raise SchedulyError(_INVALID_LETTER_LENGTH_MESSAGE)
    if not ("А" <= letter <= "Я"):
        raise SchedulyError(_INVALID_LETTER_RANGE_MESSAGE)

    with db.transaction() as conn:
        duplicate = conn.execute(
            "SELECT COUNT(*) FROM class_letters WHERE letter = ?", (letter,)
        ).fetchone()[0]
        if duplicate > 0:
            raise SchedulyError(f"Буква «{letter}» уже есть в справочнике.")

        cur = conn.execute("INSERT INTO class_letters (letter) VALUES (?)", (letter,))
        return cur.lastrowid
