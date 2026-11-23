"""Veri erişimi katmanı: SQL sorguları (SELECT, INSERT, UPDATE, DELETE).

Bu modül iş kuralı ve yetki kontrolü içermez; yalnızca ham verileri okur/yazar.
Birden fazla ifade içeren yazma işlemleri `with db:` ile tek bir transaction'da çalışır.

Projeler ve kişiler kalıcı olarak SİLİNMEZ: is_active = 0 ile pasife alınır (veritabanı tetikleyicisi
de DELETE'i engeller). Pasif kişiler listelerde, üyeliklerde ve seçim kutularında görünmez; pasif
projeler arayüzde gizlenir. Kişi listeleri Türkçe alfabe sırasıyla (COLLATE TR) döner.
"""

from .database import create_project_defaults, get_db, merge_person

OPEN_STATUSES = ("Yapılacak", "Devam Ediyor")
DONE = "Tamamlandı"
LEAD = "Yürütücü"
MEMBER = "Üye"
STATUSES = ("Yapılacak", "Devam Ediyor", "Tamamlandı")


def _rows(cursor):
    return [dict(r) for r in cursor.fetchall()]


def _one(cursor):
    row = cursor.fetchone()
    return dict(row) if row is not None else None


def _marks(values):
    return ",".join("?" * len(values))


# ---------------------------------------------------------------- projects
_PROJECT_COLUMNS = """
    p.id, p.name, p.project_type, p.description, p.leader_id, p.is_active, p.archived_at,
    ld.name AS leader_name, ld.avatar_version AS leader_avatar_version
"""


def list_projects_for_user(person_id, *, active=True):
    """Kişinin üyesi olduğu projeler; kart istatistikleri, yürütücüler ve tamamlanma yüzdesiyle.

    Sıralama: tamamlanma yüzdesi yüksekten düşüğe, eşitlikte ada göre (A–Z).
    """
    projects = _rows(get_db().execute(
        f"""
        SELECT {_PROJECT_COLUMNS}, me.role AS my_role,
               (SELECT COUNT(*) FROM project_members pm JOIN people x ON x.id = pm.person_id
                 WHERE pm.project_id = p.id AND x.is_active = 1)                                            AS member_count,
               (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id)                                     AS task_count,
               (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id AND t.status IN (?, ?))              AS open_task_count,
               (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id AND t.status = 'Yapılacak')         AS todo_count,
               (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id AND t.status = 'Devam Ediyor')      AS in_progress_count,
               (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id AND t.status = ?)                    AS done_count,
               (SELECT COALESCE(SUM(t.effort_points), 0) FROM tasks t
                 WHERE t.project_id = p.id AND t.status IN (?, ?))                                          AS open_points
          FROM projects p
          JOIN project_members me ON me.project_id = p.id AND me.person_id = ?
          LEFT JOIN people ld ON ld.id = p.leader_id
         WHERE p.is_active = ?
        """,
        (*OPEN_STATUSES, DONE, *OPEN_STATUSES, person_id, 1 if active else 0),
    ))
    leads = project_leads([p["id"] for p in projects])
    for p in projects:
        p["leads"] = leads.get(p["id"], [])
        p["completion"] = round(100 * p["done_count"] / p["task_count"]) if p["task_count"] else 0
    from .database import tr_sort_key
    projects.sort(key=lambda p: (-p["completion"], tr_sort_key(p["name"]), p["id"]))
    return projects


def project_leads(project_ids):
    if not project_ids:
        return {}
    rows = get_db().execute(
        f"""
        SELECT pm.project_id, pe.id, pe.name, pe.avatar_version
          FROM project_members pm JOIN people pe ON pe.id = pm.person_id
         WHERE pm.role = ? AND pe.is_active = 1 AND pm.project_id IN ({_marks(project_ids)})
         ORDER BY pe.name COLLATE TR
        """,
        (LEAD, *project_ids),
    ).fetchall()
    result = {}
    for r in rows:
        result.setdefault(r["project_id"], []).append({"id": r["id"], "name": r["name"], "avatar_version": r["avatar_version"]})
    return result


def get_project(project_id):
    return _one(get_db().execute(
        f"SELECT {_PROJECT_COLUMNS} FROM projects p LEFT JOIN people ld ON ld.id = p.leader_id WHERE p.id = ?",
        (project_id,),
    ))


def insert_project(name, creator_id=None, *, project_type="Yazılım", description="", leader_id=None, member_ids=()):
    """Projeyi, varsayılan pano sütunlarını ve proje sohbet grubunu tek transaction'da oluşturur.

    Oluşturan kişi ve Proje Lideri 'Yürütücü', diğer seçilen kişiler 'Üye' olarak eklenir.
    """
    db = get_db()
    leader_id = leader_id or creator_id
    with db:
        project_id = db.execute(
            "INSERT INTO projects (name, project_type, description, leader_id) VALUES (?, ?, ?, ?)",
            (name, project_type, description, leader_id),
        ).lastrowid
        roles = {}
        if creator_id is not None:
            roles[creator_id] = LEAD
        if leader_id is not None:
            roles[leader_id] = LEAD
        for pid in member_ids:
            roles.setdefault(pid, MEMBER)
        for pid, role in roles.items():
            db.execute("INSERT INTO project_members (project_id, person_id, role) VALUES (?, ?, ?)", (project_id, pid, role))
        create_project_defaults(db, project_id)
    return project_id


