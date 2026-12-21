"""İş kuralları, yetkilendirme ve API davranışı."""

import sqlite3
from datetime import date, timedelta

import pytest

from helpers import PASSWORD, login, make_client


def make_task(client, pid, **overrides):
    body = {"title": "Görev", "priority": "Orta", "effort_points": 3, "assigned_person_id": None}
    body.update(overrides)
    return client.post(f"/api/projects/{pid}/tasks", json=body)


def board(client, pid):
    return client.get(f"/api/projects/{pid}/tasks").get_json()


def workload_of(client, pid, person_id):
    return next(m["open_points"] for m in board(client, pid)["workload"]["members"] if m["person_id"] == person_id)


def _sql(app, query, params=()):
    conn = sqlite3.connect(app.config["DATABASE"])
    try:
        conn.execute(query, params)
        conn.commit()
    finally:
        conn.close()


# ======================================================================
# Giriş, kayıt, oturum
# ======================================================================
def test_api_requires_login(anon):
    assert anon.get("/api/projects").status_code == 401
    assert anon.get("/api/people").status_code == 401
    assert anon.get("/api/auth/me").status_code == 401


def test_pages_redirect_to_login(anon, client):
    res = anon.get("/")
    assert res.status_code == 302 and res.headers["Location"].endswith("/login")
    assert "TaskFlow" in anon.get("/login").get_data(as_text=True)
    page = client.get("/")
    assert page.status_code == 200 and "TaskFlow" in page.get_data(as_text=True)
    assert client.get("/login").status_code == 302  # giriş yapmışsa panoya yönlenir


def test_register_first_user_is_admin_then_members(app, client):
    other = make_client(app)
    res = other.post("/api/auth/register", json={"name": "Can", "email": "can@example.com", "phone": "+90 532 111 22 33", "password": "Parola123"})
    assert res.status_code == 201
    user = res.get_json()
    assert user["role"] == "member" and user["phone"] == "+90 532 111 22 33"
    assert "password_hash" not in user
    assert other.get("/api/auth/me").get_json()["email"] == "can@example.com"  # kayıt sonrası oturum açık


@pytest.mark.parametrize("password", ["kisa1", "sadeceharf", "12345678", ""])
def test_register_password_policy(anon, password):
    res = anon.post("/api/auth/register", json={"name": "X", "email": "x@example.com", "password": password})
    assert res.status_code == 400 and res.get_json()["field"] == "password"


def test_login_logout_and_errors(app, client):
    anon = make_client(app)
    bad = anon.post("/api/auth/login", json={"email": "ayse@example.com", "password": "Yanlis123"})
    assert bad.status_code == 401 and bad.get_json()["error"] == "E-posta veya şifre hatalı."
    unknown = anon.post("/api/auth/login", json={"email": "yok@example.com", "password": "Yanlis123"})
    assert unknown.status_code == 401 and unknown.get_json()["error"] == bad.get_json()["error"]
    # e-posta harfe duyarlı: farklı yazım başka bir hesap demektir
    assert anon.post("/api/auth/login", json={"email": "AYSE@example.com", "password": PASSWORD}).status_code == 401

    ok = anon.post("/api/auth/login", json={"email": "ayse@example.com", "password": PASSWORD})
    assert ok.status_code == 200 and ok.get_json()["name"] == "Ayşe"
    assert anon.get("/api/projects").status_code == 200
    assert anon.post("/api/auth/logout").status_code == 200
    assert anon.get("/api/projects").status_code == 401


def test_login_throttling(app, client):
    anon = make_client(app)
    for _ in range(5):
        anon.post("/api/auth/login", json={"email": "ayse@example.com", "password": "Yanlis123"})
    locked = anon.post("/api/auth/login", json={"email": "ayse@example.com", "password": PASSWORD})
    assert locked.status_code == 429


def test_password_is_hashed(app, client):
    conn = sqlite3.connect(app.config["DATABASE"])
    stored = conn.execute("SELECT password_hash FROM people WHERE email = 'ayse@example.com'").fetchone()[0]
    conn.close()
    assert PASSWORD not in stored and stored.startswith("scrypt:")


