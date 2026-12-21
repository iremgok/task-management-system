"""Sürüm 5: puan 0, 'Diğer' etiketi, alt görev ataması/puanı, görevle birlikte alt görev oluşturma,
varsayılan sütunları silme, takvim notları, not sayfaları, dil/tema tercihleri, toplu pasif silme, v4->v5 geçişi."""

import sqlite3

import pytest

from helpers import PASSWORD, login
from taskmanager import create_app


def _task(client, pid, **kw):
    body = {"title": "Görev", "priority": "Orta", "effort_points": 5}
    body.update(kw)
    return client.post(f"/api/projects/{pid}/tasks", json=body)


def test_zero_points_rejected_and_other_tag(app, client, setup):
    pid = setup["pid"]
    # İş yükü puanı yalnızca 1, 2, 3, 5, 8, 13 (tasarım belgesi): 0 sunucuda ve veritabanında reddedilir
    assert _task(client, pid, effort_points=0).get_json()["field"] == "effort_points"
    conn = sqlite3.connect(app.config["DATABASE"])
    try:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO tasks (project_id, task_number, title, priority, effort_points) "
                         "VALUES (?, 999, 'x', 'Orta', 0)", (pid,))
    finally:
        conn.close()
    t = _task(client, pid, effort_points=1, tag="OTHER", custom_tag="  Toplantı notu  ").get_json()
    assert (t["effort_points"], t["tag"], t["custom_tag"]) == (1, "OTHER", "Toplantı notu")
    assert _task(client, pid, tag="OTHER").get_json()["field"] == "custom_tag"           # metin zorunlu
    assert _task(client, pid, tag="OTHER", custom_tag="x" * 31).get_json()["field"] == "custom_tag"
    # diğer etiketlerde custom_tag yok sayılır
    assert _task(client, pid, tag="BUG", custom_tag="abc").get_json()["custom_tag"] is None
    # etiket değişince serbest metin temizlenir
    assert client.put(f"/api/tasks/{t['id']}", json={"tag": "FIX"}).get_json()["custom_tag"] is None


def test_subtasks_with_assignee_and_lower_points(app, client, setup):
    pid = setup["pid"]
    task = _task(client, pid, effort_points=5).get_json()
    url = f"/api/tasks/{task['id']}/subtasks"
    s = client.post(url, json={"title": "Parça", "assigned_person_id": setup["mehmet"], "effort_points": 3}).get_json()
    assert (s["assigned_person_name"], s["effort_points"]) == ("Mehmet", 3)
    assert client.post(url, json={"title": "Eşit", "effort_points": 5}).get_json()["field"] == "effort_points"
    assert client.post(url, json={"title": "Fazla", "effort_points": 8}).get_json()["field"] == "effort_points"
    assert client.post(url, json={"title": "Geçersiz", "effort_points": 4}).get_json()["field"] == "effort_points"
    assert client.post(url, json={"title": "Dışarıdan", "assigned_person_id": setup["zeynep"]}).get_json()["field"] == "assigned_person_id"
    # kısmi güncelleme: yalnızca gönderilen alan değişir
    s2 = client.put(f"/api/subtasks/{s['id']}", json={"is_done": True}).get_json()
    assert (s2["is_done"], s2["assigned_person_id"], s2["effort_points"]) == (1, setup["mehmet"], 3)
    s3 = client.put(f"/api/subtasks/{s['id']}", json={"assigned_person_id": None, "effort_points": 0}).get_json()
    assert (s3["assigned_person_id"], s3["effort_points"]) == (None, 0)


def test_create_task_with_subtasks(client, setup):
    pid = setup["pid"]
    res = _task(client, pid, effort_points=8, subtasks=[
        {"title": "Tasarım", "assigned_person_id": setup["mehmet"], "effort_points": 5},
        {"title": "Test"},
    ])
    assert res.status_code == 201
    task = res.get_json()
    assert (task["subtask_total"], task["subtask_done"]) == (2, 0)
    subs = client.get(f"/api/tasks/{task['id']}/subtasks").get_json()
    assert [(s["title"], s["effort_points"]) for s in subs] == [("Tasarım", 5), ("Test", 0)]
    # Alt görevlerden biri hatalıysa görev de oluşturulmaz
    before = len(client.get(f"/api/projects/{pid}/tasks").get_json()["tasks"])
    bad = _task(client, pid, effort_points=3, subtasks=[{"title": "Büyük", "effort_points": 5}])
    assert bad.status_code == 400 and bad.get_json()["field"] == "effort_points"
    assert len(client.get(f"/api/projects/{pid}/tasks").get_json()["tasks"]) == before


