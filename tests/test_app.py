"""Tasarım belgesindeki test senaryoları ve iş kuralları."""

import sqlite3

import pytest


def make_task(client, pid, **overrides):
    body = {"title": "Görev", "priority": "Orta", "effort_points": 3, "assigned_person_id": None}
    body.update(overrides)
    return client.post(f"/api/projects/{pid}/tasks", json=body)


def workload_of(client, pid, person_id):
    data = client.get(f"/api/projects/{pid}/tasks").get_json()
    return next(m["open_points"] for m in data["workload"]["members"] if m["person_id"] == person_id)


# ------------------------------------------------- Belge §9 test senaryoları
def test_assign_task_to_member_succeeds(client, setup):
    res = make_task(client, setup["pid"], assigned_person_id=setup["ayse"])
    assert res.status_code == 201
    assert res.get_json()["assigned_person_id"] == setup["ayse"]


def test_assign_task_to_non_member_fails(client, setup):
    res = make_task(client, setup["pid"], assigned_person_id=setup["zeynep"])
    assert res.status_code == 400
    assert res.get_json()["field"] == "assigned_person_id"


def test_unassigned_task_keeps_null(client, setup):
    res = make_task(client, setup["pid"])
    assert res.status_code == 201
    assert res.get_json()["assigned_person_id"] is None


def test_duplicate_membership_fails(client, setup):
    res = client.post(f"/api/projects/{setup['pid']}/members", json={"person_id": setup["mehmet"]})
    assert res.status_code == 409
    assert "error" in res.get_json()


def test_effort_points_4_fails(client, setup):
    res = make_task(client, setup["pid"], effort_points=4)
    assert res.status_code == 400


def test_open_workload_excludes_done(client, setup):
    pid, ayse = setup["pid"], setup["ayse"]
    make_task(client, pid, effort_points=3, assigned_person_id=ayse)
    t5 = make_task(client, pid, effort_points=5, assigned_person_id=ayse).get_json()
    t8 = make_task(client, pid, effort_points=8, assigned_person_id=ayse).get_json()
    client.put(f"/api/tasks/{t5['id']}/status", json={"status": "Devam Ediyor"})
    client.put(f"/api/tasks/{t8['id']}/status", json={"status": "Tamamlandı"})
    assert workload_of(client, pid, ayse) == 8

    # Ayşe'nin 5 puanlık görevi tamamlanıyor -> açık iş yükü 3'e düşer
    res = client.put(f"/api/tasks/{t5['id']}/status", json={"status": "Tamamlandı"})
    assert res.status_code == 200
    assert res.get_json()["status"] == "Tamamlandı"
    assert workload_of(client, pid, ayse) == 3


# ------------------------------------------------------- Veritabanı kısıtları
def test_db_check_rejects_invalid_effort(app, setup):
    conn = sqlite3.connect(app.config["DATABASE"])
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO tasks (project_id, title, priority, status, effort_points) VALUES (?, 'x', 'Orta', 'Yapılacak', 4)",
            (setup["pid"],),
        )
    conn.close()


def test_db_check_rejects_invalid_tag_and_date(app, setup):
    conn = sqlite3.connect(app.config["DATABASE"])
    base = "INSERT INTO tasks (project_id, title, priority, effort_points, tag, due_date) VALUES (?, 'x', 'Orta', 3, ?, ?)"
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(base, (setup["pid"], "CHORE", None))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(base, (setup["pid"], "BUG", "31.12.2026"))
    conn.close()


def test_db_unique_membership_constraint(app, setup):
    conn = sqlite3.connect(app.config["DATABASE"])
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO project_members (project_id, person_id) VALUES (?, ?)", (setup["pid"], setup["ayse"]))
    conn.close()


# ------------------------------------------------------------------ Görevler
def test_new_task_starts_as_todo(client, setup):
    res = make_task(client, setup["pid"], status="Tamamlandı")
    assert res.get_json()["status"] == "Yapılacak"