def test_csrf_header_required(app, client):
    raw = app.test_client()
    raw.post("/api/auth/login", json={"email": "ayse@example.com", "password": PASSWORD},
             headers={"X-Requested-With": "fetch"})
    res = raw.post("/api/projects", json={"name": "CSRF"})
    assert res.status_code == 403


def test_person_without_account_cannot_login(app, client, setup):
    _sql(app, "INSERT INTO people (name, email) VALUES ('Eski', 'eski@example.com')")
    res = make_client(app).post("/api/auth/login", json={"email": "eski@example.com", "password": "Herhangi123"})
    assert res.status_code == 401


# ======================================================================
# Hesabım
# ======================================================================
def test_update_my_profile(client):
    res = client.put("/api/me", json={"name": "  Ayşe Yılmaz ", "phone": "+90 532 000 00 00"})
    assert res.status_code == 200
    assert res.get_json()["name"] == "Ayşe Yılmaz" and res.get_json()["phone"] == "+90 532 000 00 00"
    assert client.put("/api/me", json={"email": "kotu"}).status_code == 400


def test_change_password_invalidates_other_sessions(app, client):
    other_session = login(app, "ayse@example.com")
    wrong = client.put("/api/me/password", json={"current_password": "Yanlis123", "new_password": "YeniSifre9"})
    assert wrong.status_code == 400 and wrong.get_json()["field"] == "current_password"
    weak = client.put("/api/me/password", json={"current_password": PASSWORD, "new_password": "zayif"})
    assert weak.status_code == 400 and weak.get_json()["field"] == "new_password"

    assert client.put("/api/me/password", json={"current_password": PASSWORD, "new_password": "YeniSifre9"}).status_code == 200
    assert client.get("/api/auth/me").status_code == 200          # bu oturum açık kalır
    assert other_session.get("/api/auth/me").status_code == 401   # diğer oturum kapanır
    login(app, "ayse@example.com", "YeniSifre9")


def test_avatar_upload(client):
    import io

    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    res = client.post("/api/me/avatar", data={"avatar": (io.BytesIO(png), "foto.png")}, content_type="multipart/form-data")
    assert res.status_code == 200 and res.get_json()["avatar_version"]
    me = res.get_json()
    img = client.get(f"/api/people/{me['id']}/avatar")
    assert img.status_code == 200 and img.mimetype == "image/png"

    fake = client.post("/api/me/avatar", data={"avatar": (io.BytesIO(b"<svg onload=alert(1)>"), "x.png")}, content_type="multipart/form-data")
    assert fake.status_code == 400
    assert client.delete("/api/me/avatar").get_json()["avatar_version"] is None
    assert client.get(f"/api/people/{me['id']}/avatar").status_code == 404


# ======================================================================
# Kişiler (yönetici) — silme YOK
# ======================================================================
def test_only_admin_can_create_people(app, setup):
    mehmet = login(app, "mehmet@example.com")
    res = mehmet.post("/api/people", json={"name": "X", "email": "x@example.com", "password": PASSWORD})
    assert res.status_code == 403
    assert mehmet.put(f"/api/people/{setup['ayse']}", json={"name": "Hack"}).status_code == 403
    assert mehmet.get("/api/people").status_code == 200  # kişi listesi görüntülenebilir


def test_person_requires_name_email_password(client):
    assert client.post("/api/people", json={"name": " ", "email": "a@b.com", "password": PASSWORD}).status_code == 400
    assert client.post("/api/people", json={"name": "Ali", "email": "", "password": PASSWORD}).status_code == 400
    assert client.post("/api/people", json={"name": "Ali", "email": "gecersiz", "password": PASSWORD}).status_code == 400
    assert client.post("/api/people", json={"name": "Ali", "email": "a@b.com"}).status_code == 400


