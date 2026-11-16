"""Veri erişimi katmanı: SQL sorguları (SELECT, INSERT, UPDATE).

Bu modül iş kuralı içermez; yalnızca ham verileri okur/yazar.
"""

from .database import get_db

OPEN_STATUSES = ("Yapılacak", "Devam Ediyor")


def _row(row):
    return dict(row) if row is not None else None


# ---------------------------------------------------------------- projects
def list_projects():
    rows = get_db().execute(
        """
        SELECT p.id, p.name,
               (SELECT COUNT(*) FROM project_members pm WHERE pm.project_id = p.id) AS member_count,
               (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id)             AS task_count,
               (SELECT COUNT(*) FROM tasks t
                 WHERE t.project_id = p.id AND t.status IN (?, ?))                  AS open_task_count
          FROM projects p
         ORDER BY p.id
        """,
        OPEN_STATUSES,
    ).fetchall()
    return [dict(r) for r in rows]


def get_project(project_id):
    return _row(get_db().execute("SELECT id, name FROM projects WHERE id = ?", (project_id,)).fetchone())


def insert_project(name):
    db = get_db()
    cur = db.execute("INSERT INTO projects (name) VALUES (?)", (name,))
    db.commit()
    return cur.lastrowid


# ------------------------------------------------------------------ people
def list_people():
    rows = get_db().execute("SELECT id, name, email FROM people ORDER BY name COLLATE NOCASE, id").fetchall()
    return [dict(r) for r in rows]


def get_person(person_id):
    return _row(get_db().execute("SELECT id, name, email FROM people WHERE id = ?", (person_id,)).fetchone())


def insert_person(name, email):
    db = get_db()
    try:
        cur = db.execute("INSERT INTO people (name, email) VALUES (?, ?)", (name, email))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return cur.lastrowid


# ----------------------------------------------------------------- members
def list_members(project_id):
    rows = get_db().execute(
        """
        SELECT p.id, p.name, p.email
          FROM project_members pm
          JOIN people p ON p.id = pm.person_id
         WHERE pm.project_id = ?
         ORDER BY p.name COLLATE NOCASE, p.id
        """,
        (project_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def is_member(project_id, person_id):
    row = get_db().execute(
        "SELECT 1 FROM project_members WHERE project_id = ? AND person_id = ?",
        (project_id, person_id),
    ).fetchone()
    return row is not None


def insert_member(project_id, person_id):
    """Mükerrer üyelikte sqlite3.IntegrityError fırlatır (UNIQUE(project_id, person_id))."""
    db = get_db()
    try:
        cur = db.execute(
            "INSERT INTO project_members (project_id, person_id) VALUES (?, ?)",
            (project_id, person_id),
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return cur.lastrowid


# ------------------------------------------------------------------- tasks
_TASK_SELECT = """
    SELECT t.id, t.project_id, t.title, t.priority, t.status, t.effort_points,
           t.assigned_person_id, p.name AS assigned_person_name
      FROM tasks t
      LEFT JOIN people p ON p.id = t.assigned_person_id
"""


def list_tasks(project_id):
    rows = get_db().execute(_TASK_SELECT + " WHERE t.project_id = ? ORDER BY t.id", (project_id,)).fetchall()
    return [dict(r) for r in rows]


def get_task(task_id):
    return _row(get_db().execute(_TASK_SELECT + " WHERE t.id = ?", (task_id,)).fetchone())


def insert_task(project_id, title, priority, effort_points, assigned_person_id):
    db = get_db()
    try:
        cur = db.execute(
            """
            INSERT INTO tasks (project_id, title, priority, status, effort_points, assigned_person_id)
            VALUES (?, ?, ?, 'Yapılacak', ?, ?)
            """,
            (project_id, title, priority, effort_points, assigned_person_id),
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return cur.lastrowid


def update_task_status(task_id, status):
    db = get_db()
    db.execute("UPDATE tasks SET status = ? WHERE id = ?", (status, task_id))
    db.commit()


def update_task_assignee(task_id, person_id):
    db = get_db()
    db.execute("UPDATE tasks SET assigned_person_id = ? WHERE id = ?", (person_id, task_id))
    db.commit()


# ---------------------------------------------------------------- workload
def member_open_workloads(project_id):
    """Her proje üyesinin, bu projedeki tamamlanmamış görev puanları toplamı."""
    rows = get_db().execute(
        """
        SELECT p.id AS person_id, p.name,
               COALESCE(SUM(CASE WHEN t.status IN (?, ?) THEN t.effort_points END), 0) AS open_points,
               COUNT(CASE WHEN t.status IN (?, ?) THEN 1 END)                           AS open_task_count
          FROM project_members pm
          JOIN people p      ON p.id = pm.person_id
          LEFT JOIN tasks t  ON t.assigned_person_id = p.id AND t.project_id = pm.project_id
         WHERE pm.project_id = ?
         GROUP BY p.id, p.name
         ORDER BY open_points DESC, p.name COLLATE NOCASE
        """,
        (*OPEN_STATUSES, *OPEN_STATUSES, project_id),
    ).fetchall()
    return [dict(r) for r in rows]


def unassigned_open_workload(project_id):
    row = get_db().execute(
        """
        SELECT COALESCE(SUM(effort_points), 0) AS open_points, COUNT(*) AS open_task_count
          FROM tasks
         WHERE project_id = ? AND assigned_person_id IS NULL AND status IN (?, ?)
        """,
        (project_id, *OPEN_STATUSES),
    ).fetchone()
    return dict(row)
