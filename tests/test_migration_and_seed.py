"""Eski şemadan geçiş ve örnek veri yükleme."""

import sqlite3

from taskmanager import create_app

LEGACY_SCHEMA = """
CREATE TABLE projects (id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 100));
CREATE TABLE people (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL CHECK (length(trim(name)) >= 1),
    email TEXT NOT NULL UNIQUE COLLATE NOCASE CHECK (length(trim(email)) >= 1));
CREATE TABLE project_members (id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id), person_id INTEGER NOT NULL REFERENCES people(id),
    UNIQUE (project_id, person_id));
CREATE TABLE tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER NOT NULL REFERENCES projects(id),
    title TEXT NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 150),
    priority TEXT NOT NULL CHECK (priority IN ('Düşük', 'Orta', 'Yüksek')),
    status TEXT NOT NULL DEFAULT 'Yapılacak' CHECK (status IN ('Yapılacak', 'Devam Ediyor', 'Tamamlandı')),
    effort_points INTEGER NOT NULL CHECK (effort_points IN (1, 2, 3, 5, 8, 13)),
    assigned_person_id INTEGER NULL REFERENCES people(id));
INSERT INTO projects (name) VALUES ('Eski Proje');
INSERT INTO people (name, email) VALUES ('Ali', 'ali@x.com');
INSERT INTO project_members (project_id, person_id) VALUES (1, 1);
INSERT INTO tasks (project_id, title, priority, effort_points, assigned_person_id) VALUES (1, 'Eski görev', 'Orta', 5, 1);
INSERT INTO tasks (project_id, title, priority, effort_points) VALUES (1, 'Silinecek', 'Orta', 1);
DELETE FROM tasks WHERE id = 2;
"""


def test_legacy_database_is_migrated(tmp_path):
    path = tmp_path / "legacy.sqlite3"
    conn = sqlite3.connect(path)
    conn.executescript(LEGACY_SCHEMA)
    conn.close()

    app = create_app({"TESTING": True, "DATABASE": str(path)})
    client = app.test_client()

    board = client.get("/api/projects/1/tasks").get_json()
    task = board["tasks"][0]
    assert task["title"] == "Eski görev" and task["tag"] == "FEATURE" and task["due_date"] is None
    assert board["members"][0]["name"] == "Ali"

    # e-posta artık büyük/küçük harfe duyarlı
    assert client.post("/api/people", json={"name": "Ali 2", "email": "Ali@x.com"}).status_code == 201
    assert client.post("/api/people", json={"name": "Ali 3", "email": "ali@x.com"}).status_code == 409

    # yeni alanlar kullanılabilir; silinmiş #2 numarası tekrar kullanılmaz
    res = client.post("/api/projects/1/tasks", json={
        "title": "Yeni", "priority": "Orta", "effort_points": 3, "tag": "BUG", "due_date": "2030-01-01",
        "assigned_person_id": 1,
    })
    assert res.status_code == 201 and res.get_json()["id"] == 3

    conn = sqlite3.connect(path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 2
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    conn.close()

    # ikinci açılış sorunsuz (geçiş tekrar çalışmaz)
    create_app({"TESTING": True, "DATABASE": str(path)})


def test_demo_data_seeded_only_into_empty_db(tmp_path):
    path = str(tmp_path / "demo.sqlite3")
    app = create_app({"TESTING": True, "DATABASE": path, "SEED_DEMO_DATA": True})
    client = app.test_client()
    people = client.get("/api/people").get_json()
    projects = client.get("/api/projects").get_json()
    assert len(people) >= 8 and len(projects) >= 2
    assert all(p["phone"] for p in people)

    tasks = [t for p in projects for t in client.get(f"/api/projects/{p['id']}/tasks").get_json()["tasks"]]
    assert len(tasks) >= 20
    assert {t["status"] for t in tasks} == {"Yapılacak", "Devam Ediyor", "Tamamlandı"}
    assert any(t["assigned_person_id"] is None for t in tasks)
    assert len({t["tag"] for t in tasks}) >= 4

    # tekrar açılışta veri çoğaltılmaz
    create_app({"TESTING": True, "DATABASE": path, "SEED_DEMO_DATA": True})
    assert len(client.get("/api/people").get_json()) == len(people)


def test_demo_data_not_added_to_existing_data(tmp_path):
    path = str(tmp_path / "user.sqlite3")
    app = create_app({"TESTING": True, "DATABASE": path})
    app.test_client().post("/api/projects", json={"name": "Benim projem"})
    app = create_app({"TESTING": True, "DATABASE": path, "SEED_DEMO_DATA": True})
    projects = app.test_client().get("/api/projects").get_json()
    assert [p["name"] for p in projects] == ["Benim projem"]
