"""Eski şemalardan geçiş ve örnek veri yükleme."""

import sqlite3

from helpers import PASSWORD, login, make_client
from taskmanager import create_app

LEGACY_V1_SCHEMA = """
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
INSERT INTO projects (name) VALUES ('Silinmiş Proje');
INSERT INTO projects (name) VALUES ('Eski Proje');
INSERT INTO people (name, email) VALUES ('Ali', 'ali@x.com');
INSERT INTO people (name, email) VALUES ('Veli', 'veli@x.com');
INSERT INTO project_members (project_id, person_id) VALUES (2, 1);
INSERT INTO project_members (project_id, person_id) VALUES (2, 2);
INSERT INTO tasks (project_id, title, priority, effort_points) VALUES (1, 'a', 'Orta', 1);
INSERT INTO tasks (project_id, title, priority, effort_points) VALUES (1, 'b', 'Orta', 1);
INSERT INTO tasks (project_id, title, priority, effort_points, assigned_person_id) VALUES (2, 'Eski görev', 'Orta', 5, 1);
INSERT INTO tasks (project_id, title, priority, effort_points) VALUES (2, 'İkinci görev', 'Orta', 2);
DELETE FROM tasks WHERE project_id = 1;
DELETE FROM projects WHERE id = 1;
"""


