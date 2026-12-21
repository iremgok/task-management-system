"""Veri erişimi katmanı: SQLite bağlantı yönetimi, şema kurulumu ve sürüm geçişleri."""

import logging
import sqlite3
from pathlib import Path

import click
from flask import current_app, g

SCHEMA_PATH = Path(__file__).with_name("schema.sql")
SCHEMA_VERSION = 6

logger = logging.getLogger("taskmanager.database")

# Sürüm 1 -> 2:
#  * tasks: description, note, tag, due_date sütunları
#  * people: phone sütunu; e-posta benzersizliği büyük/küçük harfe duyarlı hale gelir
#    (COLLATE NOCASE kaldırılır; SQLite'ta bu yalnızca tablo yeniden kurularak yapılabilir)
#  * task_notifications ve app_meta tabloları (schema.sql ile oluşturulur)
_MIGRATION_V2 = """
PRAGMA foreign_keys = OFF;
BEGIN;
ALTER TABLE tasks ADD COLUMN description TEXT NOT NULL DEFAULT '';
ALTER TABLE tasks ADD COLUMN note TEXT NOT NULL DEFAULT '';
ALTER TABLE tasks ADD COLUMN tag TEXT NOT NULL DEFAULT 'FEATURE'
    CHECK (tag IN ('FEATURE', 'FIX', 'BUG', 'IMPROVEMENT', 'RESEARCH', 'DOCUMENTATION'));
ALTER TABLE tasks ADD COLUMN due_date TEXT NULL
    CHECK (due_date IS NULL OR date(due_date) IS due_date);

CREATE TABLE people_v2 (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    name  TEXT    NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 100),
    email TEXT    NOT NULL UNIQUE CHECK (length(trim(email)) >= 1),
    phone TEXT    NULL
);
INSERT INTO people_v2 (id, name, email) SELECT id, substr(trim(name), 1, 100), email FROM people;
DROP TABLE people;
ALTER TABLE people_v2 RENAME TO people;
COMMIT;
PRAGMA foreign_keys = ON;
"""

# Sürüm 2 -> 3:
#  * Kullanıcı hesapları: people.password_hash, role (admin/member), avatar_version, session_version
#  * Proje rolleri: project_members.role ('Yürütücü' / 'Üye'); her projenin ilk üyesi Yürütücü olur
#  * Proje içi görev numarası: tasks.task_number (#1, #2, ...) + projects.next_task_number sayacı.
#    Mevcut görevler proje içinde oluşturulma sırasına göre 1'den başlayarak numaralandırılır.
#  * Görev yürütücüsü: tasks.lead_person_id
_MIGRATION_V3 = """
BEGIN;
ALTER TABLE projects ADD COLUMN next_task_number INTEGER NOT NULL DEFAULT 1;
ALTER TABLE people ADD COLUMN password_hash TEXT NULL;
ALTER TABLE people ADD COLUMN role TEXT NOT NULL DEFAULT 'member' CHECK (role IN ('admin', 'member'));
ALTER TABLE people ADD COLUMN avatar_version INTEGER NULL;
ALTER TABLE people ADD COLUMN session_version INTEGER NOT NULL DEFAULT 0;
ALTER TABLE project_members ADD COLUMN role TEXT NOT NULL DEFAULT 'Üye' CHECK (role IN ('Yürütücü', 'Üye'));
ALTER TABLE tasks ADD COLUMN task_number INTEGER NOT NULL DEFAULT 0;
ALTER TABLE tasks ADD COLUMN lead_person_id INTEGER NULL REFERENCES people(id);

UPDATE tasks SET task_number = (
    SELECT rn FROM (SELECT id, ROW_NUMBER() OVER (PARTITION BY project_id ORDER BY id) AS rn FROM tasks) AS x
     WHERE x.id = tasks.id
);
UPDATE projects SET next_task_number =
    COALESCE((SELECT MAX(task_number) FROM tasks WHERE tasks.project_id = projects.id), 0) + 1;
UPDATE project_members SET role = 'Yürütücü'
 WHERE id IN (SELECT MIN(id) FROM project_members GROUP BY project_id);
COMMIT;
"""


