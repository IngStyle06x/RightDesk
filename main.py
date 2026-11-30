import os
from typing import Optional

from fastapi import Depends, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi_offline import FastAPIOffline
from pydantic import BaseModel, Field

from appeals import router as appeals_router
from auth import check_password, create_token, get_current_user, hash_password
from db import get_connection
from staff import router as staff_router

app = FastAPIOffline(title="RightDesk (тестовая система, все данные вымышленные)")
app.include_router(appeals_router)
app.include_router(staff_router)


class RegisterData(BaseModel):
    login: str = Field(min_length=3, max_length=30)
    password: str = Field(min_length=6, max_length=100)
    name: str = Field(min_length=2, max_length=100)
    phone: Optional[str] = None
    email: Optional[str] = None


class LoginData(BaseModel):
    login: str
    password: str


@app.post("/api/auth/register")
def register(data: RegisterData):
    conn = get_connection()
    exists = conn.execute("SELECT id FROM users WHERE login = ?", (data.login,)).fetchone()
    if exists:
        conn.close()
        raise HTTPException(status_code=400, detail="Такой логин уже занят")

    cur = conn.cursor()
    cur.execute(
        "INSERT INTO users (login, password_hash, role) VALUES (?, ?, 'citizen')",
        (data.login, hash_password(data.password)),
    )
    user_id = cur.lastrowid
    cur.execute(
        "INSERT INTO citizens (user_id, name, phone, email) VALUES (?, ?, ?, ?)",
        (user_id, data.name, data.phone, data.email),
    )
    conn.commit()
    conn.close()

    return {"access_token": create_token(user_id, "citizen"), "role": "citizen"}


@app.post("/api/auth/login")
def login(data: LoginData):
    conn = get_connection()
    user = conn.execute(
        "SELECT id, password_hash, role FROM users WHERE login = ?", (data.login,)
    ).fetchone()
    conn.close()

    # Одно и то же сообщение для неверного логина и пароля
    if user is None or not check_password(data.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Неверный логин или пароль")

    return {"access_token": create_token(user["id"], user["role"]), "role": user["role"]}


@app.get("/api/me")
def me(user=Depends(get_current_user)):
    """Профиль текущего пользователя: имя, а для сотрудника ещё звание и подразделение."""
    conn = get_connection()
    if user["role"] == "citizen":
        row = conn.execute(
            "SELECT name, phone, email FROM citizens WHERE user_id = ?", (user["id"],)
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT e.name, e.rank, e.position, d.id AS department_id, d.name AS department "
            "FROM employees e JOIN departments d ON d.id = e.department_id "
            "WHERE e.user_id = ?",
            (user["id"],),
        ).fetchone()
    conn.close()
    return {"login": user["login"], "role": user["role"], **dict(row)}


# Страницы сайта. Подключаем в самом конце, чтобы не перекрыть запросы /api/...
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