def test_default_columns_can_be_deleted(client, setup):
    pid = setup["pid"]
    cols = {c["status"]: c for c in client.get(f"/api/projects/{pid}/tasks").get_json()["columns"]}
    t = _task(client, pid).get_json()
    # Yapılacak sütunu silinir; görev hedef olarak seçilen Devam Ediyor sütununa geçer
    res = client.delete(f"/api/columns/{cols['Yapılacak']['id']}?target={cols['Devam Ediyor']['id']}")
    assert res.status_code == 200 and res.get_json()["moved_tasks"] == 1
    moved = next(x for x in client.get(f"/api/projects/{pid}/tasks").get_json()["tasks"] if x["id"] == t["id"])
    assert (moved["status"], moved["column_id"]) == ("Devam Ediyor", cols["Devam Ediyor"]["id"])
    # Yapılacak sütunu yokken yeni görev panonun ilk sütununda başlar
    new = _task(client, pid).get_json()
    assert (new["status"], new["column_id"]) == ("Devam Ediyor", cols["Devam Ediyor"]["id"])
    # Durumu olmayan sütuna geçiş anlaşılır hata verir
    assert client.put(f"/api/tasks/{new['id']}/status", json={"status": "Yapılacak"}).get_json()["field"] == "status"
    # Aynı durumda özel sütun varsa varsayılan silinince o varsayılan olur
    custom = client.post(f"/api/projects/{pid}/columns", json={"name": "Kontrol", "status": "Tamamlandı"}).get_json()
    client.delete(f"/api/columns/{cols['Tamamlandı']['id']}")
    after = {c["id"]: c for c in client.get(f"/api/projects/{pid}/tasks").get_json()["columns"]}
    assert after[custom["id"]]["is_default"] == 1
    assert client.put(f"/api/tasks/{new['id']}/status", json={"status": "Tamamlandı"}).get_json()["column_id"] == custom["id"]
    # Son sütun silinemez
    client.delete(f"/api/columns/{custom['id']}")
    last = client.get(f"/api/projects/{pid}/tasks").get_json()["columns"]
    assert len(last) == 1
    assert client.delete(f"/api/columns/{last[0]['id']}").status_code == 400


def test_calendar_notes(client):
    n = client.post("/api/notes", json={"title": "Sunum", "note_date": "2026-12-05"}).get_json()
    assert n["note_date"] == "2026-12-05"
    assert client.post("/api/notes", json={"title": "x", "note_date": "05.12.2026"}).get_json()["field"] == "note_date"
    assert client.put(f"/api/notes/{n['id']}", json={"note_date": None}).get_json()["note_date"] is None


def test_note_pages(app, client, setup):
    default = client.get("/api/note-pages/default").get_json()
    assert default["is_default"] == 1
    assert client.get("/api/note-pages/default").get_json()["id"] == default["id"]  # kişi başına bir tane
    client.put(f"/api/note-pages/{default['id']}", json={"content": "• madde 1\n• madde 2"})
    assert client.get(f"/api/note-pages/{default['id']}").get_json()["content"] == "• madde 1\n• madde 2"
    assert client.delete(f"/api/note-pages/{default['id']}").status_code == 400
    page = client.post("/api/note-pages", json={}).get_json()
    assert page["title"] == "Yeni Not"
    assert client.put(f"/api/note-pages/{page['id']}", json={"title": " "}).status_code == 400
    assert client.put(f"/api/note-pages/{page['id']}", json={"content": "x" * 20001}).status_code == 400
    assert [p["title"] for p in client.get("/api/note-pages").get_json()] == ["Yeni Not"]  # varsayılan listede yok
    mehmet = login(app, "mehmet@example.com")
    assert mehmet.get(f"/api/note-pages/{page['id']}").status_code == 404
    assert client.delete(f"/api/note-pages/{page['id']}").status_code == 200


def test_preferences(client):
    me = client.get("/api/auth/me").get_json()
    assert (me["language"], me["theme"]) == ("tr", "light")
    res = client.put("/api/me/preferences", json={"language": "en", "theme": "dark"}).get_json()
    assert (res["language"], res["theme"]) == ("en", "dark")
    assert client.get("/api/auth/me").get_json()["theme"] == "dark"
    assert client.put("/api/me/preferences", json={"language": "de"}).get_json()["field"] == "language"


