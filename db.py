import sqlite3

DB_PATH = "rightdesk.db"

SCHEMA = """
CREATE TABLE departments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    code        TEXT NOT NULL UNIQUE,
    description TEXT
);

CREATE TABLE users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    login         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('citizen', 'employee'))
);

CREATE TABLE citizens (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id),
    name    TEXT NOT NULL,
    phone   TEXT,
    email   TEXT
);

CREATE TABLE employees (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL UNIQUE REFERENCES users(id),
    name          TEXT NOT NULL,
    rank          TEXT,
    position      TEXT,
    department_id INTEGER NOT NULL REFERENCES departments(id)
);

CREATE TABLE appeals (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    citizen_id    INTEGER NOT NULL REFERENCES citizens(id),
    text          TEXT NOT NULL,
    department_id INTEGER NOT NULL REFERENCES departments(id),
    urgent        INTEGER NOT NULL DEFAULT 0,
    confidence    REAL,
    status        TEXT NOT NULL CHECK (status IN
                  ('new', 'needs_review', 'in_progress', 'answered', 'closed')),
    model_version TEXT,
    created_at    TEXT NOT NULL
);

CREATE TABLE appeal_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    appeal_id   INTEGER NOT NULL REFERENCES appeals(id),
    action      TEXT NOT NULL,
    employee_id INTEGER REFERENCES employees(id),
    created_at  TEXT NOT NULL
);

CREATE TABLE responses (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    appeal_id   INTEGER NOT NULL REFERENCES appeals(id),
    employee_id INTEGER NOT NULL REFERENCES employees(id),
    text        TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE TABLE corrections (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    appeal_id         INTEGER NOT NULL REFERENCES appeals(id),
    old_department_id INTEGER NOT NULL REFERENCES departments(id),
    new_department_id INTEGER NOT NULL REFERENCES departments(id),
    employee_id       INTEGER NOT NULL REFERENCES employees(id),
    created_at        TEXT NOT NULL
);

CREATE INDEX idx_appeals_department ON appeals(department_id, status);
CREATE INDEX idx_appeals_citizen ON appeals(citizen_id);
"""


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_connection()
    conn.executescript(SCHEMA)
    conn.commit()
    conn.close()