STATUSES = ("Yapılacak", "Devam Ediyor", "Tamamlandı")
DEFAULT_COLUMN_COLORS = {"Yapılacak": "#EEF2F8", "Devam Ediyor": "#FCF5E8", "Tamamlandı": "#ECF6F0"}

# Sürüm 3 -> 4 (şema değişiklikleri; veri dönüşümü _migrate_v4 içinde):
#  * projects: project_type, description, leader_id (Proje Lideri), is_active / archived_at (pasif silme)
#  * people: is_active / deactivated_at (pasif silme), merged_into_id (mükerrer kayıt birleştirme)
#  * tasks: column_id (özel pano sütunları), completed_at (gecikme oranı için)
#  * yeni tablolar (schema.sql): project_columns, column_prefs, subtasks, notes, events,
#    event_attendees, conversations, conversation_participants, messages, conversation_reads, mail_log
_MIGRATION_V4_ALTER = """
ALTER TABLE projects ADD COLUMN project_type TEXT NOT NULL DEFAULT 'Yazılım' CHECK (length(trim(project_type)) BETWEEN 1 AND 40);
ALTER TABLE projects ADD COLUMN description TEXT NOT NULL DEFAULT '' CHECK (length(description) <= 1000);
ALTER TABLE projects ADD COLUMN leader_id INTEGER NULL REFERENCES people(id);
ALTER TABLE projects ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1));
ALTER TABLE projects ADD COLUMN archived_at TEXT NULL;
ALTER TABLE people ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1));
ALTER TABLE people ADD COLUMN deactivated_at TEXT NULL;
ALTER TABLE people ADD COLUMN merged_into_id INTEGER NULL REFERENCES people(id);
ALTER TABLE tasks ADD COLUMN column_id INTEGER NULL REFERENCES project_columns(id);
ALTER TABLE tasks ADD COLUMN completed_at TEXT NULL;
"""

# Türkçe alfabe sırası (A–Z listeleri için). SQLite'ın NOCASE harmanlaması Ç, Ğ, İ, Ö, Ş, Ü
# harflerini Z'den sonraya koyar; "TR" harmanlaması bunları doğru yerine yerleştirir.
_TR_ALPHABET = "abcçdefgğhıijklmnoöprsştuüvwxyz"
_TR_ORDER = {ch: i for i, ch in enumerate(_TR_ALPHABET)}


def tr_lower(text):
    return (text or "").replace("I", "ı").replace("İ", "i").lower()


def tr_sort_key(text):
    return tuple(_TR_ORDER.get(ch, 100 + ord(ch)) for ch in tr_lower(text).strip())


def _tr_collation(a, b):
    ka, kb = tr_sort_key(a), tr_sort_key(b)
    return (ka > kb) - (ka < kb)


