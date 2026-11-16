"""Veri erişimi katmanı: SQL sorguları (SELECT, INSERT, UPDATE, DELETE).

Bu modül iş kuralı içermez; yalnızca ham verileri okur/yazar.
Birden fazla ifade içeren yazma işlemleri `with db:` ile tek bir transaction'da çalışır.
"""

from .database import get_db

OPEN_STATUSES = ("Yapılacak", "Devam Ediyor")
DONE = "Tamamlandı"


def _rows(cursor):
    return [dict(r) for r in cursor.fetchall()]


def _one(cursor):
    row = cursor.fetchone()
    return dict(row) if row is not None else None


# ---------------------------------------------------------------- projects
def list_projects():
    return _rows(get_db().execute(
        """
        SELECT p.id, p.name,
               (SELECT COUNT(*) FROM project_members pm WHERE pm.project_id = p.id)          AS member_count,
               (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id)                      AS task_count,
               (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id AND t.status IN (?, ?)) AS open_task_count
          FROM projects p
         ORDER BY p.id
        """,
        OPEN_STATUSES,
    ))


def get_project(project_id):
    return _one(get_db().execute("SELECT id, name FROM projects WHERE id = ?", (project_id,)))


def insert_project(name):
    db = get_db()
    with db:
        return db.execute("INSERT INTO projects (name) VALUES (?)", (name,)).lastrowid


def update_project(project_id, name):
    db = get_db()
    with db:
        db.execute("UPDATE projects SET name = ? WHERE id = ?", (name, project_id))


def delete_project(project_id):
    """Projeyi; görevleri, görev bildirim kayıtları ve üyelikleriyle birlikte siler."""
    db = get_db()
    with db:
        db.execute(
            "DELETE FROM task_notifications WHERE task_id IN (SELECT id FROM tasks WHERE project_id = ?)",
            (project_id,),
        )
        tasks = db.execute("DELETE FROM tasks WHERE project_id = ?", (project_id,)).rowcount
        members = db.execute("DELETE FROM project_members WHERE project_id = ?", (project_id,)).rowcount
        db.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    return {"deleted_tasks": tasks, "deleted_members": members}


def count_rows(table):
    assert table in {"projects", "people", "tasks"}
    return get_db().execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


# ------------------------------------------------------------------ people
def list_people():
    return _rows(get_db().execute(
        """
        SELECT p.id, p.name, p.email, p.phone,
               (SELECT COUNT(*) FROM project_members pm WHERE pm.person_id = p.id)                     AS project_count,
               (SELECT COUNT(*) FROM tasks t WHERE t.assigned_person_id = p.id AND t.status IN (?, ?)) AS open_task_count
          FROM people p
         ORDER BY p.name COLLATE NOCASE, p.id
        """,
        OPEN_STATUSES,
    ))


def get_person(person_id):
    return _one(get_db().execute("SELECT id, name, email, phone FROM people WHERE id = ?", (person_id,)))


def find_person_by_email(email):
    """Birebir (büyük/küçük harfe duyarlı) e-posta eşleşmesi."""
    return _one(get_db().execute("SELECT id, name, email, phone FROM people WHERE email = ?", (email,)))


def insert_person(name, email, phone=None):
    db = get_db()
    with db:
        return db.execute(
            "INSERT INTO people (name, email, phone) VALUES (?, ?, ?)", (name, email, phone)
        ).lastrowid


def update_person(person_id, name, email, phone):
    db = get_db()
    with db:
        db.execute(
            "UPDATE people SET name = ?, email = ?, phone = ? WHERE id = ?", (name, email, phone, person_id)
        )


def delete_person(person_id):
    """Kişiyi siler: görevleri atanmamış olur, proje üyelikleri kaldırılır."""
    db = get_db()
    with db:
        unassigned = db.execute(
            "UPDATE tasks SET assigned_person_id = NULL WHERE assigned_person_id = ?", (person_id,)
        ).rowcount
        memberships = db.execute("DELETE FROM project_members WHERE person_id = ?", (person_id,)).rowcount
        db.execute("DELETE FROM people WHERE id = ?", (person_id,))
    return {"unassigned_tasks": unassigned, "removed_memberships": memberships}


# ----------------------------------------------------------------- members
def list_members(project_id):
    return _rows(get_db().execute(
        """
        SELECT p.id, p.name, p.email, p.phone
          FROM project_members pm
          JOIN people p ON p.id = pm.person_id
         WHERE pm.project_id = ?
         ORDER BY p.name COLLATE NOCASE, p.id
        """,
        (project_id,),
    ))


def is_member(project_id, person_id):
    row = get_db().execute(
        "SELECT 1 FROM project_members WHERE project_id = ? AND person_id = ?", (project_id, person_id)
    ).fetchone()
    return row is not None