def test_task_with_all_fields(client, setup):
    res = make_task(
        client, setup["pid"], title="  Ödeme sayfası  ", description=" Açıklama ", note=" Not ",
        tag="BUG", due_date="2030-05-17", assigned_person_id=setup["ayse"], effort_points=8, priority="Yüksek",
    )
    assert res.status_code == 201
    task = res.get_json()
    assert task["title"] == "Ödeme sayfası"
    assert (task["description"], task["note"], task["tag"], task["due_date"]) == ("Açıklama", "Not", "BUG", "2030-05-17")
    assert task["assigned_person_name"] == "Ayşe"


def test_task_defaults(client, setup):
    task = make_task(client, setup["pid"]).get_json()
    assert task["tag"] == "FEATURE" and task["due_date"] is None and task["note"] == ""


@pytest.mark.parametrize("tag", ["FEATURE", "FIX", "BUG", "IMPROVEMENT", "RESEARCH", "DOCUMENTATION"])
def test_valid_tags(client, setup, tag):
    assert make_task(client, setup["pid"], tag=tag).status_code == 201


@pytest.mark.parametrize("tag", ["feature", "CHORE", "", 1])
def test_invalid_tags(client, setup, tag):
    res = make_task(client, setup["pid"], tag=tag)
    assert res.status_code == 400 and res.get_json()["field"] == "tag"


@pytest.mark.parametrize("due", ["2026-02-30", "17.05.2030", "abc", "2030-5-7", 20300517])
def test_invalid_due_dates(client, setup, due):
    res = make_task(client, setup["pid"], due_date=due)
    assert res.status_code == 400 and res.get_json()["field"] == "due_date"


def test_description_and_note_limits(client, setup):
    assert make_task(client, setup["pid"], description="x" * 2001).status_code == 400
    assert make_task(client, setup["pid"], note="x" * 1001).status_code == 400


@pytest.mark.parametrize("name, ok", [("  A  ", True), ("   ", False), ("", False), ("x" * 100, True), ("x" * 101, False), (" " + "x" * 100 + " ", True)])
def test_project_name_trim_and_length(client, name, ok):
    res = client.post("/api/projects", json={"name": name})
    assert res.status_code == (201 if ok else 400)
    if ok:
        assert res.get_json()["name"] == name.strip()


@pytest.mark.parametrize("title, ok", [("x" * 150, True), ("x" * 151, False), ("  ", False), ("  Başlık  ", True)])
def test_task_title_trim_and_length(client, setup, title, ok):
    res = make_task(client, setup["pid"], title=title)
    assert res.status_code == (201 if ok else 400)
    if ok:
        assert res.get_json()["title"] == title.strip()


def test_priority_must_be_valid(client, setup):
    assert make_task(client, setup["pid"], priority="Acil").status_code == 400
    for p in ("Düşük", "Orta", "Yüksek"):
        assert make_task(client, setup["pid"], priority=p).status_code == 201


@pytest.mark.parametrize("points", [1, 2, 3, 5, 8, 13])
def test_valid_effort_points(client, setup, points):
    assert make_task(client, setup["pid"], effort_points=points).status_code == 201


@pytest.mark.parametrize("points", [0, 4, 21, -1, None, True, "abc", 2.5])
def test_invalid_effort_points(client, setup, points):
    assert make_task(client, setup["pid"], effort_points=points).status_code == 400


def test_update_task_partial(client, setup):
    task = make_task(client, setup["pid"], title="Eski", tag="FIX").get_json()
    res = client.put(f"/api/tasks/{task['id']}", json={"title": "Yeni", "note": "ek not", "due_date": "2031-01-02"})
    assert res.status_code == 200
    updated = res.get_json()
    assert (updated["title"], updated["note"], updated["due_date"], updated["tag"]) == ("Yeni", "ek not", "2031-01-02", "FIX")
    # teslim tarihini kaldırma
    assert client.put(f"/api/tasks/{task['id']}", json={"due_date": None}).get_json()["due_date"] is None