def update_project(project_id, name, *, project_type=None, description=None, leader_id=None):
    """Proje bilgilerini günceller. Yeni lider üye değilse Yürütücü olarak eklenir, Üye ise terfi eder."""
    db = get_db()
    with db:
        db.execute(
            "UPDATE projects SET name = ?, project_type = COALESCE(?, project_type), "
            "description = COALESCE(?, description) WHERE id = ?",
            (name, project_type, description, project_id),
        )
        if leader_id is not None:
            db.execute("UPDATE projects SET leader_id = ? WHERE id = ?", (leader_id, project_id))
            db.execute(
                "INSERT INTO project_members (project_id, person_id, role) VALUES (?, ?, ?) "
                "ON CONFLICT(project_id, person_id) DO UPDATE SET role = excluded.role",
                (project_id, leader_id, LEAD),
            )


def set_project_active(project_id, active):
    db = get_db()
    with db:
        db.execute(
            "UPDATE projects SET is_active = ?, archived_at = CASE WHEN ? = 1 THEN NULL ELSE datetime('now') END WHERE id = ?",
            (1 if active else 0, 1 if active else 0, project_id),
        )


def count_rows(table):
    assert table in {"projects", "people", "tasks"}
    return get_db().execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


# ------------------------------------------------------------------ people
_PERSON_COLUMNS = ("id, name, email, phone, role, avatar_version, is_active, deactivated_at, language, theme, "
                   "(password_hash IS NOT NULL) AS has_account")


def list_people(include_inactive=False):
    """Kişiler (A–Z) ve özet istatistikleri: proje sayısı, açık görev sayısı, toplam puan.

    Birleştirilmiş (mükerrer) kayıtlar hiçbir zaman listelenmez.
    """
    return _rows(get_db().execute(
        f"""
        SELECT {_PERSON_COLUMNS},
               (SELECT COUNT(*) FROM project_members pm JOIN projects pr ON pr.id = pm.project_id
                 WHERE pm.person_id = people.id AND pr.is_active = 1)                                       AS project_count,
               (SELECT COUNT(*) FROM tasks t WHERE t.assigned_person_id = people.id AND t.status IN (?, ?)) AS open_task_count,
               (SELECT COALESCE(SUM(t.effort_points), 0) FROM tasks t WHERE t.assigned_person_id = people.id) AS total_points,
               (SELECT COALESCE(SUM(t.effort_points), 0) FROM tasks t
                 WHERE t.assigned_person_id = people.id AND t.status = ?)                                   AS done_points
          FROM people
         WHERE merged_into_id IS NULL AND (is_active = 1 OR ?)
         ORDER BY name COLLATE TR, id
        """,
        (*OPEN_STATUSES, DONE, 1 if include_inactive else 0),
    ))


def get_person(person_id):
    return _one(get_db().execute(f"SELECT {_PERSON_COLUMNS} FROM people WHERE id = ?", (person_id,)))


def get_credentials_by_email(email):
    """Giriş için: birebir (büyük/küçük harfe duyarlı) e-posta eşleşmesi."""
    return _one(get_db().execute(
        "SELECT id, password_hash, session_version, is_active FROM people WHERE email = ?", (email,)
    ))


def get_auth_state(person_id):
    return _one(get_db().execute(
        "SELECT id, password_hash, session_version, is_active FROM people WHERE id = ?", (person_id,)
    ))


def count_admins():
    return get_db().execute(
        "SELECT COUNT(*) FROM people WHERE role = 'admin' AND password_hash IS NOT NULL AND is_active = 1"
    ).fetchone()[0]


def insert_person(name, email, phone=None, *, password_hash=None, role="member"):
    db = get_db()
    with db:
        return db.execute(
            "INSERT INTO people (name, email, phone, password_hash, role) VALUES (?, ?, ?, ?, ?)",
            (name, email, phone, password_hash, role),
        ).lastrowid


def update_person(person_id, name, email, phone, *, role=None):
    db = get_db()
    with db:
        if role is None:
            db.execute("UPDATE people SET name = ?, email = ?, phone = ? WHERE id = ?", (name, email, phone, person_id))
        else:
            db.execute(
                "UPDATE people SET name = ?, email = ?, phone = ?, role = ? WHERE id = ?",
                (name, email, phone, role, person_id),
            )


def set_password(person_id, password_hash):
    """Şifreyi değiştirir ve oturum sürümünü artırır (diğer oturumlar geçersiz olur)."""
    db = get_db()
    with db:
        db.execute(
            "UPDATE people SET password_hash = ?, session_version = session_version + 1 WHERE id = ?",
            (password_hash, person_id),
        )
    return get_auth_state(person_id)["session_version"]


def set_avatar_version(person_id, version):
    db = get_db()
    with db:
        db.execute("UPDATE people SET avatar_version = ? WHERE id = ?", (version, person_id))


def set_preferences(person_id, language, theme):
    db = get_db()
    with db:
        db.execute("UPDATE people SET language = ?, theme = ? WHERE id = ?", (language, theme, person_id))


def deactivate_person(person_id):
    """Pasif silme: kayıt korunur, kişi giriş yapamaz ve listelerde görünmez; açık oturumları kapanır.

    Lideri olduğu projelerin liderliği, projedeki başka bir aktif Yürütücüye devredilir (yoksa boş kalır).
    """
    db = get_db()
    with db:
        db.execute(
            "UPDATE people SET is_active = 0, deactivated_at = datetime('now'), session_version = session_version + 1 "
            "WHERE id = ?",
            (person_id,),
        )
        db.execute(
            """
            UPDATE projects SET leader_id = (
                SELECT pm.person_id FROM project_members pm JOIN people x ON x.id = pm.person_id
                 WHERE pm.project_id = projects.id AND pm.role = ? AND x.is_active = 1
                 ORDER BY pm.id LIMIT 1)
             WHERE leader_id = ?
            """,
            (LEAD, person_id),
        )