def insert_member(project_id, person_id):
    """Mükerrer üyelikte sqlite3.IntegrityError fırlatır (UNIQUE(project_id, person_id))."""
    db = get_db()
    with db:
        return db.execute(
            "INSERT INTO project_members (project_id, person_id) VALUES (?, ?)", (project_id, person_id)
        ).lastrowid


def remove_member(project_id, person_id):
    """Üyeliği kaldırır; kişinin bu projedeki görevleri atanmamış olur."""
    db = get_db()
    with db:
        unassigned = db.execute(
            "UPDATE tasks SET assigned_person_id = NULL WHERE project_id = ? AND assigned_person_id = ?",
            (project_id, person_id),
        ).rowcount
        db.execute("DELETE FROM project_members WHERE project_id = ? AND person_id = ?", (project_id, person_id))
    return unassigned


def member_stats(project_id, today):
    """Her proje üyesinin bu projedeki görev istatistikleri (tek sorgu)."""
    return _rows(get_db().execute(
        """
        SELECT p.id, p.name, p.email, p.phone,
               COUNT(t.id)                                                         AS total_tasks,
               COALESCE(SUM(t.effort_points), 0)                                   AS total_points,
               COALESCE(SUM(CASE WHEN t.status = ? THEN t.effort_points END), 0)   AS earned_points,
               COUNT(CASE WHEN t.status = ? THEN 1 END)                            AS done_count,
               COUNT(CASE WHEN t.status = 'Devam Ediyor' THEN 1 END)               AS in_progress_count,
               COUNT(CASE WHEN t.status = 'Yapılacak' THEN 1 END)                  AS todo_count,
               COUNT(CASE WHEN t.status <> ? AND t.due_date < ? THEN 1 END)        AS overdue_count,
               COALESCE(SUM(CASE WHEN t.status <> ? THEN t.effort_points END), 0)  AS open_points,
               COUNT(CASE WHEN t.status <> ? THEN 1 END)                           AS open_task_count
          FROM project_members pm
          JOIN people p     ON p.id = pm.person_id
          LEFT JOIN tasks t ON t.assigned_person_id = p.id AND t.project_id = pm.project_id
         WHERE pm.project_id = ?
         GROUP BY p.id, p.name, p.email, p.phone
         ORDER BY p.name COLLATE NOCASE, p.id
        """,
        (DONE, DONE, DONE, today, DONE, DONE, project_id),
    ))


# ------------------------------------------------------------------- tasks
_TASK_SELECT = """
    SELECT t.id, t.project_id, t.title, t.description, t.note, t.priority, t.status,
           t.effort_points, t.tag, t.due_date, t.assigned_person_id,
           p.name AS assigned_person_name
      FROM tasks t
      LEFT JOIN people p ON p.id = t.assigned_person_id
"""

TASK_EDITABLE_COLUMNS = (
    "title", "description", "note", "priority", "effort_points", "tag", "due_date", "assigned_person_id",
)


def list_tasks(project_id):
    return _rows(get_db().execute(_TASK_SELECT + " WHERE t.project_id = ? ORDER BY t.id", (project_id,)))


def get_task(task_id):
    return _one(get_db().execute(_TASK_SELECT + " WHERE t.id = ?", (task_id,)))