def test_email_unique_is_case_sensitive(client):
    body = {"name": "Ali", "email": "ali@x.com", "password": PASSWORD}
    assert client.post("/api/people", json=body).status_code == 201
    res = client.post("/api/people", json={**body, "email": "Ali@x.com"})
    assert res.status_code == 201 and res.get_json()["email"] == "Ali@x.com"  # harf büyüklüğü korunur
    dup = client.post("/api/people", json={**body, "email": "  ali@x.com "})
    assert dup.status_code == 409 and dup.get_json()["field"] == "email"
    assert client.post("/api/auth/register", json={**body, "email": "ali@x.com"}).status_code == 409


@pytest.mark.parametrize("phone, ok", [
    ("+90 532 123 45 67", True), ("0532 123 45 67", True), ("(0212) 555-12-34", True), ("", True), (None, True),
    ("12345", False), ("0532-abc-4567", False), ("+90 532 123 45 67 89 01 23", False),
])
def test_phone_validation(client, phone, ok):
    res = client.post("/api/people", json={"name": "Kişi", "email": f"k{abs(hash(str(phone)))}@x.com", "phone": phone, "password": PASSWORD})
    assert res.status_code == (201 if ok else 400)


def test_admin_updates_person_and_sets_password(app, client, setup):
    url = f"/api/people/{setup['mehmet']}"
    res = client.put(url, json={"name": "Mehmet D.", "email": "MEHMET@example.com", "password": "Yepyeni42", "role": "admin"})
    assert res.status_code == 200
    assert (res.get_json()["name"], res.get_json()["email"], res.get_json()["role"]) == ("Mehmet D.", "MEHMET@example.com", "admin")
    login(app, "MEHMET@example.com", "Yepyeni42")
    assert client.put(url, json={"email": "zeynep@example.com"}).status_code == 409
    assert client.put(f"/api/people/{setup['ayse']}", json={"role": "member"}).status_code == 400  # kendi yetkisini kaldıramaz


def test_project_and_person_delete_endpoints_removed(client, setup):
    assert client.delete(f"/api/projects/{setup['pid']}").status_code == 405
    assert client.delete(f"/api/people/{setup['mehmet']}").status_code == 405
    assert client.get(f"/api/projects/{setup['pid']}").status_code == 200
    assert any(p["id"] == setup["mehmet"] for p in client.get("/api/people").get_json())


# ======================================================================
# Projeler — yalnızca üyesi olunan projeler
# ======================================================================
def test_user_sees_only_own_projects(app, client, setup):
    zeynep = login(app, "zeynep@example.com")
    assert zeynep.get("/api/projects").get_json() == []
    pid = setup["pid"]
    assert zeynep.get(f"/api/projects/{pid}").status_code == 404
    assert zeynep.get(f"/api/projects/{pid}/tasks").status_code == 404
    assert zeynep.get(f"/api/projects/{pid}/members").status_code == 404
    assert make_task(zeynep, pid).status_code == 404

    task = make_task(client, pid).get_json()
    assert zeynep.put(f"/api/tasks/{task['id']}/status", json={"status": "Tamamlandı"}).status_code == 404
    assert zeynep.delete(f"/api/tasks/{task['id']}").status_code == 404

    own = zeynep.post("/api/projects", json={"name": "Zeynep'in projesi"}).get_json()
    assert [p["name"] for p in zeynep.get("/api/projects").get_json()] == ["Zeynep'in projesi"]
    assert client.get(f"/api/projects/{own['id']}").status_code == 404  # yönetici de üye değilse göremez


def test_project_cards_have_stats_and_leads(client, setup):
    pid = setup["pid"]
    a = make_task(client, pid).get_json()
    b = make_task(client, pid).get_json()
    make_task(client, pid)
    client.put(f"/api/tasks/{a['id']}/status", json={"status": "Devam Ediyor"})
    client.put(f"/api/tasks/{b['id']}/status", json={"status": "Tamamlandı"})
    card = client.get("/api/projects").get_json()[0]
    assert (card["task_count"], card["in_progress_count"], card["done_count"]) == (3, 1, 1)
    assert [l["name"] for l in card["leads"]] == ["Ayşe"] and card["my_role"] == "Yürütücü"