def activate_person(person_id):
    db = get_db()
    with db:
        db.execute("UPDATE people SET is_active = 1, deactivated_at = NULL WHERE id = ? AND merged_into_id IS NULL",
                   (person_id,))


def merge_people(duplicate_id, target_id):
    db = get_db()
    with db:
        merge_person(db, duplicate_id, target_id)


# ----------------------------------------------------------------- members
def member_role(project_id, person_id):
    row = get_db().execute(
        "SELECT pm.role FROM project_members pm JOIN people p ON p.id = pm.person_id "
        "WHERE pm.project_id = ? AND pm.person_id = ? AND p.is_active = 1",
        (project_id, person_id),
    ).fetchone()
    return row["role"] if row else None


def is_member(project_id, person_id):
    return member_role(project_id, person_id) is not None


def count_leads(project_id):
    return get_db().execute(
        "SELECT COUNT(*) FROM project_members pm JOIN people p ON p.id = pm.person_id "
        "WHERE pm.project_id = ? AND pm.role = ? AND p.is_active = 1",
        (project_id, LEAD),
    ).fetchone()[0]


def list_members(project_id):
    return _rows(get_db().execute(
        """
        SELECT p.id, p.name, p.email, p.phone, p.avatar_version, pm.role AS project_role
          FROM project_members pm
          JOIN people p ON p.id = pm.person_id
         WHERE pm.project_id = ? AND p.is_active = 1
         ORDER BY p.name COLLATE TR, p.id
        """,
        (project_id,),
    ))


def insert_member(project_id, person_id, role=MEMBER):
    """Mükerrer üyelikte sqlite3.IntegrityError fırlatır (UNIQUE(project_id, person_id))."""
    db = get_db()
    with db:
        return db.execute(
            "INSERT INTO project_members (project_id, person_id, role) VALUES (?, ?, ?)",
            (project_id, person_id, role),
        ).lastrowid


def set_member_role(project_id, person_id, role):
    """Rolü günceller; Yürütücülükten çıkan kişi bu projedeki görevlerin yürütücüsü olmaktan da çıkar."""
    db = get_db()
    with db:
        db.execute(
            "UPDATE project_members SET role = ? WHERE project_id = ? AND person_id = ?",
            (role, project_id, person_id),
        )
        cleared = 0
        if role != LEAD:
            cleared = db.execute(
                "UPDATE tasks SET lead_person_id = NULL WHERE project_id = ? AND lead_person_id = ?",
                (project_id, person_id),
            ).rowcount
    return cleared


def remove_member(project_id, person_id):
    """Üyeliği kaldırır; kişinin bu projedeki atamaları ve yürütücülükleri boşaltılır."""
    db = get_db()
    with db:
        unassigned = db.execute(
            "UPDATE tasks SET assigned_person_id = NULL WHERE project_id = ? AND assigned_person_id = ?",
            (project_id, person_id),
        ).rowcount
        db.execute(
            "UPDATE tasks SET lead_person_id = NULL WHERE project_id = ? AND lead_person_id = ?",
            (project_id, person_id),
        )
        db.execute("DELETE FROM project_members WHERE project_id = ? AND person_id = ?", (project_id, person_id))
    return unassigned


def member_stats(project_id, today):
    """Her aktif proje üyesinin bu projedeki görev istatistikleri (tek sorgu, A–Z)."""
    return _rows(get_db().execute(
        """
        SELECT p.id, p.name, p.email, p.phone, p.avatar_version, pm.role AS project_role,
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
         WHERE pm.project_id = ? AND p.is_active = 1
         GROUP BY p.id, p.name, p.email, p.phone, p.avatar_version, pm.role
         ORDER BY p.name COLLATE TR, p.id
        """,
        (DONE, DONE, DONE, today, DONE, DONE, project_id),
    ))


# ----------------------------------------------------------- board columns
_STATUS_RANK = "CASE c.status WHEN 'Yapılacak' THEN 0 WHEN 'Devam Ediyor' THEN 1 ELSE 2 END"


def list_columns(project_id, person_id=None):
    """Sütunlar: temel durum sırasına göre; aynı durumda önce varsayılan sütun, sonra eklenme sırası."""
    return _rows(get_db().execute(
        f"""
        SELECT c.id, c.project_id, c.name, c.status, c.color, c.is_default,
               COALESCE(cp.collapsed, 0) AS collapsed
          FROM project_columns c
          LEFT JOIN column_prefs cp ON cp.column_id = c.id AND cp.person_id = ?
         WHERE c.project_id = ?
         ORDER BY {_STATUS_RANK}, c.is_default DESC, c.id
        """,
        (person_id, project_id),
    ))


def get_column(column_id):
    return _one(get_db().execute(
        "SELECT id, project_id, name, status, color, is_default FROM project_columns WHERE id = ?", (column_id,)
    ))


def first_column(project_id):
    cols = list_columns(project_id)
    return cols[0] if cols else None


def count_columns(project_id):
    return get_db().execute("SELECT COUNT(*) FROM project_columns WHERE project_id = ?", (project_id,)).fetchone()[0]


