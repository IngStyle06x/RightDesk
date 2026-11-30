from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import require_role
from db import get_connection
from masking import mask_personal_data
from model_stub import MODEL_VERSION, predict

router = APIRouter()

LOW_CONFIDENCE = 0.6   # ниже этого порога обращение идёт в Канцелярию


class AppealData(BaseModel):
    text: str = Field(min_length=10, max_length=3000)


def get_citizen_id(conn, user_id):
    row = conn.execute("SELECT id FROM citizens WHERE user_id = ?", (user_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Профиль гражданина не найден")
    return row["id"]


@router.post("/api/appeals")
def create_appeal(data: AppealData, user=Depends(require_role("citizen"))):
    # 1. Прячем лишние персональные данные: в базу попадает уже замаскированный текст
    text = mask_personal_data(data.text)

    # 2. Модель определяет подразделение, срочность и уверенность
    code, urgent, confidence = predict(text)

    # 3. Если модель не уверена, обращение уходит в Канцелярию на ручную сортировку
    if confidence < LOW_CONFIDENCE:
        code = "OFFICE"
        status = "needs_review"
    else:
        status = "new"

    conn = get_connection()
    citizen_id = get_citizen_id(conn, user["id"])
    department = conn.execute(
        "SELECT id, name FROM departments WHERE code = ?", (code,)
    ).fetchone()

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO appeals (citizen_id, text, department_id, urgent, confidence, "
        "status, model_version, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (citizen_id, text, department["id"], int(urgent), confidence,
         status, MODEL_VERSION, now),
    )
    appeal_id = cur.lastrowid
    cur.execute(
        "INSERT INTO appeal_history (appeal_id, action, employee_id, created_at) "
        "VALUES (?, 'created', NULL, ?)",
        (appeal_id, now),
    )
    conn.commit()
    conn.close()

    return {
        "id": appeal_id,
        "status": status,
        "department": department["name"],
        "urgent": urgent,
    }


@router.get("/api/my/appeals")
def my_appeals(user=Depends(require_role("citizen"))):
    conn = get_connection()
    citizen_id = get_citizen_id(conn, user["id"])

    rows = conn.execute(
        "SELECT a.id, a.text, a.status, a.urgent, a.created_at, d.name AS department "
        "FROM appeals a JOIN departments d ON d.id = a.department_id "
        "WHERE a.citizen_id = ? ORDER BY a.created_at DESC",
        (citizen_id,),
    ).fetchall()

    result = []
    for row in rows:
        appeal = dict(row)
        responses = conn.execute(
            "SELECT r.text, r.created_at, e.name AS employee "
            "FROM responses r JOIN employees e ON e.id = r.employee_id "
            "WHERE r.appeal_id = ? ORDER BY r.created_at",
            (row["id"],),
        ).fetchall()
        appeal["responses"] = [dict(r) for r in responses]
        result.append(appeal)

    conn.close()
    return result