def connect(path: str) -> sqlite3.Connection:
    """Yabancı anahtar kontrolü açık, satırları sözlük gibi dönen bir bağlantı açar."""
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.create_collation("TR", _tr_collation)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_db() -> sqlite3.Connection:
    """İstek (veya uygulama bağlamı) boyunca tek bir bağlantı kullanılır."""
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(_exc=None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def _table_exists(conn, name):
    row = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone()
    return row is not None


def _norm_name(name):
    return " ".join(tr_lower(name).split())


def merge_person(conn, duplicate_id, target_id):
    """Mükerrer kişi kaydını asıl kayda birleştirir (aynı transaction içinde çağrılmalı).

    Üyelikler, görev atamaları, yürütücülükler ve proje liderlikleri asıl kişiye taşınır; mükerrer
    kayıt silinmez, pasife alınır ve merged_into_id ile işaretlenir.
    """
    for row in conn.execute(
        "SELECT project_id, role FROM project_members WHERE person_id = ?", (duplicate_id,)
    ).fetchall():
        existing = conn.execute(
            "SELECT role FROM project_members WHERE project_id = ? AND person_id = ?", (row["project_id"], target_id)
        ).fetchone()
        if existing is None:
            conn.execute("UPDATE project_members SET person_id = ? WHERE project_id = ? AND person_id = ?",
                         (target_id, row["project_id"], duplicate_id))
        else:
            if row["role"] == "Yürütücü" and existing["role"] != "Yürütücü":
                conn.execute("UPDATE project_members SET role = 'Yürütücü' WHERE project_id = ? AND person_id = ?",
                             (row["project_id"], target_id))
            conn.execute("DELETE FROM project_members WHERE project_id = ? AND person_id = ?",
                         (row["project_id"], duplicate_id))
    conn.execute("UPDATE tasks SET assigned_person_id = ? WHERE assigned_person_id = ?", (target_id, duplicate_id))
    conn.execute("UPDATE tasks SET lead_person_id = ? WHERE lead_person_id = ?", (target_id, duplicate_id))
    conn.execute("UPDATE projects SET leader_id = ? WHERE leader_id = ?", (target_id, duplicate_id))
    conn.execute(
        "UPDATE people SET is_active = 0, merged_into_id = ?, deactivated_at = datetime('now'), "
        "session_version = session_version + 1 WHERE id = ?",
        (target_id, duplicate_id),
    )


def dedupe_people(conn):
    """Hesabı (şifresi) olmayan eski kişi kayıtlarını, aynı ada sahip hesaplı kayda birleştirir.

    Eski sürümlerde kişiler şifresiz oluşturulabiliyordu; demo/yeni hesaplarla birlikte aynı kişi iki
    kez görünüyor ve eski kayıtta "hesap yok" yazıyordu. Aynı ada sahip birden fazla hesap varsa en eski
    hesap (en küçük id) asıl kabul edilir. İki hesaplı kayıt kendiliğinden birleştirilmez.
    """
    rows = conn.execute("SELECT id, name, password_hash IS NOT NULL AS has_account FROM people WHERE is_active = 1").fetchall()
    accounts = {}
    for r in sorted(rows, key=lambda r: r["id"]):
        if r["has_account"]:
            accounts.setdefault(_norm_name(r["name"]), r["id"])
    merged = 0
    for r in rows:
        target = accounts.get(_norm_name(r["name"]))
        if not r["has_account"] and target and target != r["id"]:
            merge_person(conn, r["id"], target)
            merged += 1
    return merged


def _migrate_v4(conn):
    conn.execute("BEGIN")
    # executescript örtük COMMIT yaptığı için ifadeler tek tek, tek transaction içinde çalıştırılır.
    for statement in filter(None, (s.strip() for s in _MIGRATION_V4_ALTER.split(";"))):
        conn.execute(statement)
    # Yeni tablolar schema.sql'den (IF NOT EXISTS) - CREATE ifadeleri transaction içinde çalışabilir.
    for statement in _schema_statements():
        conn.execute(statement)
    # Proje Lideri: projedeki ilk Yürütücü.
    conn.execute("""
        UPDATE projects SET leader_id = (
            SELECT person_id FROM project_members pm
             WHERE pm.project_id = projects.id AND pm.role = 'Yürütücü' ORDER BY pm.id LIMIT 1)
    """)
    for (project_id,) in conn.execute("SELECT id FROM projects").fetchall():
        create_project_defaults(conn, project_id)
    conn.execute("""
        UPDATE tasks SET column_id = (
            SELECT c.id FROM project_columns c
             WHERE c.project_id = tasks.project_id AND c.status = tasks.status AND c.is_default = 1)
    """)
    merged = dedupe_people(conn)
    conn.execute("COMMIT")
    if merged:
        logger.info("%s mükerrer kişi kaydı birleştirildi.", merged)


def create_project_defaults(conn, project_id):
    """Projenin 3 varsayılan pano sütununu ve proje sohbet grubunu oluşturur (yoksa)."""
    for status in STATUSES:
        conn.execute(
            "INSERT OR IGNORE INTO project_columns (project_id, name, status, color, is_default) VALUES (?, ?, ?, ?, 1)",
            (project_id, status, status, DEFAULT_COLUMN_COLORS[status]),
        )
    conn.execute("INSERT OR IGNORE INTO conversations (kind, project_id) VALUES ('project', ?)", (project_id,))


def _schema_statements():
    """schema.sql içindeki CREATE TABLE / INDEX ifadeleri (tetikleyiciler hariç)."""
    text = SCHEMA_PATH.read_text(encoding="utf-8")
    text = "\n".join(line for line in text.splitlines() if not line.strip().startswith("--"))
    head = text.split("CREATE TRIGGER", 1)[0]
    return [s.strip() for s in head.split(";") if s.strip()]


def _run_script(script):
    def run(conn):
        conn.executescript(script)
    return run


# Sürüm 4 -> 5:
#  * tasks: iş yükü puanına 0 eklenir, 'OTHER' (Diğer) etiketi + custom_tag (serbest etiket metni).
#    SQLite CHECK kısıtını değiştiremediği için tablo verileri korunarak yeniden kurulur.
#  * subtasks: assigned_person_id ve effort_points (alt göreve ayrı kişi ve daha düşük puan)
#  * notes: note_date (takvimde görünen notlar)
#  * people: language ('tr' / 'en') ve theme ('light' / 'dark') tercihleri
#  * note_pages tablosu (schema.sql): serbest metin not sayfaları
TASKS_V5_DDL = """
CREATE TABLE tasks_v5 (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id         INTEGER NOT NULL REFERENCES projects(id),
    title              TEXT    NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 150),
    priority           TEXT    NOT NULL CHECK (priority IN ('Düşük', 'Orta', 'Yüksek')),
    status             TEXT    NOT NULL DEFAULT 'Yapılacak'
                       CHECK (status IN ('Yapılacak', 'Devam Ediyor', 'Tamamlandı')),
    effort_points      INTEGER NOT NULL CHECK (effort_points IN (0, 1, 2, 3, 5, 8, 13)),
    assigned_person_id INTEGER NULL REFERENCES people(id),
    description        TEXT    NOT NULL DEFAULT '',
    note               TEXT    NOT NULL DEFAULT '',
    tag                TEXT    NOT NULL DEFAULT 'FEATURE'
                       CHECK (tag IN ('FEATURE', 'FIX', 'BUG', 'IMPROVEMENT', 'RESEARCH', 'DOCUMENTATION', 'OTHER')),
    custom_tag         TEXT    NULL CHECK (custom_tag IS NULL OR length(trim(custom_tag)) BETWEEN 1 AND 30),
    due_date           TEXT    NULL CHECK (due_date IS NULL OR date(due_date) IS due_date),
    task_number        INTEGER NOT NULL DEFAULT 0,
    lead_person_id     INTEGER NULL REFERENCES people(id),
    column_id          INTEGER NULL REFERENCES project_columns(id),
    completed_at       TEXT    NULL
)
"""

_V5_COLUMNS = [
    ("subtasks", "assigned_person_id", "INTEGER NULL REFERENCES people(id)"),
    ("subtasks", "effort_points", "INTEGER NOT NULL DEFAULT 0 CHECK (effort_points IN (0, 1, 2, 3, 5, 8, 13))"),
    ("notes", "note_date", "TEXT NULL CHECK (note_date IS NULL OR date(note_date) IS note_date)"),
    ("people", "language", "TEXT NOT NULL DEFAULT 'tr' CHECK (language IN ('tr', 'en'))"),
    ("people", "theme", "TEXT NOT NULL DEFAULT 'light' CHECK (theme IN ('light', 'dark'))"),
]


def _columns(conn, table):
    return [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]


def _rebuild_tasks(conn, ddl, temp_name, before_copy=None):
    """tasks tablosunu verileri koruyarak yeni CHECK kısıtlarıyla yeniden kurar (transaction içinde çağrılır)."""
    if before_copy:
        conn.execute(before_copy)
    old = _columns(conn, "tasks")
    conn.execute(ddl)
    new = _columns(conn, temp_name)
    shared = ", ".join(c for c in new if c in old)
    conn.execute(f"INSERT INTO {temp_name} ({shared}) SELECT {shared} FROM tasks")
    conn.execute("DROP TABLE tasks")
    conn.execute(f"ALTER TABLE {temp_name} RENAME TO tasks")


def _migrate_v5(conn):
    conn.execute("PRAGMA foreign_keys = OFF")  # tablo yeniden kurulurken (transaction dışında ayarlanmalı)
    try:
        conn.execute("BEGIN")
        _rebuild_tasks(conn, TASKS_V5_DDL, "tasks_v5")
        for table, column, ddl in _V5_COLUMNS:
            if column not in _columns(conn, table):
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
        for statement in _schema_statements():
            conn.execute(statement)
        problems = conn.execute("PRAGMA foreign_key_check").fetchall()
        if problems:
            raise sqlite3.IntegrityError(f"Yabancı anahtar hatası: {problems[:3]}")
        conn.execute("COMMIT")
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


# Sürüm 5 -> 6: görev iş yükü puanı yeniden yalnızca 1, 2, 3, 5, 8, 13 (tasarım belgesindeki kural; 0 kaldırıldı).
# Varsa 0 puanlı görevler 1 puana yükseltilir (kayıt silinmez). Alt görevlerdeki 0 ("puan verilmemiş") değişmez.
TASKS_V6_DDL = TASKS_V5_DDL.replace("tasks_v5", "tasks_v6").replace(
    "effort_points      INTEGER NOT NULL CHECK (effort_points IN (0, 1, 2, 3, 5, 8, 13))",
    "effort_points      INTEGER NOT NULL CHECK (effort_points IN (1, 2, 3, 5, 8, 13))")
assert "IN (1, 2, 3, 5, 8, 13)" in TASKS_V6_DDL


def _migrate_v6(conn):
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        conn.execute("BEGIN")
        zero = conn.execute("SELECT COUNT(*) FROM tasks WHERE effort_points = 0").fetchone()[0]
        _rebuild_tasks(conn, TASKS_V6_DDL, "tasks_v6", before_copy="UPDATE tasks SET effort_points = 1 WHERE effort_points = 0")
        for statement in _schema_statements():
            conn.execute(statement)
        problems = conn.execute("PRAGMA foreign_key_check").fetchall()
        if problems:
            raise sqlite3.IntegrityError(f"Yabancı anahtar hatası: {problems[:3]}")
        conn.execute("COMMIT")
        if zero:
            logger.info("%s görevin 0 olan iş yükü puanı 1 yapıldı.", zero)
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


MIGRATIONS = ((1, _run_script(_MIGRATION_V2)), (2, _run_script(_MIGRATION_V3)), (3, _migrate_v4), (4, _migrate_v5),
              (5, _migrate_v6))


def migrate(conn: sqlite3.Connection) -> None:
    """Veritabanını en güncel şema sürümüne getirir. Mevcut veriler korunur."""
    version = conn.execute("PRAGMA user_version").fetchone()[0]

    if version == 0 and _table_exists(conn, "projects"):
        version = 1  # user_version kullanılmadan önce oluşturulmuş ilk sürüm

    for from_version, step in MIGRATIONS:
        if version != from_version:
            continue
        logger.info("Veritabanı sürüm %s'den %s'e yükseltiliyor...", from_version, from_version + 1)
        try:
            step(conn)
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            conn.execute("PRAGMA foreign_keys = ON")
            raise
        version = from_version + 1
        conn.execute(f"PRAGMA user_version = {version}")
        conn.commit()

    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    conn.commit()


def init_db() -> None:
    conn = connect(current_app.config["DATABASE"])
    try:
        migrate(conn)
    finally:
        conn.close()


@click.command("init-db")
def init_db_command() -> None:
    """flask --app taskmanager init-db"""
    init_db()
    click.echo("Veritabanı hazır.")


def init_app(app) -> None:
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
    with app.app_context():
        init_db()
