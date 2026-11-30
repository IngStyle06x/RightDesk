"""Создание учётной записи сотрудника (для администратора).

Пример:
python add_employee.py ivanov Pass1234 "Иванов Иван Иванович" капитан инспектор GIBDD
Коды подразделений: POLICE, GIBDD, MIGRATION, CYBER, ECONOMIC, INTERNAL, OTHER, OFFICE
"""
import sys

from auth import hash_password
from db import get_connection

if len(sys.argv) != 7:
    print(__doc__)
    sys.exit(1)

login, password, name, rank, position, code = sys.argv[1:7]

conn = get_connection()
department = conn.execute("SELECT id FROM departments WHERE code = ?", (code,)).fetchone()
if department is None:
    print("Нет подразделения с кодом", code)
    sys.exit(1)
if conn.execute("SELECT id FROM users WHERE login = ?", (login,)).fetchone():
    print("Логин уже занят:", login)
    sys.exit(1)

cur = conn.cursor()
cur.execute(
    "INSERT INTO users (login, password_hash, role) VALUES (?, ?, 'employee')",
    (login, hash_password(password)),
)
cur.execute(
    "INSERT INTO employees (user_id, name, rank, position, department_id) VALUES (?, ?, ?, ?, ?)",
    (cur.lastrowid, name, rank, position, department["id"]),
)
conn.commit()
conn.close()
print("Сотрудник создан:", login)
