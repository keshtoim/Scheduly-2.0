-- ============================================================
--  Scheduly 2.0 — схема базы данных (SQLite)
--  Идентификаторы таблиц/колонок — на английском (snake_case),
--  комментарии и данные — на русском.
--  Файл базы: scheduly.db (создаётся рядом с приложением).
--
--  Модель данных унаследована от Scheduly 1.0 (C# / WinForms):
--    • grade_levels + class_letters -> classes (параллель + буква)
--    • workload.subgroup            — деление класса на подгруппы
--                                      (NULL = весь класс, 1/2 = подгруппа)
--    • schedule.week_parity         — предметы раз в 2 недели
--                                      (0 = каждую, 1 = нечётные, 2 = чётные)
--
--  Внешние ключи должны быть включены при каждом подключении:
--    PRAGMA foreign_keys = ON;
-- ============================================================

PRAGMA foreign_keys = ON;

-- ============================================================
--  ТАБЛИЦЫ-СПРАВОЧНИКИ
-- ============================================================

-- Параллели классов (1-11)
CREATE TABLE grade_levels (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    grade INTEGER NOT NULL CHECK (grade >= 1 AND grade <= 11)
);

-- Буквы классов (только кириллица А-Я)
CREATE TABLE class_letters (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    letter TEXT NOT NULL CHECK (letter GLOB '[А-Я]')
);

-- Классы (комбинация параллели и буквы)
CREATE TABLE classes (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    grade_level_id INTEGER NOT NULL REFERENCES grade_levels(id),
    letter_id      INTEGER NOT NULL REFERENCES class_letters(id)
);

-- Учителя
CREATE TABLE teachers (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    last_name  TEXT NOT NULL,
    first_name TEXT NOT NULL,
    patronymic TEXT NOT NULL,
    rate       REAL CHECK (rate > 0)
);

-- Предметы
CREATE TABLE subjects (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL
);

-- Сложность (баллы СанПиН 1-13)
CREATE TABLE difficulty_levels (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    value INTEGER NOT NULL CHECK (value >= 1 AND value <= 13)
);

-- Предмет по параллели (предмет + параллель + балл сложности)
CREATE TABLE subjects_by_grade (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    difficulty_id   INTEGER NOT NULL REFERENCES difficulty_levels(id),
    grade_level_id  INTEGER NOT NULL REFERENCES grade_levels(id),
    subject_id      INTEGER NOT NULL REFERENCES subjects(id)
);

-- Нагрузка (учитель + класс + предмет + часы в неделю + подгруппа)
-- subgroup: NULL = весь класс, 1 = первая подгруппа, 2 = вторая подгруппа
CREATE TABLE workload (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    teacher_id          INTEGER NOT NULL REFERENCES teachers(id),
    class_id            INTEGER NOT NULL REFERENCES classes(id),
    hours_per_week      INTEGER CHECK (hours_per_week >= 0 AND hours_per_week <= 20),
    subject_by_grade_id INTEGER NOT NULL REFERENCES subjects_by_grade(id),
    subgroup            INTEGER DEFAULT NULL CHECK (subgroup IS NULL OR subgroup IN (1, 2))
);

-- Типы кабинетов
CREATE TABLE classroom_types (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL
        CHECK (name IN (
            'Обычный', 'Компьютерный класс',
            'Спортзал', 'Лаборатория химии/физики', 'Мастерская'))
);

-- Кабинеты
CREATE TABLE classrooms (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    number            INTEGER NOT NULL,
    capacity          INTEGER CHECK (capacity > 0),
    classroom_type_id INTEGER NOT NULL REFERENCES classroom_types(id)
);

-- Дни недели (справочник)
CREATE TABLE days_of_week (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL
);

-- Номера уроков (справочник, 1-8)
CREATE TABLE lesson_numbers (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    number INTEGER NOT NULL CHECK (number >= 1 AND number <= 8)
);

-- Расписание (нагрузка + кабинет + день + урок + чётность недели)
-- week_parity: 0 = каждую неделю, 1 = нечётные недели, 2 = чётные недели
-- Уникальность кабинета контролируется триггером trg_prevent_double_booking
-- с учётом перекрытия чётностей (нельзя поставить в один кабинет "каждую нед."
-- и "нечётные" — они пересекаются; но "нечётные" и "чётные" в одном кабинете
-- разрешено).
CREATE TABLE schedule (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    workload_id      INTEGER NOT NULL REFERENCES workload(id),
    classroom_id     INTEGER NOT NULL REFERENCES classrooms(id),
    day_of_week_id   INTEGER NOT NULL REFERENCES days_of_week(id),
    lesson_number_id INTEGER NOT NULL REFERENCES lesson_numbers(id),
    week_parity      INTEGER NOT NULL DEFAULT 0 CHECK (week_parity IN (0, 1, 2))
);

-- Роли пользователей
CREATE TABLE roles (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE
);

-- Учётные записи пользователей
CREATE TABLE users (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    username     TEXT NOT NULL UNIQUE,
    password     TEXT NOT NULL,
    display_name TEXT NOT NULL,
    role_id      INTEGER NOT NULL REFERENCES roles(id),
    is_active    INTEGER NOT NULL DEFAULT 1
);

-- ============================================================
--  ТРИГГЕРЫ ЦЕЛОСТНОСТИ
-- ============================================================

-- Запрет двойного бронирования кабинета с учётом чётности недели.
-- Конфликт есть, если чётности перекрываются:
--   0 (каждую нед.) конфликтует с 0, 1 и 2 — он присутствует на всех неделях.
--   1 (нечётные) конфликтует с 0 и 1, но НЕ с 2.
--   2 (чётные)   конфликтует с 0 и 2, но НЕ с 1.
CREATE TRIGGER trg_prevent_double_booking
BEFORE INSERT ON schedule
FOR EACH ROW
WHEN EXISTS (
    SELECT 1 FROM schedule s
    WHERE s.classroom_id     = NEW.classroom_id
      AND s.day_of_week_id   = NEW.day_of_week_id
      AND s.lesson_number_id = NEW.lesson_number_id
      AND (s.week_parity = 0 OR NEW.week_parity = 0 OR s.week_parity = NEW.week_parity)
)
BEGIN
    SELECT RAISE(ABORT, 'Кабинет уже занят в это время!');
END;

-- Запрет удаления кабинета, используемого в расписании
CREATE TRIGGER trg_prevent_classroom_deletion
BEFORE DELETE ON classrooms
FOR EACH ROW
WHEN EXISTS (SELECT 1 FROM schedule s WHERE s.classroom_id = OLD.id)
BEGIN
    SELECT RAISE(ABORT, 'Нельзя удалить кабинет — он используется в расписании!');
END;

-- Запрет удаления учителя с активной нагрузкой
CREATE TRIGGER trg_prevent_teacher_deletion
BEFORE DELETE ON teachers
FOR EACH ROW
WHEN EXISTS (SELECT 1 FROM workload w WHERE w.teacher_id = OLD.id)
BEGIN
    SELECT RAISE(ABORT, 'Нельзя удалить учителя — у него есть активная нагрузка!');
END;

-- Запрет удаления предмета, используемого в программе по параллелям
CREATE TRIGGER trg_prevent_subject_deletion
BEFORE DELETE ON subjects
FOR EACH ROW
WHEN EXISTS (SELECT 1 FROM subjects_by_grade sbg WHERE sbg.subject_id = OLD.id)
BEGIN
    SELECT RAISE(ABORT, 'Нельзя удалить предмет — он используется в программе по параллелям!');
END;

-- ============================================================
--  ПРЕДСТАВЛЕНИЯ (VIEW)
-- ============================================================

-- Полное расписание — основной вид, включает чётность недели и подгруппу
CREATE VIEW schedule_view AS
SELECT
    s.id                       AS schedule_id,
    s.workload_id,
    s.classroom_id,
    cr.number                  AS classroom_number,
    ct.name                    AS classroom_type,
    d.id                       AS day_of_week_id,
    d.name                     AS day_of_week,
    ln.id                      AS lesson_number_id,
    ln.number                  AS lesson_number,
    w.teacher_id,
    t.last_name || ' ' || t.first_name || ' ' || t.patronymic AS teacher_full_name,
    t.last_name,
    t.first_name,
    t.patronymic,
    w.class_id,
    CAST(gl.grade AS TEXT) || cl.letter AS class_name,
    gl.grade,
    cl.letter,
    sbg.id                     AS subject_by_grade_id,
    sub.name                   AS subject_name,
    dl.value                   AS difficulty,
    s.week_parity,
    CASE s.week_parity
        WHEN 0 THEN ''
        WHEN 1 THEN '[Нч]'
        ELSE '[Чт]'
    END AS week_parity_label,
    w.subgroup,
    CASE
        WHEN w.subgroup IS NULL THEN ''
        WHEN w.subgroup = 1    THEN '[П1]'
        ELSE '[П2]'
    END AS subgroup_label
FROM schedule s
JOIN workload w           ON s.workload_id      = w.id
JOIN teachers t            ON w.teacher_id       = t.id
JOIN classes cl2           ON w.class_id         = cl2.id
JOIN grade_levels gl       ON cl2.grade_level_id = gl.id
JOIN class_letters cl      ON cl2.letter_id      = cl.id
JOIN subjects_by_grade sbg ON w.subject_by_grade_id = sbg.id
JOIN subjects sub          ON sbg.subject_id     = sub.id
JOIN difficulty_levels dl  ON sbg.difficulty_id   = dl.id
JOIN classrooms cr         ON s.classroom_id     = cr.id
JOIN classroom_types ct    ON cr.classroom_type_id = ct.id
JOIN days_of_week d        ON s.day_of_week_id   = d.id
JOIN lesson_numbers ln     ON s.lesson_number_id = ln.id;

-- Нагрузка с количеством поставленных уроков и типом (весь класс / подгруппа)
CREATE VIEW workload_view AS
SELECT
    w.id                       AS workload_id,
    w.teacher_id,
    t.last_name || ' ' || t.first_name || ' ' || t.patronymic AS teacher_full_name,
    w.class_id,
    CAST(gl.grade AS TEXT) || cl.letter AS class_name,
    gl.grade,
    sub.name                   AS subject_name,
    dl.value                   AS difficulty,
    w.hours_per_week,
    w.subgroup,
    CASE
        WHEN w.subgroup IS NULL THEN 'Весь класс'
        WHEN w.subgroup = 1    THEN 'Подгруппа 1'
        ELSE 'Подгруппа 2'
    END AS subgroup_label,
    (SELECT COUNT(*) FROM schedule s WHERE s.workload_id = w.id) AS lessons_placed
FROM workload w
JOIN teachers t            ON w.teacher_id       = t.id
JOIN classes cl2           ON w.class_id         = cl2.id
JOIN grade_levels gl       ON cl2.grade_level_id = gl.id
JOIN class_letters cl      ON cl2.letter_id      = cl.id
JOIN subjects_by_grade sbg ON w.subject_by_grade_id = sbg.id
JOIN subjects sub          ON sbg.subject_id     = sub.id
JOIN difficulty_levels dl  ON sbg.difficulty_id   = dl.id;

-- Конфликты расписания.
-- Конфликт = одинаковый учитель ИЛИ один кабинет в одно время с
-- перекрывающейся чётностью. Чётности не перекрываются только у пары
-- (1, 2) — нечётные и чётные не пересекаются.
CREATE VIEW conflicts_view AS
SELECT DISTINCT
    s1.id                      AS schedule_id_1,
    s2.id                      AS schedule_id_2,
    d.name                     AS day_of_week,
    d.id                       AS day_of_week_id,
    ln.number                  AS lesson_number,
    ln.id                      AS lesson_number_id,
    CAST(gl1.grade AS TEXT) || cl1.letter AS class_name_1,
    CAST(gl2.grade AS TEXT) || cl2b.letter AS class_name_2,
    t1.last_name || ' ' || t1.first_name || ' ' || t1.patronymic AS teacher_1,
    t2.last_name || ' ' || t2.first_name || ' ' || t2.patronymic AS teacher_2,
    sub1.name                  AS subject_1,
    sub2.name                  AS subject_2,
    CASE WHEN w1.teacher_id = w2.teacher_id THEN 'учитель' ELSE 'кабинет' END AS conflict_type
FROM schedule s1
JOIN schedule s2          ON s1.day_of_week_id   = s2.day_of_week_id
                          AND s1.lesson_number_id = s2.lesson_number_id
                          AND s1.id               < s2.id
                          AND (s1.week_parity = 0 OR s2.week_parity = 0
                               OR s1.week_parity = s2.week_parity)
JOIN workload w1           ON s1.workload_id = w1.id
JOIN workload w2           ON s2.workload_id = w2.id
JOIN teachers t1           ON w1.teacher_id  = t1.id
JOIN teachers t2           ON w2.teacher_id  = t2.id
JOIN classes cla1          ON w1.class_id    = cla1.id
JOIN classes cla2          ON w2.class_id    = cla2.id
JOIN grade_levels gl1      ON cla1.grade_level_id = gl1.id
JOIN grade_levels gl2      ON cla2.grade_level_id = gl2.id
JOIN class_letters cl1     ON cla1.letter_id      = cl1.id
JOIN class_letters cl2b    ON cla2.letter_id      = cl2b.id
JOIN subjects_by_grade sbg1 ON w1.subject_by_grade_id = sbg1.id
JOIN subjects_by_grade sbg2 ON w2.subject_by_grade_id = sbg2.id
JOIN subjects sub1         ON sbg1.subject_id = sub1.id
JOIN subjects sub2         ON sbg2.subject_id = sub2.id
JOIN days_of_week d        ON s1.day_of_week_id   = d.id
JOIN lesson_numbers ln     ON s1.lesson_number_id = ln.id
WHERE w1.teacher_id = w2.teacher_id
   OR s1.classroom_id = s2.classroom_id;

-- ============================================================
--  ЗАПОЛНЕНИЕ БАЗОВЫХ СПРАВОЧНИКОВ
-- ============================================================

INSERT INTO grade_levels (grade) VALUES (1),(2),(3),(4),(5),(6),(7),(8),(9),(10),(11);
INSERT INTO class_letters (letter) VALUES ('А'),('Б');
INSERT INTO classes (grade_level_id, letter_id) VALUES
(1,1),(1,2),(2,1),(2,2),(3,1),(3,2),(4,1),(4,2),
(5,1),(5,2),(6,1),(6,2),(7,1),(7,2),(8,1),(8,2),
(9,1),(9,2),(10,1),(10,2),(11,1);

INSERT INTO difficulty_levels (value) VALUES
(1),(2),(3),(4),(5),(6),(7),(8),(9),(10),(11),(12),(13);

INSERT INTO classroom_types (name) VALUES
('Обычный'),('Компьютерный класс'),('Спортзал'),
('Лаборатория химии/физики'),('Мастерская');

INSERT INTO days_of_week (name) VALUES
('Понедельник'),('Вторник'),('Среда'),('Четверг'),('Пятница');

INSERT INTO lesson_numbers (number) VALUES (1),(2),(3),(4),(5),(6),(7),(8);

INSERT INTO roles (name) VALUES
('Администратор'),('Заместитель директора'),('Учитель');