def default_column_id(project_id, status):
    row = get_db().execute(
        "SELECT id FROM project_columns WHERE project_id = ? AND status = ? AND is_default = 1", (project_id, status)
    ).fetchone()
    return row["id"] if row else None


def insert_column(project_id, name, status, color):
    db = get_db()
    with db:
        return db.execute(
            "INSERT INTO project_columns (project_id, name, status, color) VALUES (?, ?, ?, ?)",
            (project_id, name, status, color),
        ).lastrowid


def update_column(column_id, name, color):
    db = get_db()
    with db:
        db.execute("UPDATE project_columns SET name = ?, color = ? WHERE id = ?", (name, color, column_id))


def delete_column(column, target):
    """Sütunu siler; içindeki görevler hedef sütuna taşınır ve hedefin durumunu alır.

    Silinen sütun bir durumun varsayılan sütunuysa, aynı durumdaki en eski sütun varsayılan olur.
    """
    db = get_db()
    with db:
        moved = db.execute(
            "UPDATE tasks SET column_id = ?, status = ?, "
            "completed_at = CASE WHEN ? = 'Tamamlandı' THEN COALESCE(completed_at, datetime('now')) END "
            "WHERE column_id = ?",
            (target["id"], target["status"], target["status"], column["id"]),
        ).rowcount
        db.execute("DELETE FROM column_prefs WHERE column_id = ?", (column["id"],))
        db.execute("DELETE FROM project_columns WHERE id = ?", (column["id"],))
        if column["is_default"]:
            db.execute(
                "UPDATE project_columns SET is_default = 1 WHERE id = (SELECT id FROM project_columns "
                "WHERE project_id = ? AND status = ? ORDER BY id LIMIT 1)",
                (column["project_id"], column["status"]),
            )
    return moved


def set_column_pref(person_id, column_id, collapsed):
    db = get_db()
    with db:
        db.execute(
            "INSERT INTO column_prefs (person_id, column_id, collapsed) VALUES (?, ?, ?) "
            "ON CONFLICT(person_id, column_id) DO UPDATE SET collapsed = excluded.collapsed",
            (person_id, column_id, 1 if collapsed else 0),
        )


# ------------------------------------------------------------------- tasks
_TASK_SELECT = """
    SELECT t.id, t.task_number, t.project_id, t.title, t.description, t.note, t.priority, t.status,
           t.effort_points, t.tag, t.custom_tag, t.due_date, t.column_id, t.completed_at,
           t.assigned_person_id, a.name AS assigned_person_name, a.avatar_version AS assigned_avatar_version,
           t.lead_person_id, l.name AS lead_person_name, l.avatar_version AS lead_avatar_version,
           (SELECT COUNT(*) FROM subtasks s WHERE s.task_id = t.id)                 AS subtask_total,
           (SELECT COUNT(*) FROM subtasks s WHERE s.task_id = t.id AND s.is_done = 1) AS subtask_done
      FROM tasks t
      LEFT JOIN people a ON a.id = t.assigned_person_id
      LEFT JOIN people l ON l.id = t.lead_person_id
"""

TASK_EDITABLE_COLUMNS = (
    "title", "description", "note", "priority", "effort_points", "tag", "custom_tag", "due_date",
    "assigned_person_id", "lead_person_id",
)


def list_tasks(project_id):
    return _rows(get_db().execute(_TASK_SELECT + " WHERE t.project_id = ? ORDER BY t.task_number", (project_id,)))


def get_task(task_id):
    return _one(get_db().execute(_TASK_SELECT + " WHERE t.id = ?", (task_id,)))


def insert_task(project_id, title, priority, effort_points, assigned_person_id,
                *, description="", note="", tag="FEATURE", due_date=None, status="Yapılacak", lead_person_id=None,
                custom_tag=None):
    """Görevi, projenin sıradaki görev numarasıyla ve durumunun varsayılan sütununda ekler.

    Sayaç artırımı ve ekleme aynı transaction içindedir: UPDATE yazma kilidini aldığı için eşzamanlı
    iki istek aynı numarayı alamaz. Sayaç hiç azalmadığından silinen numaralar tekrar kullanılmaz.
    """
    db = get_db()
    column_id = default_column_id(project_id, status)
    if column_id is None:  # bu durumun sütunu silinmişse panonun ilk sütunu (görev o sütunun durumunu alır)
        first = first_column(project_id)
        if first is not None:
            column_id, status = first["id"], first["status"]
    with db:
        number = db.execute(
            "UPDATE projects SET next_task_number = next_task_number + 1 WHERE id = ? RETURNING next_task_number - 1",
            (project_id,),
        ).fetchone()[0]
        return db.execute(
            """
            INSERT INTO tasks (project_id, task_number, title, description, note, priority, status,
                               effort_points, tag, custom_tag, due_date, assigned_person_id, lead_person_id, column_id,
                               completed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    CASE WHEN ? = 'Tamamlandı' THEN datetime('now') END)
            """,
            (project_id, number, title, description, note, priority, status,
             effort_points, tag, custom_tag, due_date, assigned_person_id, lead_person_id, column_id, status),
        ).lastrowid


def update_task(task_id, fields):
    columns = [c for c in TASK_EDITABLE_COLUMNS if c in fields]
    if not columns:
        return
    assignments = ", ".join(f"{c} = ?" for c in columns)
    db = get_db()
    with db:
        db.execute(f"UPDATE tasks SET {assignments} WHERE id = ?", (*[fields[c] for c in columns], task_id))