def test_update_task_validates(client, setup):
    task = make_task(client, setup["pid"]).get_json()
    url = f"/api/tasks/{task['id']}"
    assert client.put(url, json={"title": "  "}).status_code == 400
    assert client.put(url, json={"effort_points": 4}).status_code == 400
    assert client.put(url, json={"assigned_person_id": setup["zeynep"]}).status_code == 400
    assert client.put(url, json={"status": "Bitti"}).status_code == 400
    assert client.put(url, json={"status": "Devam Ediyor"}).get_json()["status"] == "Devam Ediyor"


def test_delete_task_and_numbers_not_reused(client, setup):
    pid = setup["pid"]
    first = make_task(client, pid).get_json()["id"]
    second = make_task(client, pid).get_json()["id"]
    assert first == 1 and second == 2
    assert client.delete(f"/api/tasks/{second}").status_code == 200
    assert client.delete(f"/api/tasks/{second}").status_code == 404
    third = make_task(client, pid).get_json()["id"]
    assert third == 3  # silinen #2 tekrar kullanılmaz


def test_invalid_status_rejected(client, setup):
    task = make_task(client, setup["pid"]).get_json()
    assert client.put(f"/api/tasks/{task['id']}/status", json={"status": "Bitti"}).status_code == 400
    assert client.put("/api/tasks/9999/status", json={"status": "Tamamlandı"}).status_code == 404


def test_reassign_only_to_members(client, setup):
    task = make_task(client, setup["pid"]).get_json()
    url = f"/api/tasks/{task['id']}/assignee"
    assert client.put(url, json={"assigned_person_id": setup["zeynep"]}).status_code == 400
    res = client.put(url, json={"assigned_person_id": setup["mehmet"]})
    assert res.status_code == 200 and res.get_json()["assigned_person_id"] == setup["mehmet"]
    res = client.put(url, json={"assigned_person_id": None})
    assert res.status_code == 200 and res.get_json()["assigned_person_id"] is None


# ------------------------------------------------------------------- Kişiler
def test_person_requires_name_and_email(client):
    assert client.post("/api/people", json={"name": " ", "email": "a@b.com"}).status_code == 400
    assert client.post("/api/people", json={"name": "Ali", "email": ""}).status_code == 400
    assert client.post("/api/people", json={"name": "Ali", "email": "gecersiz"}).status_code == 400


def test_email_unique_is_case_sensitive(client):
    assert client.post("/api/people", json={"name": "Ali", "email": "ali@x.com"}).status_code == 201
    res = client.post("/api/people", json={"name": "Ali 2", "email": "Ali@x.com"})
    assert res.status_code == 201
    assert res.get_json()["email"] == "Ali@x.com"  # harf büyüklüğü korunur
    dup = client.post("/api/people", json={"name": "Ali 3", "email": "  ali@x.com "})
    assert dup.status_code == 409 and dup.get_json()["field"] == "email"


@pytest.mark.parametrize("phone, ok", [
    ("+90 532 123 45 67", True), ("0532 123 45 67", True), ("(0212) 555-12-34", True), ("", True), (None, True),
    ("12345", False), ("0532-abc-4567", False), ("+90 532 123 45 67 89 01 23", False),
])
def test_phone_validation(client, phone, ok):
    res = client.post("/api/people", json={"name": "Kişi", "email": f"k{abs(hash(str(phone)))}@x.com", "phone": phone})
    assert res.status_code == (201 if ok else 400)


