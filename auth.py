from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from db import get_connection

SECRET_KEY = "rightdesk-test-secret"   # для учебного проекта; в реальной системе хранится вне кода
ALGORITHM = "HS256"
TOKEN_HOURS = 8

bearer = HTTPBearer()


def hash_password(password):
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def check_password(password, password_hash):
    return bcrypt.checkpw(password.encode(), password_hash.encode())


def create_token(user_id, role):
    payload = {
        "sub": str(user_id),
        "role": role,
        "exp": datetime.now(timezone.utc) + timedelta(hours=TOKEN_HOURS),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer)):
    """Достаёт пользователя по токену из заголовка Authorization: Bearer ..."""
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Неверный или просроченный токен")

    conn = get_connection()
    user = conn.execute(
        "SELECT id, login, role FROM users WHERE id = ?", (int(payload["sub"]),)
    ).fetchone()
    conn.close()
    if user is None:
        raise HTTPException(status_code=401, detail="Пользователь не найден")
    return dict(user)


def require_role(role):
    """Пускает только пользователей с нужной ролью: citizen или employee."""
    def checker(user=Depends(get_current_user)):
        if user["role"] != role:
            raise HTTPException(status_code=403, detail="Недостаточно прав")
        return user
    return checker