def test_creator_is_lead_and_only_leads_manage(app, client, setup):
    pid = setup["pid"]
    mehmet = login(app, "mehmet@example.com")
    assert mehmet.put(f"/api/projects/{pid}", json={"name": "X"}).status_code == 403
    assert mehmet.post(f"/api/projects/{pid}/members", json={"person_id": setup["zeynep"]}).status_code == 403
    assert make_task(mehmet, pid).status_code == 201  # üyeler görev oluşturabilir
    assert client.put(f"/api/projects/{pid}", json={"name": "  Yeni Ad "}).get_json()["name"] == "Yeni Ad"


def test_project_name_rules(client):
    for name, ok in [("  A  ", True), ("   ", False), ("", False), ("x" * 100, True), ("x" * 101, False), (" " + "x" * 100 + " ", True)]:
        res = client.post("/api/projects", json={"name": name})
        assert res.status_code == (201 if ok else 400), name
        if ok:
            assert res.get_json()["name"] == name.strip()


def test_db_check_rejects_blank_project_name(app, client):
    conn = sqlite3.connect(app.config["DATABASE"])
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO projects (name) VALUES ('    ')")
    conn.close()


# ======================================================================
# Üyelik ve roller
# ======================================================================
def test_duplicate_membership_fails(client, setup):
    res = client.post(f"/api/projects/{setup['pid']}/members", json={"person_id": setup["mehmet"]})
    assert res.status_code == 409


def test_db_unique_membership_constraint(app, setup):
    conn = sqlite3.connect(app.config["DATABASE"])
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO project_members (project_id, person_id) VALUES (?, ?)", (setup["pid"], setup["mehmet"]))
    conn.close()


def test_same_person_in_multiple_projects(client, setup):
    other = client.post("/api/projects", json={"name": "Diğer"}).get_json()["id"]
    assert client.post(f"/api/projects/{other}/members", json={"person_id": setup["mehmet"]}).status_code == 201


def test_member_roles(client, setup):
    pid, mehmet = setup["pid"], setup["mehmet"]
    assert client.put(f"/api/projects/{pid}/members/{setup['ayse']}", json={"role": "Üye"}).status_code == 400  # son yürütücü
    res = client.put(f"/api/projects/{pid}/members/{mehmet}", json={"role": "Yürütücü"})
    assert res.status_code == 200 and res.get_json()["project_role"] == "Yürütücü"
    task = make_task(client, pid, lead_person_id=mehmet).get_json()
    client.put(f"/api/projects/{pid}/members/{mehmet}", json={"role": "Üye"})
    assert next(t for t in board(client, pid)["tasks"] if t["id"] == task["id"])["lead_person_id"] is None
    assert client.put(f"/api/projects/{pid}/members/{mehmet}", json={"role": "Patron"}).status_code == 400


def test_remove_member_unassigns_project_tasks(client, setup):
    pid = setup["pid"]
    make_task(client, pid, assigned_person_id=setup["mehmet"])
    res = client.delete(f"/api/projects/{pid}/members/{setup['mehmet']}")
    assert res.status_code == 200 and res.get_json()["unassigned_tasks"] == 1
    assert client.delete(f"/api/projects/{pid}/members/{setup['mehmet']}").status_code == 404
    assert client.delete(f"/api/projects/{pid}/members/{setup['ayse']}").status_code == 409  # Proje Lideri


# ======================================================================
# Görevler
# ======================================================================
def test_assign_task_to_member_succeeds(client, setup):
    res = make_task(client, setup["pid"], assigned_person_id=setup["mehmet"])
    assert res.status_code == 201 and res.get_json()["assigned_person_id"] == setup["mehmet"]


def test_assign_task_to_non_member_fails(client, setup):
    res = make_task(client, setup["pid"], assigned_person_id=setup["zeynep"])
    assert res.status_code == 400 and res.get_json()["field"] == "assigned_person_id"


