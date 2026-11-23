-- TaskFlow - SQLite şeması (sürüm 5)
-- Tüm ifadeler "IF NOT EXISTS" kullanır; uygulama her açılışta güvenle çalıştırabilir.
-- Eski veritabanları database.py içindeki geçişlerle bu şemaya yükseltilir.
--
-- Kalıcı silme politikası: projeler ve kişiler ASLA silinmez; is_active = 0 ile pasife alınır
-- (arayüzde gizlenir, veritabanında korunur). Görevler, alt görevler, notlar, takvim etkinlikleri
-- ve özel pano sütunları silinebilir.

-- next_task_number: projedeki bir sonraki görev numarası. Yalnızca artar; silinen numaralar
-- tekrar kullanılmaz. leader_id: Proje Lideri (projede her zaman 'Yürütücü' rolündedir).
CREATE TABLE IF NOT EXISTS projects (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    name             TEXT    NOT NULL
                     CHECK (length(trim(name)) BETWEEN 1 AND 100),
    next_task_number INTEGER NOT NULL DEFAULT 1,
    project_type     TEXT    NOT NULL DEFAULT 'Yazılım' CHECK (length(trim(project_type)) BETWEEN 1 AND 40),
    description      TEXT    NOT NULL DEFAULT '' CHECK (length(description) <= 1000),
    leader_id        INTEGER NULL REFERENCES people(id),
    is_active        INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    archived_at      TEXT    NULL
);

-- Kişiler aynı zamanda sistem kullanıcılarıdır (password_hash doluysa giriş yapabilir).
-- E-posta benzersizliği büyük/küçük harfe DUYARLIDIR (BINARY): 'Ali@x.com' ve 'ali@x.com' farklıdır.
-- merged_into_id: mükerrer kaydın birleştirildiği asıl kişi (birleştirilen kayıt pasiftir).
CREATE TABLE IF NOT EXISTS people (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT    NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 100),
    email           TEXT    NOT NULL UNIQUE CHECK (length(trim(email)) >= 1),
    phone           TEXT    NULL,
    password_hash   TEXT    NULL,
    role            TEXT    NOT NULL DEFAULT 'member' CHECK (role IN ('admin', 'member')),
    avatar_version  INTEGER NULL,
    session_version INTEGER NOT NULL DEFAULT 0,
    is_active       INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    deactivated_at  TEXT    NULL,
    merged_into_id  INTEGER NULL REFERENCES people(id),
    language        TEXT    NOT NULL DEFAULT 'tr' CHECK (language IN ('tr', 'en')),
    theme           TEXT    NOT NULL DEFAULT 'light' CHECK (theme IN ('light', 'dark'))
);

-- role: 'Yürütücü' proje yetkilisidir (projeyi düzenler, üyeleri yönetir, görev yürütücüsü olabilir).
CREATE TABLE IF NOT EXISTS project_members (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    person_id  INTEGER NOT NULL REFERENCES people(id),
    role       TEXT    NOT NULL DEFAULT 'Üye' CHECK (role IN ('Yürütücü', 'Üye')),
    UNIQUE (project_id, person_id)
);

-- Pano sütunları (bucket). Her projede silinemeyen 3 varsayılan sütun vardır (is_default = 1,
-- her durum için bir tane). Özel sütunlar bir temel duruma bağlıdır: bir görev sütuna taşındığında
-- durumu sütunun durumu olur; böylece açık iş yükü / istatistik kuralları değişmez.
CREATE TABLE IF NOT EXISTS project_columns (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    name       TEXT    NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 40),
    status     TEXT    NOT NULL CHECK (status IN ('Yapılacak', 'Devam Ediyor', 'Tamamlandı')),
    color      TEXT    NOT NULL DEFAULT '#EEF2F8'
               CHECK (length(color) = 7 AND color GLOB '#[0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f]'),
    is_default INTEGER NOT NULL DEFAULT 0 CHECK (is_default IN (0, 1)),
    created_at TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Kullanıcıya özel sütun görünürlüğü (göz ikonu ile daraltma).
CREATE TABLE IF NOT EXISTS column_prefs (
    person_id INTEGER NOT NULL REFERENCES people(id),
    column_id INTEGER NOT NULL REFERENCES project_columns(id) ON DELETE CASCADE,
    collapsed INTEGER NOT NULL DEFAULT 0 CHECK (collapsed IN (0, 1)),
    PRIMARY KEY (person_id, column_id)
);

