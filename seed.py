"""Создаёт базу rightdesk.db и заполняет её вымышленными данными.

Запуск: python seed.py
Все данные вымышленные, система тестовая.
"""
import os
import random
from datetime import datetime, timedelta

import bcrypt
from faker import Faker

from db import DB_PATH, get_connection, init_db

fake = Faker("ru_RU")
Faker.seed(42)
random.seed(42)

DEMO_PASSWORD = "demo123"
EMPLOYEES_PER_DEPARTMENT = 3   # 8 подразделений * 3 = 24 сотрудника
CITIZENS_COUNT = 100
APPEALS_COUNT = 1000
LOW_CONFIDENCE = 0.6           # ниже этого порога обращение уходит в Канцелярию

DEPARTMENTS = [
    ("Полиция общей юрисдикции", "POLICE", "Кража, хулиганство, шум, конфликты"),
    ("ГИБДД", "GIBDD", "ДТП, штрафы, нарушения ПДД"),
    ("Миграция и документы", "MIGRATION", "Паспорт, регистрация"),
    ("Киберполиция и мошенничество", "CYBER", "Звонки «из банка», фишинг"),
    ("Экономическая безопасность и противодействие коррупции", "ECONOMIC", "Взятки, хищения, экономические преступления"),
    ("Жалобы на действия сотрудников", "INTERNAL", "Собственная безопасность"),
    ("Прочее / не относится к МВД", "OTHER", "Обращения вне компетенции МВД"),
    ("Канцелярия", "OFFICE", "Ручная сортировка: уверенность модели ниже 0.6"),
]

RANKS = ["лейтенант", "старший лейтенант", "капитан", "майор", "подполковник"]
POSITIONS = ["инспектор", "старший инспектор", "оперуполномоченный", "дознаватель"]

# Короткие шаблоны только для наполнения базы.
# Настоящий датасет для обучения делается отдельным этапом.
NORMAL_TEXTS = {
    "POLICE": [
        "Соседи шумят по ночам в доме {street}, прошу принять меры.",
        "Из моего гаража украли велосипед, это произошло {days} дней назад.",
        "Группа подростков хулиганит во дворе {street}, бьют стёкла.",
    ],
    "GIBDD": [
        "Пришёл штраф за превышение скорости, но я не нарушал. Номер {plate}.",
        "На перекрёстке {street} не работает светофор, возникают пробки.",
        "Хочу оспорить протокол о нарушении ПДД, машина {plate}.",
    ],
    "MIGRATION": [
        "Подскажите, как заменить паспорт после смены фамилии.",
        "Не могу получить регистрацию по месту жительства уже {days} дней.",
        "Утерян паспорт, что нужно сделать для восстановления?",
    ],
    "CYBER": [
        "Мне позвонили «из банка» и узнавали код из СМС.",
        "Получил ссылку на сайт, похожий на банковский, подозреваю фишинг.",
        "Продавец на сайте объявлений взял предоплату и пропал.",
    ],
    "ECONOMIC": [
        "Директор управляющей компании требует деньги за подписание документов.",
        "Подозреваю хищение бюджетных средств при ремонте дороги {street}.",
        "Чиновник предложил решить вопрос за вознаграждение.",
    ],
    "INTERNAL": [
        "Сотрудник полиции нагрубил мне при обращении в отдел.",
        "Участковый отказался принимать моё заявление без причины.",
        "Прошу проверить действия инспектора, который остановил меня на {street}.",
    ],
    "OTHER": [
        "Подскажите, где оформить субсидию на оплату коммунальных услуг.",
        "У меня проблема с трудовым договором, куда обратиться?",
        "В подъезде протекает крыша, управляющая компания не реагирует.",
    ],
}

URGENT_TEXTS = [
    ("POLICE", "Муж избивает меня прямо сейчас, адрес {street}, помогите!"),
    ("POLICE", "Мой сын пропал, ему {age} лет, не вернулся домой со вчерашнего дня."),
    ("POLICE", "Во дворе {street} вооружённый человек угрожает прохожим."),
    ("GIBDD", "На трассе серьёзное ДТП, есть пострадавшие, нужна помощь."),
    ("CYBER", "Прямо сейчас мошенники убеждают мою маму перевести все сбережения."),
]

STATUS_CHOICES = ["new", "in_progress", "answered", "closed"]
STATUS_WEIGHTS = [30, 20, 25, 25]

ANSWERS = [
    "Ваше обращение рассмотрено, материал передан в работу.",
    "Спасибо за обращение. Проверка проведена, меры приняты.",
    "Ваше обращение зарегистрировано, ожидайте уведомления.",
]


def hash_password(password):
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def random_date(days_back=90):
    delta = timedelta(seconds=random.randint(0, days_back * 24 * 3600))
    return (datetime.now() - delta).replace(microsecond=0)


def fill_text(template):
    return template.format(
        street=fake.street_address(),
        plate=fake.license_plate(),
        days=random.randint(2, 30),
        age=random.randint(5, 16),
    )


def add_user(cur, login, password_hash, role):
    cur.execute(
        "INSERT INTO users (login, password_hash, role) VALUES (?, ?, ?)",
        (login, password_hash, role),
    )
    return cur.lastrowid