def test_unassigned_task_keeps_null(app, client, setup):
    task = make_task(client, setup["pid"]).get_json()
    assert task["assigned_person_id"] is None
    conn = sqlite3.connect(app.config["DATABASE"])
    assert conn.execute("SELECT assigned_person_id FROM tasks WHERE id = ?", (task["id"],)).fetchone()[0] is None
    conn.close()


def test_single_assignee_only(client, setup):
    res = make_task(client, setup["pid"], assigned_person_id=[setup["ayse"], setup["mehmet"]])
    assert res.status_code == 400


def test_task_lead_rules(client, setup):
    pid = setup["pid"]
    res = make_task(client, pid, lead_person_id=setup["ayse"], assigned_person_id=setup["mehmet"])
    assert res.status_code == 201
    task = res.get_json()
    assert (task["lead_person_name"], task["assigned_person_name"]) == ("Ayşe", "Mehmet")  # ayrı alanlar
    bad = make_task(client, pid, lead_person_id=setup["mehmet"])  # üye ama Yürütücü değil
    assert bad.status_code == 400 and bad.get_json()["field"] == "lead_person_id"
    assert make_task(client, pid, lead_person_id=setup["zeynep"]).status_code == 400  # üye değil
    upd = client.put(f"/api/tasks/{task['id']}", json={"lead_person_id": None})
    assert upd.status_code == 200 and upd.get_json()["lead_person_id"] is None


def test_new_task_starts_as_todo(client, setup):
    assert make_task(client, setup["pid"], status="Tamamlandı").get_json()["status"] == "Yapılacak"


def test_task_with_all_fields(client, setup):
    res = make_task(
        client, setup["pid"], title="  Ödeme sayfası  ", description=" Açıklama ", note=" Not ",
        tag="BUG", due_date="2030-05-17", assigned_person_id=setup["mehmet"], effort_points=8, priority="Yüksek",
        lead_person_id=setup["ayse"],
    )
    assert res.status_code == 201
    task = res.get_json()
    assert task["title"] == "Ödeme sayfası"
    assert (task["description"], task["note"], task["tag"], task["due_date"]) == ("Açıklama", "Not", "BUG", "2030-05-17")


@pytest.mark.parametrize("tag", ["feature", "CHORE", "", 1])
def test_invalid_tags(client, setup, tag):
    res = make_task(client, setup["pid"], tag=tag)
    assert res.status_code == 400 and res.get_json()["field"] == "tag"


@pytest.mark.parametrize("due", ["2026-02-30", "17.05.2030", "abc", "2030-5-7", 20300517])
def test_invalid_due_dates(client, setup, due):
    res = make_task(client, setup["pid"], due_date=due)
    assert res.status_code == 400 and res.get_json()["field"] == "due_date"


@pytest.mark.parametrize("title, ok", [("x" * 150, True), ("x" * 151, False), ("  ", False), ("", False), ("  Başlık  ", True)])
def test_task_title_rules(client, setup, title, ok):
    res = make_task(client, setup["pid"], title=title)
    assert res.status_code == (201 if ok else 400)
    if ok:
        assert res.get_json()["title"] == title.strip()


def test_db_check_rejects_blank_title(app, setup):
    with pytest.raises(sqlite3.IntegrityError):
        _sql(app, "INSERT INTO tasks (project_id, task_number, title, priority, effort_points) VALUES (?, 99, '   ', 'Orta', 3)", (setup["pid"],))


@pytest.mark.parametrize("points", [1, 2, 3, 5, 8, 13])
def test_valid_effort_points(client, setup, points):
    assert make_task(client, setup["pid"], effort_points=points).status_code == 201


@pytest.mark.parametrize("points", [0, 4, 6, 10, 21, -1, None, True, "abc", 2.5])
def test_invalid_effort_points(client, setup, points):
    assert make_task(client, setup["pid"], effort_points=points).status_code == 400


def test_db_check_rejects_invalid_effort(app, setup):
    for points in (0, 4, 6, 10):
        with pytest.raises(sqlite3.IntegrityError):
            _sql(app, "INSERT INTO tasks (project_id, task_number, title, priority, effort_points) VALUES (?, ?, 'x', 'Orta', ?)",
                 (setup["pid"], 100 + points, points))