-- id: sistem genelinde benzersiz kimlik (API'de kullanılır).
-- task_number: proje içindeki görünen numara (#1, #2, ...); UNIQUE(project_id, task_number).
-- assigned_person_id: en fazla bir kişi; NULL = atanmamış.
-- lead_person_id: görevin proje yürütücüsü (atanan kişiden ayrı alan).
-- column_id: görevin bulunduğu pano sütunu; completed_at: Tamamlandı'ya geçiş zamanı.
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
                       CHECK (effort_points IN (0, 1, 2, 3, 5, 8, 13)),
    assigned_person_id INTEGER NULL REFERENCES people(id),
    description        TEXT    NOT NULL DEFAULT '',
    note               TEXT    NOT NULL DEFAULT '',
    tag                TEXT    NOT NULL DEFAULT 'FEATURE'
                       CHECK (tag IN ('FEATURE', 'FIX', 'BUG', 'IMPROVEMENT', 'RESEARCH', 'DOCUMENTATION', 'OTHER')),
    custom_tag         TEXT    NULL CHECK (custom_tag IS NULL OR length(trim(custom_tag)) BETWEEN 1 AND 30),
    due_date           TEXT    NULL
                       CHECK (due_date IS NULL OR date(due_date) IS due_date),
    task_number        INTEGER NOT NULL DEFAULT 0,
    lead_person_id     INTEGER NULL REFERENCES people(id),
    column_id          INTEGER NULL REFERENCES project_columns(id),
    completed_at       TEXT    NULL
);

-- Alt görevler (görev silinince birlikte silinir).
CREATE TABLE IF NOT EXISTS subtasks (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id      INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    title        TEXT    NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 150),
    is_done      INTEGER NOT NULL DEFAULT 0 CHECK (is_done IN (0, 1)),
    created_at   TEXT    NOT NULL DEFAULT (datetime('now')),
    completed_at TEXT    NULL,
    assigned_person_id INTEGER NULL REFERENCES people(id),
    effort_points INTEGER NOT NULL DEFAULT 0 CHECK (effort_points IN (0, 1, 2, 3, 5, 8, 13))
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

-- Diğer otomatik e-postaların (üyelik, davet) kaydı.
CREATE TABLE IF NOT EXISTS mail_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    kind       TEXT    NOT NULL,
    recipient  TEXT    NOT NULL,
    subject    TEXT    NOT NULL,
    status     TEXT    NOT NULL CHECK (status IN ('sent', 'failed')),
    mailer     TEXT    NOT NULL,
    error      TEXT    NULL,
    created_at TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Kişisel notlar (yalnızca sahibi görür).
CREATE TABLE IF NOT EXISTS notes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id   INTEGER NOT NULL REFERENCES people(id),
    title      TEXT    NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 100),
    content    TEXT    NOT NULL DEFAULT '' CHECK (length(content) <= 2000),
    color      TEXT    NOT NULL DEFAULT 'yellow'
               CHECK (color IN ('yellow', 'green', 'blue', 'purple', 'pink', 'orange', 'gray')),
    status     TEXT    NOT NULL DEFAULT 'Fikirler'
               CHECK (status IN ('Fikirler', 'Yapılacaklar', 'Tamamlananlar')),
    position   INTEGER NOT NULL DEFAULT 0,
    created_at TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT    NOT NULL DEFAULT (datetime('now')),
    note_date  TEXT    NULL CHECK (note_date IS NULL OR date(note_date) IS note_date)
);

-- Serbest metin not sayfaları (Notlar ekranındaki metin alanı ve sidebar'daki not sekmeleri).
-- is_default = 1: Notlar ekranındaki kişisel metin alanı (kişi başına bir tane).
CREATE TABLE IF NOT EXISTS note_pages (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id   INTEGER NOT NULL REFERENCES people(id),
    title      TEXT    NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 60),
    content    TEXT    NOT NULL DEFAULT '' CHECK (length(content) <= 20000),
    is_default INTEGER NOT NULL DEFAULT 0 CHECK (is_default IN (0, 1)),
    created_at TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Takvim: toplantı / etkinlik. Zamanlar yerel saatle 'YYYY-MM-DDTHH:MM' biçimindedir.
CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT    NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 150),
    description TEXT    NOT NULL DEFAULT '' CHECK (length(description) <= 1000),
    kind        TEXT    NOT NULL DEFAULT 'Toplantı' CHECK (kind IN ('Toplantı', 'Etkinlik')),
    location    TEXT    NOT NULL DEFAULT '' CHECK (length(location) <= 200),
    start_at    TEXT    NOT NULL CHECK (length(start_at) = 16),
    end_at      TEXT    NOT NULL CHECK (length(end_at) = 16),
    project_id  INTEGER NULL REFERENCES projects(id),
    created_by  INTEGER NOT NULL REFERENCES people(id),
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    CHECK (end_at > start_at)
);

CREATE TABLE IF NOT EXISTS event_attendees (
    event_id  INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    person_id INTEGER NOT NULL REFERENCES people(id),
    response  TEXT    NOT NULL DEFAULT 'Bekliyor' CHECK (response IN ('Bekliyor', 'Katılıyor', 'Katılmıyor')),
    PRIMARY KEY (event_id, person_id)
);

