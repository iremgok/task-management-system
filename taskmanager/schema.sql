-- Proje ve Görev Yönetim Sistemi - SQLite şeması (sürüm 2)
-- Tüm ifadeler "IF NOT EXISTS" kullanır; uygulama her açılışta güvenle çalıştırabilir.
-- Eski (sürüm 1) veritabanları database.py içindeki geçişle bu şemaya yükseltilir.

CREATE TABLE IF NOT EXISTS projects (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT    NOT NULL
         CHECK (length(trim(name)) BETWEEN 1 AND 100)
);

-- E-posta benzersizliği büyük/küçük harfe DUYARLIDIR (BINARY karşılaştırma):
-- 'Ali@x.com' ve 'ali@x.com' iki ayrı kayıt olabilir.
CREATE TABLE IF NOT EXISTS people (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    name  TEXT    NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 100),
    email TEXT    NOT NULL UNIQUE CHECK (length(trim(email)) >= 1),
    phone TEXT    NULL
);

CREATE TABLE IF NOT EXISTS project_members (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    person_id  INTEGER NOT NULL REFERENCES people(id),
    UNIQUE (project_id, person_id)
);

-- AUTOINCREMENT: görev numaraları (#id) 1'den başlar ve silinen numaralar tekrar kullanılmaz.
CREATE TABLE IF NOT EXISTS tasks (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id         INTEGER NOT NULL REFERENCES projects(id),
    title              TEXT    NOT NULL
                       CHECK (length(trim(title)) BETWEEN 1 AND 150),
    priority           TEXT    NOT NULL
                       CHECK (priority IN ('Düşük', 'Orta', 'Yüksek')),
    status             TEXT    NOT NULL DEFAULT 'Yapılacak'
                       CHECK (status IN ('Yapılacak', 'Devam Ediyor', 'Tamamlandı')),
    effort_points      INTEGER NOT NULL
                       CHECK (effort_points IN (1, 2, 3, 5, 8, 13)),
    assigned_person_id INTEGER NULL REFERENCES people(id),
    description        TEXT    NOT NULL DEFAULT '',
    note               TEXT    NOT NULL DEFAULT '',
    tag                TEXT    NOT NULL DEFAULT 'FEATURE'
                       CHECK (tag IN ('FEATURE', 'FIX', 'BUG', 'IMPROVEMENT', 'RESEARCH', 'DOCUMENTATION')),
    due_date           TEXT    NULL
                       CHECK (due_date IS NULL OR date(due_date) IS due_date)
);

-- Teslim tarihi hatırlatmalarının gönderim kaydı.
-- UNIQUE(task_id, kind, due_date): aynı görev + aynı teslim tarihi için tek hatırlatma.
CREATE TABLE IF NOT EXISTS task_notifications (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id         INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    kind            TEXT    NOT NULL DEFAULT 'due_reminder',
    due_date        TEXT    NOT NULL,
    recipient_email TEXT    NOT NULL,
    status          TEXT    NOT NULL CHECK (status IN ('pending', 'sent', 'failed')),
    attempts        INTEGER NOT NULL DEFAULT 0,
    last_error      TEXT    NULL,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    sent_at         TEXT    NULL,
    UNIQUE (task_id, kind, due_date)
);

CREATE TABLE IF NOT EXISTS app_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tasks_project  ON tasks(project_id);
CREATE INDEX IF NOT EXISTS idx_tasks_assignee ON tasks(assigned_person_id);
CREATE INDEX IF NOT EXISTS idx_tasks_due      ON tasks(due_date);
CREATE INDEX IF NOT EXISTS idx_members_person ON project_members(person_id);