def test_update_task_partial_and_validation(client, setup):
    task = make_task(client, setup["pid"], title="Eski", tag="FIX").get_json()
    url = f"/api/tasks/{task['id']}"
    updated = client.put(url, json={"title": "Yeni", "note": "ek not", "due_date": "2031-01-02"}).get_json()
    assert (updated["title"], updated["note"], updated["due_date"], updated["tag"]) == ("Yeni", "ek not", "2031-01-02", "FIX")
    assert client.put(url, json={"title": "  "}).status_code == 400
    assert client.put(url, json={"effort_points": 4}).status_code == 400
    assert client.put(url, json={"assigned_person_id": setup["zeynep"]}).status_code == 400
    assert client.put(url, json={"status": "Bitti"}).status_code == 400
    assert client.put(url, json={"status": "Devam Ediyor"}).get_json()["status"] == "Devam Ediyor"


def test_past_due_date_rules(app, client, setup):
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    assert make_task(client, setup["pid"], due_date=yesterday).status_code == 400
    assert make_task(client, setup["pid"], due_date=date.today().isoformat()).status_code == 201
    task = make_task(client, setup["pid"]).get_json()
    assert client.put(f"/api/tasks/{task['id']}", json={"due_date": yesterday}).status_code == 400
    _sql(app, "UPDATE tasks SET due_date = ? WHERE id = ?", (yesterday, task["id"]))
    assert client.put(f"/api/tasks/{task['id']}", json={"title": "Yeni başlık"}).status_code == 200


def test_delete_task_only_that_task(client, setup):
    pid = setup["pid"]
    a = make_task(client, pid, title="A").get_json()
    b = make_task(client, pid, title="B").get_json()
    assert client.delete(f"/api/tasks/{a['id']}").status_code == 200
    assert client.delete(f"/api/tasks/{a['id']}").status_code == 404
    remaining = board(client, pid)["tasks"]
    assert [t["id"] for t in remaining] == [b["id"]]
    assert client.get(f"/api/projects/{pid}").status_code == 200


def test_reassign_only_to_members(client, setup):
    task = make_task(client, setup["pid"]).get_json()
    url = f"/api/tasks/{task['id']}/assignee"
    assert client.put(url, json={"assigned_person_id": setup["zeynep"]}).status_code == 400
    assert client.put(url, json={"assigned_person_id": setup["mehmet"]}).get_json()["assigned_person_id"] == setup["mehmet"]
    assert client.put(url, json={"assigned_person_id": None}).get_json()["assigned_person_id"] is None


# ======================================================================
# Görev numaralandırma (proje içinde #1'den)
# ======================================================================
def test_task_numbers_start_at_one_per_project_and_are_not_reused(client, setup):
    pid = setup["pid"]
    first = make_task(client, pid).get_json()
    second = make_task(client, pid).get_json()
    assert (first["task_number"], second["task_number"]) == (1, 2)
    client.delete(f"/api/tasks/{second['id']}")
    assert make_task(client, pid).get_json()["task_number"] == 3  # silinen #2 tekrar kullanılmaz

    other = client.post("/api/projects", json={"name": "Diğer"}).get_json()["id"]
    assert make_task(client, other).get_json()["task_number"] == 1  # her proje #1'den başlar


def test_task_number_unique_in_db(app, client, setup):
    make_task(client, setup["pid"])
    with pytest.raises(sqlite3.IntegrityError):
        _sql(app, "INSERT INTO tasks (project_id, task_number, title, priority, effort_points) VALUES (?, 1, 'x', 'Orta', 3)", (setup["pid"],))
    with pytest.raises(sqlite3.IntegrityError):
        _sql(app, "INSERT INTO tasks (project_id, task_number, title, priority, effort_points) VALUES (?, 0, 'x', 'Orta', 3)", (setup["pid"],))