def test_legacy_database_is_migrated(tmp_path):
    path = tmp_path / "legacy.sqlite3"
    conn = sqlite3.connect(path)
    conn.executescript(LEGACY_V1_SCHEMA)
    conn.close()

    app = create_app({"TESTING": True, "DATABASE": str(path)})

    conn = sqlite3.connect(path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 5
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    # Görevler proje içinde #1'den numaralandı (global id 3 ve 4 olsalar da)
    assert conn.execute("SELECT id, task_number FROM tasks ORDER BY id").fetchall() == [(3, 1), (4, 2)]
    assert conn.execute("SELECT next_task_number FROM projects WHERE id = 2").fetchone()[0] == 3
    # İlk üye Yürütücü oldu
    assert conn.execute("SELECT person_id, role FROM project_members ORDER BY id").fetchall() == [(1, "Yürütücü"), (2, "Üye")]
    assert conn.execute("SELECT COUNT(*) FROM people WHERE password_hash IS NULL").fetchone()[0] == 2
    # v4: varsayılan pano sütunları, görevlerin sütunları, Proje Lideri ve proje sohbet grubu
    assert conn.execute("SELECT name, is_default FROM project_columns WHERE project_id = 2 ORDER BY id").fetchall() == [
        ("Yapılacak", 1), ("Devam Ediyor", 1), ("Tamamlandı", 1)]
    assert conn.execute("SELECT COUNT(*) FROM tasks WHERE column_id IS NULL").fetchone()[0] == 0
    assert conn.execute("SELECT leader_id, is_active FROM projects WHERE id = 2").fetchone() == (1, 1)
    assert conn.execute("SELECT COUNT(*) FROM conversations WHERE project_id = 2").fetchone()[0] == 1
    conn.close()

    # Eski kişilerin şifresi yok: ilk kayıt olan kişi yönetici olur ve onlara şifre tanımlar
    admin = make_client(app)
    res = admin.post("/api/auth/register", json={"name": "Yönetici", "email": "admin@x.com", "password": PASSWORD})
    assert res.get_json()["role"] == "admin"
    assert admin.get("/api/projects").get_json() == []  # üyesi olmadığı eski projeyi görmez
    assert admin.put("/api/people/1", json={"password": PASSWORD}).status_code == 200

    ali = login(app, "ali@x.com")
    board = ali.get("/api/projects/2/tasks").get_json()
    assert [(t["task_number"], t["title"], t["tag"]) for t in board["tasks"]] == [(1, "Eski görev", "FEATURE"), (2, "İkinci görev", "FEATURE")]
    new = ali.post("/api/projects/2/tasks", json={"title": "Yeni", "priority": "Orta", "effort_points": 3}).get_json()
    assert new["task_number"] == 3

    # e-posta artık büyük/küçük harfe duyarlı
    assert admin.post("/api/people", json={"name": "Ali 2", "email": "Ali@x.com", "password": PASSWORD}).status_code == 201

    # ikinci açılış sorunsuz (geçiş tekrar çalışmaz)
    create_app({"TESTING": True, "DATABASE": str(path)})


def test_v2_database_is_migrated(tmp_path):
    """Bir önceki sürümün (v2) şemasıyla oluşturulmuş veritabanı."""
    path = tmp_path / "v2.sqlite3"
    conn = sqlite3.connect(path)
    conn.executescript(LEGACY_V1_SCHEMA)
    conn.close()
    from taskmanager import database

    conn = database.connect(str(path))
    conn.executescript(database._MIGRATION_V2)  # yalnızca v2'ye kadar yükselt
    conn.execute("PRAGMA user_version = 2")
    conn.commit()
    conn.close()

    create_app({"TESTING": True, "DATABASE": str(path)})
    conn = sqlite3.connect(path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 5
    assert conn.execute("SELECT task_number FROM tasks ORDER BY id").fetchall() == [(1,), (2,)]
    conn.close()


def test_demo_data_seeded_only_into_empty_db(tmp_path):
    path = str(tmp_path / "demo.sqlite3")
    app = create_app({"TESTING": True, "DATABASE": path, "SEED_DEMO_DATA": True, "SHOW_DEMO_LOGIN_HINT": True})
    hint = make_client(app).get("/api/auth/config").get_json()["demo"]
    assert hint["email"] == "ayse.yilmaz@example.com"

    client = login(app, hint["email"], hint["password"])
    me = client.get("/api/auth/me").get_json()
    assert me["role"] == "admin"
    people = client.get("/api/people").get_json()
    assert len(people) >= 8 and all(p["phone"] and p["has_account"] for p in people)

    projects = client.get("/api/projects").get_json()
    assert len(projects) == 3 and all(p["leads"] for p in projects)
    tasks = [t for p in projects for t in client.get(f"/api/projects/{p['id']}/tasks").get_json()["tasks"]]
    assert len(tasks) >= 20
    assert {t["status"] for t in tasks} == {"Yapılacak", "Devam Ediyor", "Tamamlandı"}
    assert any(t["assigned_person_id"] is None for t in tasks)
    assert len({t["tag"] for t in tasks}) >= 4
    # Her projenin ilk görevi #1, numaralar ardışık
    for p in projects:
        numbers = [t["task_number"] for t in client.get(f"/api/projects/{p['id']}/tasks").get_json()["tasks"]]
        assert numbers == list(range(1, len(numbers) + 1))

    # tekrar açılışta veri çoğaltılmaz
    create_app({"TESTING": True, "DATABASE": path, "SEED_DEMO_DATA": True})
    assert len(client.get("/api/people").get_json()) == len(people)


def test_demo_hint_hidden_after_password_change(tmp_path):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "d.sqlite3"), "SEED_DEMO_DATA": True, "SHOW_DEMO_LOGIN_HINT": True})
    client = login(app, "ayse.yilmaz@example.com", "TaskFlow2026")
    client.put("/api/me/password", json={"current_password": "TaskFlow2026", "new_password": "BaskaSifre7"})
    assert make_client(app).get("/api/auth/config").get_json()["demo"] is None


def test_demo_seed_is_additive_and_keeps_user_data(tmp_path):
    path = str(tmp_path / "user.sqlite3")
    app = create_app({"TESTING": True, "DATABASE": path})
    user = make_client(app)
    user.post("/api/auth/register", json={"name": "Benim", "email": "ben@example.com", "password": PASSWORD})
    user.post("/api/projects", json={"name": "Benim projem"})

    # Kullanıcı verisi varken otomatik demo yüklenmez
    create_app({"TESTING": True, "DATABASE": path, "SEED_DEMO_DATA": True})
    assert [p["name"] for p in user.get("/api/projects").get_json()] == ["Benim projem"]

    # Açıkça istenirse (python seed.py) mevcut veriler korunarak eklenir
    from taskmanager import demo_data

    with app.app_context():
        demo_data.seed()
    assert [p["name"] for p in user.get("/api/projects").get_json()] == ["Benim projem"]
    conn = sqlite3.connect(path)
    assert conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0] == 4
    assert conn.execute("SELECT role FROM people WHERE email = 'ben@example.com'").fetchone()[0] == "admin"
    conn.close()
