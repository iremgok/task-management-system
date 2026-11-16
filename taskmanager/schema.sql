-- TaskFlow - SQLite şeması (sürüm 3)
-- Tüm ifadeler "IF NOT EXISTS" kullanır; uygulama her açılışta güvenle çalıştırabilir.
-- Eski veritabanları database.py içindeki geçişlerle bu şemaya yükseltilir.

-- next_task_number: projedeki bir sonraki görev numarası. Yalnızca artar; silinen numaralar
-- tekrar kullanılmaz.
CREATE TABLE IF NOT EXISTS projects (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    name             TEXT    NOT NULL
                     CHECK (length(trim(name)) BETWEEN 1 AND 100),
    next_task_number INTEGER NOT NULL DEFAULT 1
);

-- Kişiler aynı zamanda sistem kullanıcılarıdır (password_hash doluysa giriş yapabilir).
-- E-posta benzersizliği büyük/küçük harfe DUYARLIDIR (BINARY): 'Ali@x.com' ve 'ali@x.com' farklıdır.
CREATE TABLE IF NOT EXISTS people (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT    NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 100),
    email           TEXT    NOT NULL UNIQUE CHECK (length(trim(email)) >= 1),
    phone           TEXT    NULL,
    password_hash   TEXT    NULL,
    role            TEXT    NOT NULL DEFAULT 'member' CHECK (role IN ('admin', 'member')),
    avatar_version  INTEGER NULL,
    session_version INTEGER NOT NULL DEFAULT 0
);

-- role: 'Yürütücü' proje yetkilisidir (projeyi düzenler, üyeleri yönetir, görev yürütücüsü olabilir).
CREATE TABLE IF NOT EXISTS project_members (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    person_id  INTEGER NOT NULL REFERENCES people(id),
    role       TEXT    NOT NULL DEFAULT 'Üye' CHECK (role IN ('Yürütücü', 'Üye')),
    UNIQUE (project_id, person_id)
);

-- id: sistem genelinde benzersiz kimlik (API'de kullanılır).
-- task_number: proje içindeki görünen numara (#1, #2, ...); UNIQUE(project_id, task_number).
-- assigned_person_id: en fazla bir kişi; NULL = atanmamış.
-- lead_person_id: görevin proje yürütücüsü (atanan kişiden ayrı alan).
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
                       CHECK (due_date IS NULL OR date(due_date) IS due_date),
    task_number        INTEGER NOT NULL DEFAULT 0,
    lead_person_id     INTEGER NULL REFERENCES people(id)
);

-- Teslim tarihi hatırlatmalarının gönderim kaydı.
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
CREATE INDEX IF NOT EXISTS idx_tasks_lead     ON tasks(lead_person_id);
CREATE INDEX IF NOT EXISTS idx_tasks_due      ON tasks(due_date);
CREATE INDEX IF NOT EXISTS idx_members_person ON project_members(person_id);
CREATE UNIQUE INDEX IF NOT EXISTS ux_tasks_project_number ON tasks(project_id, task_number);

-- Görev numarası 1'den küçük olamaz (ALTER ile eklenen sütunlarda CHECK yerine tetikleyici).
CREATE TRIGGER IF NOT EXISTS trg_tasks_number_insert BEFORE INSERT ON tasks
WHEN NEW.task_number < 1
BEGIN
    SELECT RAISE(ABORT, 'task_number must be >= 1');
END;
CREATE TRIGGER IF NOT EXISTS trg_tasks_number_update BEFORE UPDATE OF task_number, project_id ON tasks
BEGIN
    SELECT RAISE(ABORT, 'task_number and project_id are immutable');
END;