# ======================================================================
# Açık iş yükü ve istatistikler
# ======================================================================
def test_open_workload_excludes_done(client, setup):
    pid, mehmet = setup["pid"], setup["mehmet"]
    make_task(client, pid, effort_points=3, assigned_person_id=mehmet)
    t5 = make_task(client, pid, effort_points=5, assigned_person_id=mehmet).get_json()
    t8 = make_task(client, pid, effort_points=8, assigned_person_id=mehmet).get_json()
    client.put(f"/api/tasks/{t5['id']}/status", json={"status": "Devam Ediyor"})
    client.put(f"/api/tasks/{t8['id']}/status", json={"status": "Tamamlandı"})
    assert workload_of(client, pid, mehmet) == 8
    client.put(f"/api/tasks/{t5['id']}/status", json={"status": "Tamamlandı"})
    assert workload_of(client, pid, mehmet) == 3


def test_unassigned_open_points_separate(client, setup):
    pid = setup["pid"]
    make_task(client, pid, effort_points=5)
    done = make_task(client, pid, effort_points=13).get_json()
    client.put(f"/api/tasks/{done['id']}/status", json={"status": "Tamamlandı"})
    make_task(client, pid, effort_points=2, assigned_person_id=setup["ayse"])
    data = board(client, pid)
    assert data["workload"]["unassigned_open_points"] == 5
    assert data["stats"]["unassigned_open_points"] == 5
    assert data["stats"]["open_points"] == 7


def test_dashboard_stats(client, setup):
    pid = setup["pid"]
    a = make_task(client, pid, effort_points=5, assigned_person_id=setup["ayse"]).get_json()
    b = make_task(client, pid, effort_points=8).get_json()
    c = make_task(client, pid, effort_points=13).get_json()
    make_task(client, pid, effort_points=2)
    client.put(f"/api/tasks/{a['id']}/status", json={"status": "Devam Ediyor"})
    client.put(f"/api/tasks/{b['id']}/status", json={"status": "Tamamlandı"})
    client.put(f"/api/tasks/{c['id']}/status", json={"status": "Devam Ediyor"})
    s = board(client, pid)["stats"]
    assert (s["open_count"], s["in_progress_count"], s["done_count"], s["unassigned_open_count"]) == (3, 2, 1, 2)
    assert (s["open_points"], s["in_progress_points"], s["done_points"]) == (20, 18, 8)


def test_member_stats(app, client, setup):
    pid, mehmet = setup["pid"], setup["mehmet"]
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    t1 = make_task(client, pid, effort_points=3, assigned_person_id=mehmet).get_json()
    t2 = make_task(client, pid, effort_points=5, assigned_person_id=mehmet).get_json()
    t3 = make_task(client, pid, effort_points=8, assigned_person_id=mehmet).get_json()
    _sql(app, "UPDATE tasks SET due_date = ? WHERE id IN (?, ?)", (yesterday, t1["id"], t3["id"]))
    client.put(f"/api/tasks/{t2['id']}/status", json={"status": "Devam Ediyor"})
    client.put(f"/api/tasks/{t3['id']}/status", json={"status": "Tamamlandı"})
    m = next(x for x in board(client, pid)["members"] if x["id"] == mehmet)
    assert (m["total_tasks"], m["earned_points"], m["done_count"], m["in_progress_count"], m["overdue_count"], m["open_points"]) == (3, 8, 1, 1, 1, 8)
    assert m["project_role"] == "Üye"


def test_workload_is_per_project(client, setup):
    other = client.post("/api/projects", json={"name": "Diğer"}).get_json()["id"]
    make_task(client, other, effort_points=13, assigned_person_id=setup["ayse"])
    make_task(client, setup["pid"], effort_points=2, assigned_person_id=setup["ayse"])
    assert workload_of(client, setup["pid"], setup["ayse"]) == 2
    assert workload_of(client, other, setup["ayse"]) == 13


# ======================================================================
# Genel
# ======================================================================
def test_invalid_json_body(client):
    assert client.post("/api/projects", data="not json", content_type="application/json").status_code == 400


def test_static_modules_served(client):
    js = client.get("/static/js/app.js")
    assert js.status_code == 200 and "javascript" in js.content_type
