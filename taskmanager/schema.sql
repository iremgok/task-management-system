-- Proje ve Görev Yönetim Sistemi - SQLite şeması
-- Tablolar "IF NOT EXISTS" ile oluşturulur; uygulama her açılışta güvenle çalıştırabilir.

CREATE TABLE IF NOT EXISTS projects (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT    NOT NULL
         CHECK (length(trim(name)) BETWEEN 1 AND 100)
);

CREATE TABLE IF NOT EXISTS people (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    name  TEXT    NOT NULL CHECK (length(trim(name)) >= 1),
    email TEXT    NOT NULL UNIQUE COLLATE NOCASE
          CHECK (length(trim(email)) >= 1)
);

CREATE TABLE IF NOT EXISTS project_members (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    person_id  INTEGER NOT NULL REFERENCES people(id),
    UNIQUE (project_id, person_id)
);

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
    assigned_person_id INTEGER NULL REFERENCES people(id)
);

CREATE INDEX IF NOT EXISTS idx_tasks_project  ON tasks(project_id);
CREATE INDEX IF NOT EXISTS idx_tasks_assignee ON tasks(assigned_person_id);
CREATE INDEX IF NOT EXISTS idx_members_person ON project_members(person_id);