def test_bulk_deactivate(app, client, setup):
    assert client.post("/api/people/deactivate", json={"person_ids": [setup["ayse"]]}).status_code == 400
    assert client.post("/api/people/deactivate", json={"person_ids": []}).status_code == 400
    res = client.post("/api/people/deactivate", json={"person_ids": [setup["mehmet"], setup["zeynep"]]})
    assert res.status_code == 200 and sorted(res.get_json()["deactivated"]) == sorted([setup["mehmet"], setup["zeynep"]])
    assert [p["name"] for p in client.get("/api/people").get_json()] == ["Ayşe"]
    mehmet_client = None
    with pytest.raises(AssertionError):
        mehmet_client = login(app, "mehmet@example.com")
    assert mehmet_client is None


def test_v4_database_is_migrated_to_v5(tmp_path):
    """v4 şemasındaki veritabanı: tasks tablosu verileri korunarak yeniden kurulur."""
    from taskmanager import database

    path = tmp_path / "v4.sqlite3"
    app = create_app({"TESTING": True, "DATABASE": str(path)})
    c = app.test_client()
    c.environ_base["HTTP_X_REQUESTED_WITH"] = "fetch"
    c.post("/api/auth/register", json={"name": "A", "email": "a@x.com", "password": PASSWORD})
    pid = c.post("/api/projects", json={"name": "P"}).get_json()["id"]
    task = c.post(f"/api/projects/{pid}/tasks", json={"title": "Eski", "priority": "Orta", "effort_points": 3}).get_json()
    c.post(f"/api/tasks/{task['id']}/subtasks", json={"title": "Alt"})
    # v4'e geri götür: v5 sütunlarını kaldır, eski CHECK'li tasks tablosunu kur
    conn = sqlite3.connect(path)
    conn.executescript("""
        PRAGMA foreign_keys = OFF;
        CREATE TABLE tasks_old AS SELECT id, project_id, title, priority, status, effort_points, assigned_person_id,
            description, note, tag, due_date, task_number, lead_person_id, column_id, completed_at FROM tasks;
        DROP TABLE tasks;
        ALTER TABLE tasks_old RENAME TO tasks;
        ALTER TABLE subtasks DROP COLUMN assigned_person_id;
        ALTER TABLE subtasks DROP COLUMN effort_points;
        ALTER TABLE notes DROP COLUMN note_date;
        ALTER TABLE people DROP COLUMN language;
        ALTER TABLE people DROP COLUMN theme;
        DROP TABLE note_pages;
        PRAGMA user_version = 4;
    """)
    conn.close()

    app = create_app({"TESTING": True, "DATABASE": str(path)})
    conn = database.connect(str(path))
    assert conn.execute("PRAGMA user_version").fetchone()[0] == database.SCHEMA_VERSION == 6
    assert conn.execute("SELECT title, task_number, effort_points FROM tasks").fetchall()[0][:] == ("Eski", 1, 3)
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    assert conn.execute("SELECT effort_points FROM subtasks").fetchone()[0] == 0
    conn.close()
    c = login(app, "a@x.com")
    assert _task(c, pid, effort_points=1, tag="OTHER", custom_tag="Yeni").status_code == 201
    assert c.get("/api/note-pages/default").status_code == 200


def test_v5_database_is_migrated_to_v6(tmp_path):
    """v5'te 0 puan geçerliydi; v6'da tasks yeniden kurulur, 0 puanlı görev 1 olur, diğer veriler korunur."""
    from taskmanager import database

    path = tmp_path / "v5.sqlite3"
    app = create_app({"TESTING": True, "DATABASE": str(path)})
    c = app.test_client()
    c.environ_base["HTTP_X_REQUESTED_WITH"] = "fetch"
    c.post("/api/auth/register", json={"name": "A", "email": "a@x.com", "password": PASSWORD})
    pid = c.post("/api/projects", json={"name": "P"}).get_json()["id"]
    task = c.post(f"/api/projects/{pid}/tasks", json={"title": "Sıfır", "priority": "Orta", "effort_points": 3}).get_json()
    c.post(f"/api/tasks/{task['id']}/subtasks", json={"title": "Alt"})
    # v5'e geri götür: 0'a izin veren eski tasks tablosu
    conn = database.connect(str(path))
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute("BEGIN")
    database._rebuild_tasks(conn, database.TASKS_V5_DDL, "tasks_v5")
    conn.execute("UPDATE tasks SET effort_points = 0")
    conn.execute("COMMIT")
    conn.execute("PRAGMA user_version = 5")
    conn.close()

    app = create_app({"TESTING": True, "DATABASE": str(path)})
    conn = sqlite3.connect(path)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 6
        assert conn.execute("SELECT title, task_number, effort_points FROM tasks").fetchall() == [("Sıfır", 1, 1)]
        assert conn.execute("SELECT COUNT(*) FROM subtasks").fetchone()[0] == 1
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        conn.close()
    c = login(app, "a@x.com")
    assert _task(c, pid, effort_points=0).status_code == 400