def insert_task(project_id, title, priority, effort_points, assigned_person_id,
                *, description="", note="", tag="FEATURE", due_date=None, status="Yapılacak"):
    db = get_db()
    with db:
        return db.execute(
            """
            INSERT INTO tasks (project_id, title, description, note, priority, status,
                               effort_points, tag, due_date, assigned_person_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (project_id, title, description, note, priority, status,
             effort_points, tag, due_date, assigned_person_id),
        ).lastrowid


def update_task(task_id, fields):
    columns = [c for c in TASK_EDITABLE_COLUMNS if c in fields]
    if not columns:
        return
    assignments = ", ".join(f"{c} = ?" for c in columns)
    db = get_db()
    with db:
        db.execute(f"UPDATE tasks SET {assignments} WHERE id = ?", (*[fields[c] for c in columns], task_id))


def update_task_status(task_id, status):
    db = get_db()
    with db:
        db.execute("UPDATE tasks SET status = ? WHERE id = ?", (status, task_id))


def update_task_assignee(task_id, person_id):
    db = get_db()
    with db:
        db.execute("UPDATE tasks SET assigned_person_id = ? WHERE id = ?", (person_id, task_id))


def delete_task(task_id):
    db = get_db()
    with db:
        db.execute("DELETE FROM task_notifications WHERE task_id = ?", (task_id,))
        db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))


def project_stats(project_id, today):
    return _one(get_db().execute(
        """
        SELECT COUNT(*)                                                                   AS total_count,
               COUNT(CASE WHEN status <> :done THEN 1 END)                                AS open_count,
               COUNT(CASE WHEN status = 'Yapılacak' THEN 1 END)                           AS todo_count,
               COUNT(CASE WHEN status = 'Devam Ediyor' THEN 1 END)                        AS in_progress_count,
               COUNT(CASE WHEN status = :done THEN 1 END)                                 AS done_count,
               COUNT(CASE WHEN status <> :done AND assigned_person_id IS NULL THEN 1 END) AS unassigned_open_count,
               COALESCE(SUM(CASE WHEN status <> :done AND assigned_person_id IS NULL
                                 THEN effort_points END), 0)                              AS unassigned_open_points,
               COALESCE(SUM(CASE WHEN status <> :done THEN effort_points END), 0)         AS open_points,
               COUNT(CASE WHEN status <> :done AND due_date < :today THEN 1 END)          AS overdue_count
          FROM tasks
         WHERE project_id = :project_id
        """,
        {"done": DONE, "today": today, "project_id": project_id},
    ))


# ----------------------------------------------------------- notifications
def due_reminder_candidates(due_date):
    """Teslim tarihi verilen gün olan, atanmış ve tamamlanmamış görevler."""
    return _rows(get_db().execute(
        """
        SELECT t.id, t.title, t.description, t.note, t.due_date, t.effort_points, t.priority, t.tag, t.status,
               pr.name AS project_name, pe.name AS person_name, pe.email
          FROM tasks t
          JOIN projects pr ON pr.id = t.project_id
          JOIN people   pe ON pe.id = t.assigned_person_id
         WHERE t.status <> ? AND t.due_date = ?
         ORDER BY t.id
        """,
        (DONE, due_date),
    ))


def claim_notification(task_id, kind, due_date, email, max_attempts, stale_minutes=30):
    """Gönderim hakkını atomik olarak alır; alınamazsa None döner.

    * Hiç kayıt yoksa 'pending' kayıt eklenir.
    * Daha önce 'failed' olmuş ve deneme hakkı kalmışsa tekrar 'pending' yapılır.
    * Uzun süre 'pending' kalmış (yarıda kesilmiş) kayıt yeniden denenebilir.
    * 'sent' kayıt asla tekrar alınmaz -> aynı hatırlatma iki kez gönderilmez.
    """
    db = get_db()
    with db:
        cur = db.execute(
            """
            INSERT OR IGNORE INTO task_notifications (task_id, kind, due_date, recipient_email, status, attempts)
            VALUES (?, ?, ?, ?, 'pending', 1)
            """,
            (task_id, kind, due_date, email),
        )
        if cur.rowcount == 1:
            return cur.lastrowid
        cur = db.execute(
            """
            UPDATE task_notifications
               SET status = 'pending', attempts = attempts + 1, recipient_email = ?, updated_at = datetime('now')
             WHERE task_id = ? AND kind = ? AND due_date = ? AND attempts < ?
               AND (status = 'failed'
                    OR (status = 'pending' AND updated_at < datetime('now', ?)))
            """,
            (email, task_id, kind, due_date, max_attempts, f"-{int(stale_minutes)} minutes"),
        )
        if cur.rowcount != 1:
            return None
        row = db.execute(
            "SELECT id FROM task_notifications WHERE task_id = ? AND kind = ? AND due_date = ?",
            (task_id, kind, due_date),
        ).fetchone()
        return row["id"]


def mark_notification(notification_id, status, error=None):
    db = get_db()
    with db:
        db.execute(
            """
            UPDATE task_notifications
               SET status = ?, last_error = ?, updated_at = datetime('now'),
                   sent_at = CASE WHEN ? = 'sent' THEN datetime('now') ELSE sent_at END
             WHERE id = ?
            """,
            (status, error, status, notification_id),
        )


def list_notifications(limit=100):
    return _rows(get_db().execute(
        """
        SELECT n.id, n.task_id, n.kind, n.due_date, n.recipient_email, n.status, n.attempts,
               n.last_error, n.created_at, n.updated_at, n.sent_at,
               t.title AS task_title, pr.name AS project_name
          FROM task_notifications n
          LEFT JOIN tasks t     ON t.id = n.task_id
          LEFT JOIN projects pr ON pr.id = t.project_id
         ORDER BY n.updated_at DESC, n.id DESC
         LIMIT ?
        """,
        (limit,),
    ))


# -------------------------------------------------------------------- meta
def get_meta(key):
    row = get_db().execute("SELECT value FROM app_meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def set_meta(key, value):
    db = get_db()
    with db:
        db.execute(
            "INSERT INTO app_meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