def test_update_person(client, setup):
    url = f"/api/people/{setup['ayse']}"
    res = client.put(url, json={"name": "Ayşe Y.", "email": "AYSE@example.com", "phone": "+90 532 000 00 00"})
    assert res.status_code == 200
    assert res.get_json() == {"id": setup["ayse"], "name": "Ayşe Y.", "email": "AYSE@example.com", "phone": "+90 532 000 00 00"}
    # başka kişinin e-postası birebir aynı yazılırsa reddedilir
    assert client.put(url, json={"email": "mehmet@example.com"}).status_code == 409
    assert client.put(url, json={"email": "kotu"}).status_code == 400
    assert client.put("/api/people/999", json={"name": "x"}).status_code == 404


def test_delete_person_unassigns_tasks(client, setup):
    pid = setup["pid"]
    task = make_task(client, pid, assigned_person_id=setup["ayse"]).get_json()
    res = client.delete(f"/api/people/{setup['ayse']}")
    assert res.status_code == 200 and res.get_json()["unassigned_tasks"] == 1
    assert client.get(f"/api/projects/{pid}/tasks").get_json()["tasks"][0]["assigned_person_id"] is None
    assert all(m["id"] != setup["ayse"] for m in client.get(f"/api/projects/{pid}/members").get_json())
    assert task["id"] == 1


def test_remove_member_unassigns_project_tasks(client, setup):
    pid = setup["pid"]
    make_task(client, pid, assigned_person_id=setup["mehmet"])
    res = client.delete(f"/api/projects/{pid}/members/{setup['mehmet']}")
    assert res.status_code == 200 and res.get_json()["unassigned_tasks"] == 1
    assert client.delete(f"/api/projects/{pid}/members/{setup['mehmet']}").status_code == 404
    # kişi sistemde kalır
    assert any(p["id"] == setup["mehmet"] for p in client.get("/api/people").get_json())


# ------------------------------------------------------------------ Projeler
def test_update_project(client, setup):
    url = f"/api/projects/{setup['pid']}"
    assert client.put(url, json={"name": "  Yeni Ad "}).get_json()["name"] == "Yeni Ad"
    assert client.put(url, json={"name": " "}).status_code == 400
    assert client.put("/api/projects/999", json={"name": "x"}).status_code == 404


def test_delete_project_cascades(client, app, setup):
    pid = setup["pid"]
    make_task(client, pid, assigned_person_id=setup["ayse"])
    make_task(client, pid)
    res = client.delete(f"/api/projects/{pid}")
    assert res.status_code == 200
    assert res.get_json()["deleted_tasks"] == 2 and res.get_json()["deleted_members"] == 2
    assert client.get(f"/api/projects/{pid}/tasks").status_code == 404
    conn = sqlite3.connect(app.config["DATABASE"])
    assert conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM project_members").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM people").fetchone()[0] == 3  # kişiler silinmez
    conn.close()


# ------------------------------------------------------- İstatistik / iş yükü
def test_dashboard_stats_are_counts(client, setup):
    pid = setup["pid"]
    a = make_task(client, pid, effort_points=5, assigned_person_id=setup["ayse"]).get_json()
    b = make_task(client, pid, effort_points=8).get_json()
    c = make_task(client, pid, effort_points=13).get_json()
    make_task(client, pid, effort_points=2)
    client.put(f"/api/tasks/{a['id']}/status", json={"status": "Devam Ediyor"})
    client.put(f"/api/tasks/{b['id']}/status", json={"status": "Tamamlandı"})
    client.put(f"/api/tasks/{c['id']}/status", json={"status": "Devam Ediyor"})
    stats = client.get(f"/api/projects/{pid}/tasks").get_json()["stats"]
    assert stats["open_count"] == 3
    assert stats["in_progress_count"] == 2
    assert stats["done_count"] == 1
    assert stats["unassigned_open_count"] == 2  # c (devam) + 2 puanlık (yapılacak); b tamamlandı


def _force_due_date(app, task_id, due):
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.execute("UPDATE tasks SET due_date = ? WHERE id = ?", (due, task_id))
    conn.commit()
    conn.close()