def move_task(task_id, status, column_id):
    """Durumu ve sütunu birlikte günceller; Tamamlandı'ya geçişte tamamlanma zamanı yazılır."""
    db = get_db()
    with db:
        db.execute(
            """
            UPDATE tasks
               SET column_id = ?,
                   completed_at = CASE WHEN ? = 'Tamamlandı'
                                       THEN (CASE WHEN status = 'Tamamlandı' THEN completed_at ELSE datetime('now') END)
                                  END,
                   status = ?
             WHERE id = ?
            """,
            (column_id, status, status, task_id),
        )


def update_task_assignee(task_id, person_id):
    db = get_db()
    with db:
        db.execute("UPDATE tasks SET assigned_person_id = ? WHERE id = ?", (person_id, task_id))


def delete_task(task_id):
    db = get_db()
    with db:
        db.execute("DELETE FROM task_notifications WHERE task_id = ?", (task_id,))
        db.execute("DELETE FROM subtasks WHERE task_id = ?", (task_id,))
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
               COALESCE(SUM(CASE WHEN status = 'Devam Ediyor' THEN effort_points END), 0) AS in_progress_points,
               COALESCE(SUM(CASE WHEN status = :done THEN effort_points END), 0)          AS done_points,
               COUNT(CASE WHEN status <> :done AND due_date < :today THEN 1 END)          AS overdue_count
          FROM tasks
         WHERE project_id = :project_id
        """,
        {"done": DONE, "today": today, "project_id": project_id},
    ))


# ---------------------------------------------------------------- subtasks
_SUBTASK_SELECT = """
    SELECT s.id, s.task_id, s.title, s.is_done, s.created_at, s.completed_at, s.effort_points,
           s.assigned_person_id, p.name AS assigned_person_name, p.avatar_version AS assigned_avatar_version
      FROM subtasks s LEFT JOIN people p ON p.id = s.assigned_person_id
