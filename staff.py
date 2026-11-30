from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import get_current_user, require_role
from db import get_connection

router = APIRouter()

ACTIVE = ("new", "needs_review", "in_progress")


class ChangeData(BaseModel):
    action: str                      # accept / redirect / close
    department_id: Optional[int] = None


class ResponseData(BaseModel):
    text: str = Field(min_length=3, max_length=3000)


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_employee(conn, user_id):
    row = conn.execute(
        "SELECT id, department_id FROM employees WHERE user_id = ?", (user_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Профиль сотрудника не найден")
    return row


def get_own_appeal(conn, appeal_id, department_id):
    """Сотрудник видит только обращения своего подразделения."""
    appeal = conn.execute(
        "SELECT * FROM appeals WHERE id = ? AND department_id = ?",
        (appeal_id, department_id),
    ).fetchone()
    if appeal is None:
        raise HTTPException(status_code=404, detail="Обращение не найдено")
    return appeal


def add_history(conn, appeal_id, action, employee_id):
    conn.execute(
        "INSERT INTO appeal_history (appeal_id, action, employee_id, created_at) "
        "VALUES (?, ?, ?, ?)",
        (appeal_id, action, employee_id, now()),
    )


@router.get("/api/departments")
def departments(user=Depends(get_current_user)):
    conn = get_connection()
    rows = conn.execute("SELECT id, name, code FROM departments ORDER BY id").fetchall()
    conn.close()
    return [dict(r) for r in rows]


@router.get("/api/appeals")
def queue(status: Optional[str] = None, urgent: Optional[bool] = None,
          search: Optional[str] = None, user=Depends(require_role("employee"))):
    conn = get_connection()
    employee = get_employee(conn, user["id"])

    sql = ("SELECT id, text, status, urgent, confidence, created_at FROM appeals "
           "WHERE department_id = ?")
    params = [employee["department_id"]]
    if status:
        sql += " AND status = ?"
        params.append(status)
    if urgent:
        sql += " AND urgent = 1"
    if search:
        sql += " AND text LIKE ?"
        params.append("%" + search + "%")
    # Сначала активные, среди них срочные, дальше новые сверху
    sql += (" ORDER BY CASE WHEN status IN ('new', 'needs_review', 'in_progress') "
            "THEN 0 ELSE 1 END, urgent DESC, created_at DESC LIMIT 200")

    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@router.get("/api/appeals/{appeal_id}")
def appeal_card(appeal_id: int, user=Depends(require_role("employee"))):
    conn = get_connection()
    employee = get_employee(conn, user["id"])
    get_own_appeal(conn, appeal_id, employee["department_id"])

    appeal = conn.execute(
        "SELECT a.id, a.text, a.status, a.urgent, a.confidence, a.model_version, "
        "a.created_at, d.name AS department, c.name AS citizen_name "
        "FROM appeals a JOIN departments d ON d.id = a.department_id "
        "JOIN citizens c ON c.id = a.citizen_id WHERE a.id = ?",
        (appeal_id,),
    ).fetchone()
    history = conn.execute(
        "SELECT h.action, h.created_at, e.name AS employee FROM appeal_history h "
        "LEFT JOIN employees e ON e.id = h.employee_id "
        "WHERE h.appeal_id = ? ORDER BY h.created_at, h.id",
        (appeal_id,),
    ).fetchall()
    responses = conn.execute(
        "SELECT r.text, r.created_at, e.name AS employee FROM responses r "
        "JOIN employees e ON e.id = r.employee_id "
        "WHERE r.appeal_id = ? ORDER BY r.created_at",
        (appeal_id,),
    ).fetchall()
    conn.close()

    result = dict(appeal)
    result["history"] = [dict(h) for h in history]
    result["responses"] = [dict(r) for r in responses]
    return result


@router.patch("/api/appeals/{appeal_id}")
def change_appeal(appeal_id: int, data: ChangeData, user=Depends(require_role("employee"))):
    conn = get_connection()
    employee = get_employee(conn, user["id"])
    appeal = get_own_appeal(conn, appeal_id, employee["department_id"])
    status = appeal["status"]

    if data.action == "accept":
        if status not in ("new", "needs_review"):
            conn.close()
            raise HTTPException(status_code=400, detail="Принять можно только новое обращение")
        conn.execute("UPDATE appeals SET status = 'in_progress' WHERE id = ?", (appeal_id,))
        add_history(conn, appeal_id, "accepted", employee["id"])

    elif data.action == "redirect":
        if status not in ACTIVE:
            conn.close()
            raise HTTPException(status_code=400, detail="Нельзя переадресовать обработанное обращение")
        new_dept = conn.execute(
            "SELECT id, code FROM departments WHERE id = ?", (data.department_id,)
        ).fetchone()
        if new_dept is None or new_dept["code"] == "OFFICE":
            conn.close()
            raise HTTPException(status_code=400, detail="Выберите подразделение для переадресации")
        if new_dept["id"] == appeal["department_id"]:
            conn.close()
            raise HTTPException(status_code=400, detail="Обращение уже находится в этом подразделении")
        conn.execute(
            "UPDATE appeals SET department_id = ?, status = 'new' WHERE id = ?",
            (new_dept["id"], appeal_id),
        )
        # Исправление сохраняем: оно пригодится для дообучения модели
        conn.execute(
            "INSERT INTO corrections (appeal_id, old_department_id, new_department_id, "
            "employee_id, created_at) VALUES (?, ?, ?, ?, ?)",
            (appeal_id, appeal["department_id"], new_dept["id"], employee["id"], now()),
        )
        add_history(conn, appeal_id, "redirected", employee["id"])

    elif data.action == "close":
        if status not in ("in_progress", "answered"):
            conn.close()
            raise HTTPException(status_code=400, detail="Закрыть можно обращение в работе или с ответом")
        conn.execute("UPDATE appeals SET status = 'closed' WHERE id = ?", (appeal_id,))
        add_history(conn, appeal_id, "closed", employee["id"])

    else:
        conn.close()
        raise HTTPException(status_code=400, detail="Неизвестное действие")

    conn.commit()
    conn.close()
    return {"ok": True}


@router.post("/api/appeals/{appeal_id}/response")
def answer_appeal(appeal_id: int, data: ResponseData, user=Depends(require_role("employee"))):
    conn = get_connection()
    employee = get_employee(conn, user["id"])
    appeal = get_own_appeal(conn, appeal_id, employee["department_id"])

    if appeal["status"] in ("new", "needs_review"):
        conn.close()
        raise HTTPException(status_code=400, detail="Сначала примите обращение в работу")
    if appeal["status"] == "closed":
        conn.close()
        raise HTTPException(status_code=400, detail="Обращение уже закрыто")

    conn.execute(
        "INSERT INTO responses (appeal_id, employee_id, text, created_at) VALUES (?, ?, ?, ?)",
        (appeal_id, employee["id"], data.text, now()),
    )
    conn.execute("UPDATE appeals SET status = 'answered' WHERE id = ?", (appeal_id,))
    add_history(conn, appeal_id, "answered", employee["id"])
    conn.commit()
    conn.close()
    return {"ok": True}


@router.get("/api/stats")
def stats(user=Depends(require_role("employee"))):
    conn = get_connection()
    employee = get_employee(conn, user["id"])
    dept = employee["department_id"]

    by_status = {"new": 0, "needs_review": 0, "in_progress": 0, "answered": 0, "closed": 0}
    rows = conn.execute(
        "SELECT status, COUNT(*) AS n FROM appeals WHERE department_id = ? GROUP BY status",
        (dept,),
    ).fetchall()
    for row in rows:
        by_status[row["status"]] = row["n"]

    total = sum(by_status.values())
    urgent = conn.execute(
        "SELECT COUNT(*) FROM appeals WHERE department_id = ? AND urgent = 1", (dept,)
    ).fetchone()[0]
    corrected = conn.execute(
        "SELECT COUNT(DISTINCT a.id) FROM appeals a JOIN corrections c ON c.appeal_id = a.id "
        "WHERE a.department_id = ?",
        (dept,),
    ).fetchone()[0]
    conn.close()

    return {"total": total, "by_status": by_status, "urgent": urgent, "corrected": corrected}