def test_past_due_date_rules(client, app, setup):
    from datetime import date, timedelta

    yesterday = (date.today() - timedelta(days=1)).isoformat()
    res = make_task(client, setup["pid"], due_date=yesterday)
    assert res.status_code == 400 and res.get_json()["field"] == "due_date"
    assert make_task(client, setup["pid"], due_date=date.today().isoformat()).status_code == 201

    task = make_task(client, setup["pid"]).get_json()
    assert client.put(f"/api/tasks/{task['id']}", json={"due_date": yesterday}).status_code == 400
    # zaten gecikmiş bir görevin diğer alanları, tarihi değiştirmeden güncellenebilir
    _force_due_date(app, task["id"], yesterday)
    assert client.put(f"/api/tasks/{task['id']}", json={"title": "Yeni başlık"}).status_code == 200


def test_member_stats(client, app, setup):
    from datetime import date, timedelta

    pid, ayse = setup["pid"], setup["ayse"]
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    t1 = make_task(client, pid, effort_points=3, assigned_person_id=ayse).get_json()                     # geciken
    t2 = make_task(client, pid, effort_points=5, assigned_person_id=ayse, due_date=tomorrow).get_json()  # devam
    t3 = make_task(client, pid, effort_points=8, assigned_person_id=ayse).get_json()                     # tamamlandı
    make_task(client, pid, effort_points=13, assigned_person_id=setup["mehmet"])
    _force_due_date(app, t1["id"], yesterday)
    _force_due_date(app, t3["id"], yesterday)
    client.put(f"/api/tasks/{t2['id']}/status", json={"status": "Devam Ediyor"})
    client.put(f"/api/tasks/{t3['id']}/status", json={"status": "Tamamlandı"})

    members = client.get(f"/api/projects/{pid}/tasks").get_json()["members"]
    stats = next(m for m in members if m["id"] == ayse)
    assert stats["total_tasks"] == 3
    assert stats["total_points"] == 16
    assert stats["earned_points"] == 8      # yalnızca tamamlanan görevin puanı
    assert stats["done_count"] == 1
    assert stats["in_progress_count"] == 1
    assert stats["overdue_count"] == 1      # tamamlanan gecikmiş görev sayılmaz
    assert stats["open_points"] == 8


def test_unassigned_workload_metric(client, setup):
    pid = setup["pid"]
    make_task(client, pid, effort_points=5)
    done = make_task(client, pid, effort_points=13).get_json()
    client.put(f"/api/tasks/{done['id']}/status", json={"status": "Tamamlandı"})
    make_task(client, pid, effort_points=2, assigned_person_id=setup["ayse"])
    w = client.get(f"/api/projects/{pid}/tasks").get_json()["workload"]
    assert w["unassigned_open_points"] == 5
    assert w["total_open_points"] == 7


def test_workload_is_per_project(client, setup):
    other = client.post("/api/projects", json={"name": "Diğer"}).get_json()["id"]
    client.post(f"/api/projects/{other}/members", json={"person_id": setup["ayse"]})
    make_task(client, other, effort_points=13, assigned_person_id=setup["ayse"])
    make_task(client, setup["pid"], effort_points=2, assigned_person_id=setup["ayse"])
    assert workload_of(client, setup["pid"], setup["ayse"]) == 2
    assert workload_of(client, other, setup["ayse"]) == 13


# --------------------------------------------------------------- Genel / API
def test_unknown_project_returns_404(client):
    assert client.get("/api/projects/999/tasks").status_code == 404
    assert make_task(client, 999).status_code == 404
    assert client.post("/api/projects/999/members", json={"person_id": 1}).status_code == 404
    assert client.delete("/api/projects/999").status_code == 404


def test_invalid_json_body(client):
    res = client.post("/api/projects", data="not json", content_type="application/json")
    assert res.status_code == 400


def test_index_page_and_modules_served(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "Görev Panosu" in res.get_data(as_text=True)
    js = client.get("/static/js/app.js")
    assert js.status_code == 200 and "javascript" in js.content_type