"""


def list_subtasks(task_id):
    return _rows(get_db().execute(_SUBTASK_SELECT + " WHERE s.task_id = ? ORDER BY s.id", (task_id,)))


def get_subtask(subtask_id):
    return _one(get_db().execute(_SUBTASK_SELECT + " WHERE s.id = ?", (subtask_id,)))


def insert_subtask(task_id, title, assigned_person_id=None, effort_points=0):
    db = get_db()
    with db:
        return db.execute(
            "INSERT INTO subtasks (task_id, title, assigned_person_id, effort_points) VALUES (?, ?, ?, ?)",
            (task_id, title, assigned_person_id, effort_points),
        ).lastrowid


def update_subtask(subtask_id, title, is_done, assigned_person_id=None, effort_points=0):
    db = get_db()
    with db:
        db.execute(
            "UPDATE subtasks SET title = ?, completed_at = CASE WHEN ? = 1 THEN COALESCE(completed_at, datetime('now')) END, "
            "is_done = ?, assigned_person_id = ?, effort_points = ? WHERE id = ?",
            (title, 1 if is_done else 0, 1 if is_done else 0, assigned_person_id, effort_points, subtask_id),
        )


def delete_subtask(subtask_id):
    db = get_db()
    with db:
        db.execute("DELETE FROM subtasks WHERE id = ?", (subtask_id,))


# ------------------------------------------------------------- performance
def performance(today, project_ids):
    """Kişi başına performans: tamamlanan görev / puan ve gecikme oranı (verilen projelerde).

    Gecikmiş görev: teslim tarihi geçmiş açık görev veya teslim tarihinden sonra tamamlanmış görev.
    gecikme oranı = gecikmiş / teslim tarihi olan görev.
    """
    if not project_ids:
        return []
    marks = _marks(project_ids)
    return _rows(get_db().execute(
        f"""
        SELECT p.id, p.name, p.avatar_version,
               COUNT(t.id)                                                                  AS total_tasks,
               COUNT(CASE WHEN t.status = ? THEN 1 END)                                     AS done_count,
               COUNT(CASE WHEN t.status <> ? THEN 1 END)                                    AS open_count,
               COALESCE(SUM(CASE WHEN t.status = ? THEN t.effort_points END), 0)            AS done_points,
               COALESCE(SUM(t.effort_points), 0)                                            AS total_points,
               COUNT(CASE WHEN t.due_date IS NOT NULL THEN 1 END)                           AS with_due,
               COUNT(CASE WHEN t.due_date IS NOT NULL AND (
                         (t.status <> ? AND t.due_date < ?)
                      OR (t.status = ? AND t.completed_at IS NOT NULL
                          AND date(t.completed_at, 'localtime') > t.due_date)) THEN 1 END)  AS late_count
          FROM people p
          LEFT JOIN tasks t ON t.assigned_person_id = p.id AND t.project_id IN ({marks})
         WHERE p.is_active = 1
           AND p.id IN (SELECT person_id FROM project_members WHERE project_id IN ({marks}))
         GROUP BY p.id, p.name, p.avatar_version
         ORDER BY p.name COLLATE TR, p.id
        """,
        (DONE, DONE, DONE, DONE, today, DONE, *project_ids, *project_ids),
    ))


def active_project_ids(person_id=None):
    """Tüm aktif projeler veya (person_id verilirse) kişinin üyesi olduğu aktif projeler."""
    if person_id is None:
        rows = get_db().execute("SELECT id FROM projects WHERE is_active = 1").fetchall()
    else:
        rows = get_db().execute(
            "SELECT p.id FROM projects p JOIN project_members pm ON pm.project_id = p.id "
            "WHERE p.is_active = 1 AND pm.person_id = ?",
            (person_id,),
        ).fetchall()
    return [r["id"] for r in rows]


# ------------------------------------------------------------------- notes
_NOTE_COLUMNS = "id, owner_id, title, content, color, status, position, note_date, created_at, updated_at"


def list_notes(owner_id):
    return _rows(get_db().execute(
        f"SELECT {_NOTE_COLUMNS} FROM notes WHERE owner_id = ? "
        "ORDER BY CASE status WHEN 'Fikirler' THEN 0 WHEN 'Yapılacaklar' THEN 1 ELSE 2 END, position, id",
        (owner_id,),
    ))


def get_note(note_id):
    return _one(get_db().execute(f"SELECT {_NOTE_COLUMNS} FROM notes WHERE id = ?", (note_id,)))


def insert_note(owner_id, title, content, color, status, note_date=None):
    db = get_db()
    with db:
        position = db.execute(
            "SELECT COALESCE(MAX(position), -1) + 1 FROM notes WHERE owner_id = ? AND status = ?", (owner_id, status)
        ).fetchone()[0]
        return db.execute(
            "INSERT INTO notes (owner_id, title, content, color, status, position, note_date) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (owner_id, title, content, color, status, position, note_date),
        ).lastrowid


def update_note(note_id, title, content, color, note_date=None):
    db = get_db()
    with db:
        db.execute(
            "UPDATE notes SET title = ?, content = ?, color = ?, note_date = ?, updated_at = datetime('now') WHERE id = ?",
            (title, content, color, note_date, note_id),
        )


# -------------------------------------------------------------- note pages
_PAGE_COLUMNS = "id, owner_id, title, content, is_default, created_at, updated_at"


def list_note_pages(owner_id):
    return _rows(get_db().execute(
        "SELECT id, owner_id, title, is_default, created_at, updated_at FROM note_pages "
        "WHERE owner_id = ? AND is_default = 0 ORDER BY id", (owner_id,)))


def get_note_page(page_id):
    return _one(get_db().execute(f"SELECT {_PAGE_COLUMNS} FROM note_pages WHERE id = ?", (page_id,)))


def default_note_page(owner_id):
    db = get_db()
    row = db.execute(f"SELECT {_PAGE_COLUMNS} FROM note_pages WHERE owner_id = ? AND is_default = 1", (owner_id,)).fetchone()
    if row:
        return dict(row)
    with db:
        db.execute("INSERT OR IGNORE INTO note_pages (owner_id, title, is_default) VALUES (?, 'Notlarım', 1)", (owner_id,))
    return default_note_page(owner_id)


def count_note_pages(owner_id):
    return get_db().execute("SELECT COUNT(*) FROM note_pages WHERE owner_id = ?", (owner_id,)).fetchone()[0]


def insert_note_page(owner_id, title, content=""):
    db = get_db()
    with db:
        return db.execute("INSERT INTO note_pages (owner_id, title, content) VALUES (?, ?, ?)",
                          (owner_id, title, content)).lastrowid


def update_note_page(page_id, title, content):
    db = get_db()
    with db:
        db.execute("UPDATE note_pages SET title = ?, content = ?, updated_at = datetime('now') WHERE id = ?",
                   (title, content, page_id))


def delete_note_page(page_id):
    db = get_db()
    with db:
        db.execute("DELETE FROM note_pages WHERE id = ?", (page_id,))


def move_note(note, status, index=None):
    """Notu hedef sütunda verilen sıraya (yoksa sona) taşır; hedef sütunun sıraları yeniden yazılır."""
    db = get_db()
    with db:
        ids = [r["id"] for r in db.execute(
            "SELECT id FROM notes WHERE owner_id = ? AND status = ? AND id <> ? ORDER BY position, id",
            (note["owner_id"], status, note["id"]),
        ).fetchall()]
        index = len(ids) if index is None else max(0, min(int(index), len(ids)))
        ids.insert(index, note["id"])
        db.execute("UPDATE notes SET status = ?, updated_at = datetime('now') WHERE id = ?", (status, note["id"]))
        for position, nid in enumerate(ids):
            db.execute("UPDATE notes SET position = ? WHERE id = ?", (position, nid))


def delete_note(note_id):
    db = get_db()
    with db:
        db.execute("DELETE FROM notes WHERE id = ?", (note_id,))


# ------------------------------------------------------------------ events
_EVENT_SELECT = """
    SELECT e.id, e.title, e.description, e.kind, e.location, e.start_at, e.end_at, e.project_id,
           pr.name AS project_name, e.created_by, c.name AS created_by_name, c.avatar_version AS created_by_avatar_version,
           e.created_at
      FROM events e
      JOIN people c ON c.id = e.created_by
      LEFT JOIN projects pr ON pr.id = e.project_id
