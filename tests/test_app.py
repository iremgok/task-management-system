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
    assert "error" in res.get_json()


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


# ------------------------------------------------------- Diğer iş kuralları
def test_db_check_rejects_invalid_effort(app, setup):
    conn = sqlite3.connect(app.config["DATABASE"])
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO tasks (project_id, title, priority, status, effort_points) VALUES (?, 'x', 'Orta', 'Yapılacak', 4)",
            (setup["pid"],),
        )
    conn.close()


def test_db_unique_membership_constraint(app, setup):
    conn = sqlite3.connect(app.config["DATABASE"])
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO project_members (project_id, person_id) VALUES (?, ?)", (setup["pid"], setup["ayse"]))
    conn.close()


def test_new_task_starts_as_todo(client, setup):
    res = make_task(client, setup["pid"], status="Tamamlandı")
    assert res.get_json()["status"] == "Yapılacak"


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


def test_person_requires_name_and_email(client):
    assert client.post("/api/people", json={"name": " ", "email": "a@b.com"}).status_code == 400
    assert client.post("/api/people", json={"name": "Ali", "email": ""}).status_code == 400
    assert client.post("/api/people", json={"name": "Ali", "email": "gecersiz"}).status_code == 400


def test_email_unique_case_insensitive(client):
    assert client.post("/api/people", json={"name": "Ali", "email": "ali@example.com"}).status_code == 201
    res = client.post("/api/people", json={"name": "Ali 2", "email": "  ALI@example.com "})
    assert res.status_code == 409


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


def test_unknown_project_returns_404(client):
    assert client.get("/api/projects/999/tasks").status_code == 404
    assert make_task(client, 999).status_code == 404
    assert client.post("/api/projects/999/members", json={"person_id": 1}).status_code == 404


def test_invalid_json_body(client):
    res = client.post("/api/projects", data="not json", content_type="application/json")
    assert res.status_code == 400


def test_index_page_served(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "Görev Panosu" in res.get_data(as_text=True)