def main():
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    init_db()

    conn = get_connection()
    cur = conn.cursor()

    # Один хеш на всех: bcrypt медленный, а пароль у тестовых аккаунтов общий
    password_hash = hash_password(DEMO_PASSWORD)

    # 1. Подразделения
    dept_ids = {}
    for name, code, description in DEPARTMENTS:
        cur.execute(
            "INSERT INTO departments (name, code, description) VALUES (?, ?, ?)",
            (name, code, description),
        )
        dept_ids[code] = cur.lastrowid

    # 2. Сотрудники
    employees_by_dept = {code: [] for code in dept_ids}
    number = 1
    for code, dept_id in dept_ids.items():
        for _ in range(EMPLOYEES_PER_DEPARTMENT):
            user_id = add_user(cur, f"emp{number:03d}", password_hash, "employee")
            cur.execute(
                "INSERT INTO employees (user_id, name, rank, position, department_id) "
                "VALUES (?, ?, ?, ?, ?)",
                (user_id, fake.name(), random.choice(RANKS), random.choice(POSITIONS), dept_id),
            )
            employees_by_dept[code].append(cur.lastrowid)
            number += 1

    # 3. Граждане
    citizen_ids = []
    for number in range(1, CITIZENS_COUNT + 1):
        user_id = add_user(cur, f"user{number:03d}", password_hash, "citizen")
        cur.execute(
            "INSERT INTO citizens (user_id, name, phone, email) VALUES (?, ?, ?, ?)",
            (user_id, fake.name(), fake.phone_number(), fake.email()),
        )
        citizen_ids.append(cur.lastrowid)

    # 4. Демо-аккаунты (понятные логины для показа)
    demo_citizen = add_user(cur, "citizen", password_hash, "citizen")
    cur.execute(
        "INSERT INTO citizens (user_id, name, phone, email) VALUES (?, ?, ?, ?)",
        (demo_citizen, "Иванов Иван Иванович", "+7 900 000-00-00", "ivanov@example.com"),
    )
    citizen_ids.append(cur.lastrowid)

    demo_officer = add_user(cur, "officer", password_hash, "employee")
    cur.execute(
        "INSERT INTO employees (user_id, name, rank, position, department_id) "
        "VALUES (?, ?, ?, ?, ?)",
        (demo_officer, "Петров Пётр Петрович", "капитан", "старший инспектор", dept_ids["POLICE"]),
    )
    employees_by_dept["POLICE"].append(cur.lastrowid)

    demo_clerk = add_user(cur, "clerk", password_hash, "employee")
    cur.execute(
        "INSERT INTO employees (user_id, name, rank, position, department_id) "
        "VALUES (?, ?, ?, ?, ?)",
        (demo_clerk, "Сидорова Анна Сергеевна", "лейтенант", "инспектор", dept_ids["OFFICE"]),
    )
    employees_by_dept["OFFICE"].append(cur.lastrowid)

    # 5. Обращения
    real_codes = [c for c in dept_ids if c != "OFFICE"]
    for _ in range(APPEALS_COUNT):
        urgent = random.random() < 0.12
        if urgent:
            true_code, template = random.choice(URGENT_TEXTS)
        else:
            true_code = random.choice(real_codes)
            template = random.choice(NORMAL_TEXTS[true_code])
        text = fill_text(template)

        confidence = round(random.uniform(0.5, 0.99), 2)
        created = random_date()
        fmt = "%Y-%m-%d %H:%M:%S"

        if confidence < LOW_CONFIDENCE:
            # Модель не уверена: Канцелярия, ручная сортировка
            dept_code = "OFFICE"
            status = "needs_review"
        else:
            dept_code = true_code
            status = random.choices(STATUS_CHOICES, STATUS_WEIGHTS)[0]

        cur.execute(
            "INSERT INTO appeals (citizen_id, text, department_id, urgent, confidence, "
            "status, model_version, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (random.choice(citizen_ids), text, dept_ids[dept_code], int(urgent),
             confidence, status, "seed-v0", created.strftime(fmt)),
        )
        appeal_id = cur.lastrowid

        def history(action, employee_id, when):
            cur.execute(
                "INSERT INTO appeal_history (appeal_id, action, employee_id, created_at) "
                "VALUES (?, ?, ?, ?)",
                (appeal_id, action, employee_id, when.strftime(fmt)),
            )

        history("created", None, created)
        employee_id = random.choice(employees_by_dept[dept_code])
        when = created

        # Часть обращений была переадресована: модель ошиблась, сотрудник исправил
        if dept_code != "OFFICE" and random.random() < 0.08:
            wrong_code = random.choice([c for c in real_codes if c != dept_code])
            wrong_employee = random.choice(employees_by_dept[wrong_code])
            when += timedelta(minutes=random.randint(5, 120))
            cur.execute(
                "INSERT INTO corrections (appeal_id, old_department_id, new_department_id, "
                "employee_id, created_at) VALUES (?, ?, ?, ?, ?)",
                (appeal_id, dept_ids[wrong_code], dept_ids[dept_code],
                 wrong_employee, when.strftime(fmt)),
            )
            history("redirected", wrong_employee, when)

        if status in ("in_progress", "answered", "closed"):
            when += timedelta(minutes=random.randint(5, 600))
            history("accepted", employee_id, when)

        if status in ("answered", "closed"):
            when += timedelta(minutes=random.randint(30, 3000))
            cur.execute(
                "INSERT INTO responses (appeal_id, employee_id, text, created_at) "
                "VALUES (?, ?, ?, ?)",
                (appeal_id, employee_id, random.choice(ANSWERS), when.strftime(fmt)),
            )
            history("answered", employee_id, when)

        if status == "closed":
            when += timedelta(minutes=random.randint(10, 600))
            history("closed", employee_id, when)

    conn.commit()
    conn.close()
    print("База создана:", DB_PATH)


if __name__ == "__main__":
    main()