"""


def _attach_attendees(events):
    if not events:
        return events
    ids = [e["id"] for e in events]
    rows = get_db().execute(
        f"""
        SELECT ea.event_id, p.id, p.name, p.email, p.avatar_version, ea.response
          FROM event_attendees ea JOIN people p ON p.id = ea.person_id
         WHERE ea.event_id IN ({_marks(ids)})
         ORDER BY p.name COLLATE TR
        """,
        ids,
    ).fetchall()
    by_event = {}
    for r in rows:
        by_event.setdefault(r["event_id"], []).append(
            {"id": r["id"], "name": r["name"], "email": r["email"], "avatar_version": r["avatar_version"], "response": r["response"]})
    for e in events:
        e["attendees"] = by_event.get(e["id"], [])
    return events


def list_events_for_user(person_id, start, end):
    """Kişinin oluşturduğu veya davet edildiği, [start, end) aralığıyla kesişen etkinlikler."""
    return _attach_attendees(_rows(get_db().execute(
        _EVENT_SELECT + """
         WHERE (e.created_by = ? OR EXISTS (SELECT 1 FROM event_attendees a WHERE a.event_id = e.id AND a.person_id = ?))
           AND (e.project_id IS NULL OR pr.is_active = 1)
           AND e.start_at < ? AND e.end_at > ?
         ORDER BY e.start_at, e.id
        """,
        (person_id, person_id, end, start),
    )))


def get_event(event_id):
    events = _attach_attendees(_rows(get_db().execute(_EVENT_SELECT + " WHERE e.id = ?", (event_id,))))
    return events[0] if events else None


def insert_event(fields, attendee_ids):
    db = get_db()
    with db:
        event_id = db.execute(
            "INSERT INTO events (title, description, kind, location, start_at, end_at, project_id, created_by) "
            "VALUES (:title, :description, :kind, :location, :start_at, :end_at, :project_id, :created_by)",
            fields,
        ).lastrowid
        db.executemany("INSERT INTO event_attendees (event_id, person_id) VALUES (?, ?)",
                       [(event_id, pid) for pid in attendee_ids])
    return event_id


def update_event(event_id, fields, attendee_ids):
    """Bilgileri ve davetli listesini günceller; listede kalan davetlilerin yanıtları korunur."""
    db = get_db()
    with db:
        db.execute(
            "UPDATE events SET title = :title, description = :description, kind = :kind, location = :location, "
            "start_at = :start_at, end_at = :end_at, project_id = :project_id WHERE id = :id",
            {**fields, "id": event_id},
        )
        if attendee_ids:
            db.execute(f"DELETE FROM event_attendees WHERE event_id = ? AND person_id NOT IN ({_marks(attendee_ids)})",
                       (event_id, *attendee_ids))
        else:
            db.execute("DELETE FROM event_attendees WHERE event_id = ?", (event_id,))
        db.executemany("INSERT OR IGNORE INTO event_attendees (event_id, person_id) VALUES (?, ?)",
                       [(event_id, pid) for pid in attendee_ids])


def delete_event(event_id):
    db = get_db()
    with db:
        db.execute("DELETE FROM event_attendees WHERE event_id = ?", (event_id,))
        db.execute("DELETE FROM events WHERE id = ?", (event_id,))


def set_event_response(event_id, person_id, response):
    db = get_db()
    with db:
        return db.execute("UPDATE event_attendees SET response = ? WHERE event_id = ? AND person_id = ?",
                          (response, event_id, person_id)).rowcount


# ----------------------------------------------------------- conversations
def get_conversation(conversation_id):
    return _one(get_db().execute(
        "SELECT c.id, c.kind, c.project_id, c.dm_key, pr.name AS project_name, pr.is_active AS project_active "
        "FROM conversations c LEFT JOIN projects pr ON pr.id = c.project_id WHERE c.id = ?",
        (conversation_id,),
    ))


def conversation_participants(conversation_id):
    return [r["person_id"] for r in get_db().execute(
        "SELECT person_id FROM conversation_participants WHERE conversation_id = ?", (conversation_id,)
    ).fetchall()]


def project_conversation_id(project_id):
    row = get_db().execute("SELECT id FROM conversations WHERE project_id = ?", (project_id,)).fetchone()
    return row["id"] if row else None


def get_or_create_dm(a, b):
    key = f"{min(a, b)}:{max(a, b)}"
    db = get_db()
    with db:
        db.execute("INSERT OR IGNORE INTO conversations (kind, dm_key) VALUES ('dm', ?)", (key,))
        cid = db.execute("SELECT id FROM conversations WHERE dm_key = ?", (key,)).fetchone()["id"]
        db.executemany("INSERT OR IGNORE INTO conversation_participants (conversation_id, person_id) VALUES (?, ?)",
                       [(cid, a), (cid, b)])
    return cid


def list_conversations(person_id):
    """Kişinin proje grupları (aktif projeler) ve birebir sohbetleri; son mesaj ve okunmamış sayısıyla."""
    rows = _rows(get_db().execute(
        """
        SELECT c.id, c.kind, c.project_id, pr.name AS project_name,
               o.id AS partner_id, o.name AS partner_name, o.avatar_version AS partner_avatar_version,
               o.is_active AS partner_active,
               (SELECT COUNT(*) FROM project_members pm JOIN people x ON x.id = pm.person_id
                 WHERE pm.project_id = c.project_id AND x.is_active = 1)       AS member_count,
               lm.id AS last_message_id, lm.body AS last_body, lm.created_at AS last_at,
               ls.name AS last_sender_name, lm.sender_id AS last_sender_id,
               (SELECT COUNT(*) FROM messages m
                 WHERE m.conversation_id = c.id AND m.sender_id <> :me
                   AND m.id > COALESCE(r.last_read_message_id, 0))             AS unread
          FROM conversations c
          LEFT JOIN projects pr ON pr.id = c.project_id
          LEFT JOIN conversation_participants other
                 ON other.conversation_id = c.id AND other.person_id <> :me AND c.kind = 'dm'
          LEFT JOIN people o ON o.id = other.person_id
          LEFT JOIN messages lm ON lm.id = (SELECT MAX(id) FROM messages WHERE conversation_id = c.id)
          LEFT JOIN people ls ON ls.id = lm.sender_id
          LEFT JOIN conversation_reads r ON r.conversation_id = c.id AND r.person_id = :me
         WHERE (c.kind = 'project' AND pr.is_active = 1
                AND EXISTS (SELECT 1 FROM project_members pm WHERE pm.project_id = c.project_id AND pm.person_id = :me))
            OR (c.kind = 'dm'
                AND EXISTS (SELECT 1 FROM conversation_participants cp WHERE cp.conversation_id = c.id AND cp.person_id = :me))
        """,
        {"me": person_id},
    ))
    # Son mesajı olan sohbetler en üstte (yeniden eskiye); mesajsızlar ada göre.
    from .database import tr_sort_key
    rows.sort(key=lambda c: (c["last_message_id"] is None, -(c["last_message_id"] or 0),
                             tr_sort_key(c["project_name"] or c["partner_name"] or "")))
    return rows


def list_messages(conversation_id, *, after_id=0, before_id=None, limit=100):
    if before_id:
        rows = _rows(get_db().execute(
            """
            SELECT * FROM (
                SELECT m.id, m.conversation_id, m.sender_id, p.name AS sender_name, p.avatar_version AS sender_avatar_version,
                       m.body, m.created_at
                  FROM messages m JOIN people p ON p.id = m.sender_id
                 WHERE m.conversation_id = ? AND m.id < ? ORDER BY m.id DESC LIMIT ?
            ) ORDER BY id
            """,
            (conversation_id, before_id, limit),
        ))
        return rows
    if after_id:
        return _rows(get_db().execute(
            """
            SELECT m.id, m.conversation_id, m.sender_id, p.name AS sender_name, p.avatar_version AS sender_avatar_version,
                   m.body, m.created_at
              FROM messages m JOIN people p ON p.id = m.sender_id
             WHERE m.conversation_id = ? AND m.id > ? ORDER BY m.id LIMIT ?
            """,
            (conversation_id, after_id, limit),
        ))
    return list_messages(conversation_id, before_id=2 ** 62, limit=limit)


def insert_message(conversation_id, sender_id, body):
    db = get_db()
    with db:
        return db.execute("INSERT INTO messages (conversation_id, sender_id, body) VALUES (?, ?, ?)",
                          (conversation_id, sender_id, body)).lastrowid


def get_message(message_id):
    return _one(get_db().execute(
        "SELECT m.id, m.conversation_id, m.sender_id, p.name AS sender_name, p.avatar_version AS sender_avatar_version, "
        "m.body, m.created_at FROM messages m JOIN people p ON p.id = m.sender_id WHERE m.id = ?",
        (message_id,),
    ))


def mark_read(conversation_id, person_id, message_id):
    db = get_db()
    with db:
        db.execute(
            "INSERT INTO conversation_reads (conversation_id, person_id, last_read_message_id) VALUES (?, ?, ?) "
            "ON CONFLICT(conversation_id, person_id) DO UPDATE SET "
            "last_read_message_id = MAX(last_read_message_id, excluded.last_read_message_id)",
            (conversation_id, person_id, message_id),
        )


# ----------------------------------------------------------- notifications
def due_reminder_candidates(due_date):
    """Teslim tarihi verilen gün olan, atanmış ve tamamlanmamış görevler (aktif proje ve kişiler)."""
    return _rows(get_db().execute(
        """
        SELECT t.id, t.task_number, t.title, t.description, t.note, t.due_date, t.effort_points, t.priority,
               t.tag, t.status, pr.name AS project_name, pe.name AS person_name, pe.email,
               l.name AS lead_person_name
          FROM tasks t
          JOIN projects pr ON pr.id = t.project_id
          JOIN people   pe ON pe.id = t.assigned_person_id
          LEFT JOIN people l ON l.id = t.lead_person_id
         WHERE t.status <> ? AND t.due_date = ? AND pr.is_active = 1 AND pe.is_active = 1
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