-- Mesajlaşma. 'project': her projenin otomatik sohbet grubu (katılımcılar = proje üyeleri).
-- 'dm': iki kişi arasındaki birebir sohbet (dm_key = 'küçükId:büyükId').
CREATE TABLE IF NOT EXISTS conversations (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    kind       TEXT    NOT NULL CHECK (kind IN ('dm', 'project')),
    project_id INTEGER NULL UNIQUE REFERENCES projects(id),
    dm_key     TEXT    NULL UNIQUE,
    created_at TEXT    NOT NULL DEFAULT (datetime('now')),
    CHECK ((kind = 'project' AND project_id IS NOT NULL AND dm_key IS NULL)
        OR (kind = 'dm' AND dm_key IS NOT NULL AND project_id IS NULL))
);

CREATE TABLE IF NOT EXISTS conversation_participants (
    conversation_id INTEGER NOT NULL REFERENCES conversations(id),
    person_id       INTEGER NOT NULL REFERENCES people(id),
    PRIMARY KEY (conversation_id, person_id)
);

CREATE TABLE IF NOT EXISTS messages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id),
    sender_id       INTEGER NOT NULL REFERENCES people(id),
    body            TEXT    NOT NULL CHECK (length(trim(body)) BETWEEN 1 AND 2000),
    created_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS conversation_reads (
    conversation_id      INTEGER NOT NULL REFERENCES conversations(id),
    person_id            INTEGER NOT NULL REFERENCES people(id),
    last_read_message_id INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (conversation_id, person_id)
);

CREATE TABLE IF NOT EXISTS app_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tasks_project  ON tasks(project_id);
CREATE INDEX IF NOT EXISTS idx_tasks_assignee ON tasks(assigned_person_id);
CREATE INDEX IF NOT EXISTS idx_tasks_lead     ON tasks(lead_person_id);
CREATE INDEX IF NOT EXISTS idx_tasks_due      ON tasks(due_date);
CREATE INDEX IF NOT EXISTS idx_tasks_column   ON tasks(column_id);
CREATE INDEX IF NOT EXISTS idx_members_person ON project_members(person_id);
CREATE INDEX IF NOT EXISTS idx_subtasks_task  ON subtasks(task_id);
CREATE INDEX IF NOT EXISTS idx_notes_owner    ON notes(owner_id, status, position);
CREATE INDEX IF NOT EXISTS idx_events_start   ON events(start_at);
CREATE INDEX IF NOT EXISTS idx_attendees_person ON event_attendees(person_id);
CREATE INDEX IF NOT EXISTS idx_messages_conv  ON messages(conversation_id, id);
CREATE INDEX IF NOT EXISTS idx_columns_project ON project_columns(project_id);
CREATE UNIQUE INDEX IF NOT EXISTS ux_tasks_project_number ON tasks(project_id, task_number);
CREATE INDEX IF NOT EXISTS idx_note_pages_owner ON note_pages(owner_id);
CREATE UNIQUE INDEX IF NOT EXISTS ux_note_pages_default ON note_pages(owner_id) WHERE is_default = 1;
CREATE UNIQUE INDEX IF NOT EXISTS ux_columns_default ON project_columns(project_id, status) WHERE is_default = 1;
CREATE UNIQUE INDEX IF NOT EXISTS ux_columns_name ON project_columns(project_id, name COLLATE NOCASE);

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

-- Projeler ve kişiler kalıcı olarak silinemez (pasif silme: is_active = 0).
CREATE TRIGGER IF NOT EXISTS trg_projects_no_delete BEFORE DELETE ON projects
BEGIN
    SELECT RAISE(ABORT, 'projects cannot be deleted; set is_active = 0');
END;
CREATE TRIGGER IF NOT EXISTS trg_people_no_delete BEFORE DELETE ON people
BEGIN
    SELECT RAISE(ABORT, 'people cannot be deleted; set is_active = 0');
END;

-- Görevin sütunu aynı projeye ait olmalı.
CREATE TRIGGER IF NOT EXISTS trg_tasks_column_project BEFORE UPDATE OF column_id ON tasks
WHEN NEW.column_id IS NOT NULL
 AND (SELECT project_id FROM project_columns WHERE id = NEW.column_id) IS NOT NEW.project_id
BEGIN
    SELECT RAISE(ABORT, 'column belongs to another project');
END;
CREATE TRIGGER IF NOT EXISTS trg_tasks_column_project_insert BEFORE INSERT ON tasks
WHEN NEW.column_id IS NOT NULL
 AND (SELECT project_id FROM project_columns WHERE id = NEW.column_id) IS NOT NEW.project_id
BEGIN
    SELECT RAISE(ABORT, 'column belongs to another project');
END;