def list_notifications_for_user(person_id, limit=100):
    """Yalnızca kişinin üyesi olduğu projelerin görevlerine ait bildirim kayıtları."""
    return _rows(get_db().execute(
        """
        SELECT n.id, n.task_id, t.task_number, n.kind, n.due_date, n.recipient_email, n.status, n.attempts,
               n.last_error, n.created_at, n.updated_at, n.sent_at,
               t.title AS task_title, pr.name AS project_name
          FROM task_notifications n
          JOIN tasks t            ON t.id = n.task_id
          JOIN projects pr        ON pr.id = t.project_id
          JOIN project_members me ON me.project_id = pr.id AND me.person_id = ?
         ORDER BY n.updated_at DESC, n.id DESC
         LIMIT ?
        """,
        (person_id, limit),
    ))


def log_mail(kind, recipient, subject, status, mailer, error=None):
    db = get_db()
    with db:
        db.execute(
            "INSERT INTO mail_log (kind, recipient, subject, status, mailer, error) VALUES (?, ?, ?, ?, ?, ?)",
            (kind, recipient, subject, status, mailer, error),
        )


def list_mail_log(recipient=None, limit=100):
    if recipient is None:
        return _rows(get_db().execute("SELECT * FROM mail_log ORDER BY id DESC LIMIT ?", (limit,)))
    return _rows(get_db().execute("SELECT * FROM mail_log WHERE recipient = ? ORDER BY id DESC LIMIT ?", (recipient, limit)))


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
