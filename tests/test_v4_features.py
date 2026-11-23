"""Sürüm 4 özellikleri: proje türü/lideri/açıklaması, pasif silme, özel pano sütunları, alt görevler,
notlar, takvim, mesajlaşma, performans, A–Z sıralama, e-posta bildirimleri ve mükerrer kişi birleştirme."""

import sqlite3
from datetime import date, timedelta

import pytest

from helpers import PASSWORD, login, make_client
from taskmanager import create_app


class RecordingMailer:
    name = "test"

    def __init__(self, fail=False):
        self.sent = []
        self.fail = fail

    def send(self, to, subject, body):
        if self.fail:
            raise ConnectionRefusedError("SMTP sunucusuna bağlanılamadı")
        self.sent.append((to, subject, body))


@pytest.fixture
def mailer():
    return RecordingMailer()


@pytest.fixture
def app(tmp_path, mailer):
    return create_app({"TESTING": True, "DATABASE": str(tmp_path / "v4.sqlite3"), "MAILER": mailer})


def _person(client, name, email):
    res = client.post("/api/people", json={"name": name, "email": email, "password": PASSWORD})
    assert res.status_code == 201, res.get_json()
    return res.get_json()["id"]


@pytest.fixture
def team(app, client):
    """Ayşe (yönetici) + 4 kullanıcı. Zeynep'in projesinde Ayşe yalnızca 'Üye'dir."""
    ids = {"ayse": client.get("/api/auth/me").get_json()["id"]}
    for key, name in [("mehmet", "Mehmet Demir"), ("zeynep", "Zeynep Kaya"), ("can", "Can Öztürk"), ("ece", "Ece Yıldız")]:
        ids[key] = _person(client, name, f"{key}@example.com")
    return ids


def _sql(app, query, params=()):
    conn = sqlite3.connect(app.config["DATABASE"])
    try:
        cur = conn.execute(query, params)
        rows = cur.fetchall()
        conn.commit()
        return rows
    finally:
        conn.close()


# ======================================================================
# Proje oluşturma: tür, lider, üyeler, açıklama + e-posta
# ======================================================================
def test_create_project_with_type_leader_members_and_emails(app, client, team, mailer):
    mailer.sent.clear()
    res = client.post("/api/projects", json={
        "name": "  Yeni Ürün  ", "project_type": "Mobil", "description": "  Açıklama  ",
        "leader_id": team["zeynep"], "member_ids": [team["mehmet"], team["can"], team["mehmet"]],
    })
    assert res.status_code == 201, res.get_json()
    p = res.get_json()
    assert (p["name"], p["project_type"], p["description"], p["leader_id"]) == ("Yeni Ürün", "Mobil", "Açıklama", team["zeynep"])
    assert p["can_manage"] is True and p["my_role"] == "Yürütücü"
    members = {m["name"]: m["project_role"] for m in client.get(f"/api/projects/{p['id']}/members").get_json()}
    assert members == {"Ayşe": "Yürütücü", "Zeynep Kaya": "Yürütücü", "Mehmet Demir": "Üye", "Can Öztürk": "Üye"}
    # Eklenen kişilere e-posta gitti (oluşturan hariç)
    assert sorted(to for to, *_ in mailer.sent) == ["can@example.com", "mehmet@example.com", "zeynep@example.com"]
    assert all("Yeni Ürün" in subject for _, subject, _ in mailer.sent)
    # Varsayılan sütunlar ve proje sohbet grubu
    board = client.get(f"/api/projects/{p['id']}/tasks").get_json()
    assert [(c["name"], c["is_default"]) for c in board["columns"]] == [("Yapılacak", 1), ("Devam Ediyor", 1), ("Tamamlandı", 1)]
    convs = client.get("/api/conversations").get_json()["conversations"]
    assert any(c["kind"] == "project" and c["project_id"] == p["id"] for c in convs)


@pytest.mark.parametrize("payload, field", [
    ({"name": "X", "project_type": "Bilinmeyen"}, "project_type"),
    ({"name": "X", "description": "a" * 1001}, "description"),
    ({"name": "X", "leader_id": 999}, "leader_id"),
    ({"name": "X", "member_ids": "1"}, "member_ids"),
])
def test_create_project_validation(client, payload, field):
    res = client.post("/api/projects", json=payload)
    assert res.status_code in (400, 404) and res.get_json()["field"] == field


def test_projects_sorted_by_completion_desc(app, client, team):
    ids = [client.post("/api/projects", json={"name": n}).get_json()["id"] for n in ["A düşük", "B yüksek", "C orta"]]
    def add(pid, n, done):
        for i in range(n):
            t = client.post(f"/api/projects/{pid}/tasks", json={"title": f"t{i}", "priority": "Orta", "effort_points": 1}).get_json()
            if i < done:
                client.put(f"/api/tasks/{t['id']}/status", json={"status": "Tamamlandı"})
    add(ids[0], 4, 1)
    add(ids[1], 2, 2)
    add(ids[2], 2, 1)
    projects = client.get("/api/projects").get_json()
    assert [(p["name"], p["completion"]) for p in projects] == [("B yüksek", 100), ("C orta", 50), ("A düşük", 25)]


# ======================================================================
# "Mobil Uygulama v2.0" hatası: yönetici, Üye olduğu projede de üye ekleyip çıkarabilir;
# Proje Lideri üye ekleyip çıkarabilir; sıradan Üye yapamaz.
# ======================================================================
def test_member_management_permissions(app, client, team, mailer):
    zeynep = login(app, "zeynep@example.com")
    pid = zeynep.post("/api/projects", json={"name": "Mobil Uygulama v2.0", "member_ids": [team["ayse"], team["mehmet"]]}).get_json()["id"]
    roles = {m["id"]: m["project_role"] for m in zeynep.get(f"/api/projects/{pid}/members").get_json()}
    assert roles[team["ayse"]] == "Üye"

    # Ayşe projede yalnızca Üye ama sistem yöneticisi -> yönetebilir
    project = client.get(f"/api/projects/{pid}").get_json()
    assert project["my_role"] == "Üye" and project["can_manage"] is True
    mailer.sent.clear()
    assert client.post(f"/api/projects/{pid}/members", json={"person_id": team["can"]}).status_code == 201
    assert client.delete(f"/api/projects/{pid}/members/{team['can']}").status_code == 200
    assert [s for _, s, _ in mailer.sent] == ['"Mobil Uygulama v2.0" projesine eklendiniz', '"Mobil Uygulama v2.0" projesinden çıkarıldınız']
    assert "Ayşe" in mailer.sent[0][2] and "Mobil Uygulama v2.0" in mailer.sent[0][2]

    # Sıradan Üye (Mehmet) yönetemez
    mehmet = login(app, "mehmet@example.com")
    assert mehmet.get(f"/api/projects/{pid}").get_json()["can_manage"] is False
    assert mehmet.post(f"/api/projects/{pid}/members", json={"person_id": team["can"]}).status_code == 403

    # Lider değiştirilir: Mehmet lider olur -> Yürütücü olur ve yönetebilir
    assert zeynep.put(f"/api/projects/{pid}", json={"name": "Mobil Uygulama v2.0", "leader_id": team["mehmet"]}).status_code == 200
    assert mehmet.get(f"/api/projects/{pid}").get_json()["my_role"] == "Yürütücü"
    assert mehmet.post(f"/api/projects/{pid}/members", json={"person_id": team["ece"]}).status_code == 201
    # Lider projeden çıkarılamaz / Üye yapılamaz
    assert zeynep.delete(f"/api/projects/{pid}/members/{team['mehmet']}").status_code == 409
    assert zeynep.put(f"/api/projects/{pid}/members/{team['mehmet']}", json={"role": "Üye"}).status_code == 400


def test_member_email_failure_does_not_break(tmp_path):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "f.sqlite3"), "MAILER": RecordingMailer(fail=True)})
    c = make_client(app)
    c.post("/api/auth/register", json={"name": "Ayşe", "email": "a@x.com", "password": PASSWORD})
    pid = c.post("/api/projects", json={"name": "P"}).get_json()["id"]
    other = c.post("/api/people", json={"name": "B", "email": "b@x.com", "password": PASSWORD}).get_json()["id"]
    assert c.post(f"/api/projects/{pid}/members", json={"person_id": other}).status_code == 201
    assert _sql(app, "SELECT kind, recipient, status FROM mail_log") == [("member_added", "b@x.com", "failed")]


# ======================================================================
# Pasif silme: projeler ve kişiler
# ======================================================================
def test_project_soft_delete(app, client, setup):
    pid = setup["pid"]
    mehmet = login(app, "mehmet@example.com")
    assert mehmet.post(f"/api/projects/{pid}/archive").status_code == 403
    assert client.delete(f"/api/projects/{pid}").status_code == 405
    assert client.post(f"/api/projects/{pid}/archive").status_code == 200
    assert client.get("/api/projects").get_json() == []
    assert client.get(f"/api/projects/{pid}/tasks").status_code == 404
    assert [p["id"] for p in client.get("/api/projects?archived=1").get_json()] == [pid]
    # Veritabanında duruyor ve SQL ile de silinemiyor
    assert _sql(app, "SELECT is_active FROM projects WHERE id = ?", (pid,)) == [(0,)]
    with pytest.raises(sqlite3.IntegrityError):
        _sql(app, "DELETE FROM projects WHERE id = ?", (pid,))
    assert client.post(f"/api/projects/{pid}/restore").status_code == 200
    assert [p["id"] for p in client.get("/api/projects").get_json()] == [pid]


def test_person_soft_delete_and_reactivate(app, client, setup):
    mehmet = login(app, "mehmet@example.com")
    assert mehmet.post(f"/api/people/{setup['zeynep']}/deactivate").status_code == 403
    assert client.delete(f"/api/people/{setup['mehmet']}").status_code == 405
    assert client.post(f"/api/people/{setup['ayse']}/deactivate").status_code == 400  # kendisi
    res = client.post(f"/api/people/{setup['mehmet']}/deactivate")
    assert res.status_code == 200 and res.get_json()["is_active"] == 0
    # oturumu kapandı, giriş yapamaz, listelerde ve üyelerde görünmez
    assert mehmet.get("/api/projects").status_code == 401
    assert make_client(app).post("/api/auth/login", json={"email": "mehmet@example.com", "password": PASSWORD}).status_code == 401
    assert setup["mehmet"] not in [p["id"] for p in client.get("/api/people").get_json()]
    assert setup["mehmet"] in [p["id"] for p in client.get("/api/people?include_inactive=1").get_json()]
    assert setup["mehmet"] not in [m["id"] for m in client.get(f"/api/projects/{setup['pid']}/members").get_json()]
    assert client.post(f"/api/projects/{setup['pid']}/members", json={"person_id": setup["mehmet"]}).status_code == 400
    with pytest.raises(sqlite3.IntegrityError):
        _sql(app, "DELETE FROM people WHERE id = ?", (setup["mehmet"],))
    assert client.post(f"/api/people/{setup['mehmet']}/activate").status_code == 200
    login(app, "mehmet@example.com")


def test_delete_my_account_requires_two_steps(app, client, setup):
    mehmet = login(app, "mehmet@example.com")
    assert mehmet.post("/api/me/delete", json={"password": "Yanlis123", "confirm": "HESABIMI SİL"}).get_json()["field"] == "password"
    assert mehmet.post("/api/me/delete", json={"password": PASSWORD, "confirm": "sil"}).get_json()["field"] == "confirm"
    assert mehmet.post("/api/me/delete", json={"password": PASSWORD, "confirm": "HESABIMI SİL"}).status_code == 200
    assert mehmet.get("/api/auth/me").status_code == 401
    assert _sql(app, "SELECT is_active FROM people WHERE id = ?", (setup["mehmet"],)) == [(0,)]
    # Son yönetici kendi hesabını silemez
    res = client.post("/api/me/delete", json={"password": PASSWORD, "confirm": "HESABIMI SİL"})
    assert res.status_code == 409


# ======================================================================
# Özel pano sütunları
# ======================================================================
def test_custom_columns_rename_color_collapse_move_delete(app, client, setup):
    pid = setup["pid"]
    cols = client.get(f"/api/projects/{pid}/tasks").get_json()["columns"]
    doing = next(c for c in cols if c["status"] == "Devam Ediyor")
    res = client.post(f"/api/projects/{pid}/columns", json={"name": "  Test  ", "status": "Devam Ediyor", "color": "#ede9fe"})
    assert res.status_code == 201
    test_col = res.get_json()
    assert (test_col["name"], test_col["color"], test_col["is_default"]) == ("Test", "#EDE9FE", 0)
    assert client.post(f"/api/projects/{pid}/columns", json={"name": "test"}).status_code == 409
    assert client.post(f"/api/projects/{pid}/columns", json={"name": "x" * 41}).status_code == 400
    assert client.post(f"/api/projects/{pid}/columns", json={"name": "Y", "color": "red"}).get_json()["field"] == "color"
    # Sıra: Yapılacak, Devam Ediyor, Test, Tamamlandı
    order = [c["name"] for c in client.get(f"/api/projects/{pid}/tasks").get_json()["columns"]]
    assert order == ["Yapılacak", "Devam Ediyor", "Test", "Tamamlandı"]

    # Varsayılan sütun yeniden adlandırılabilir/renklendirilebilir ama silinemez
    assert client.put(f"/api/columns/{doing['id']}", json={"name": "Yapılıyor", "color": "#FEF3C7"}).get_json()["name"] == "Yapılıyor"
    assert client.delete(f"/api/columns/{doing['id']}").status_code == 400

    # Üye sütun yönetemez ama kendi görünümünde daraltabilir (kullanıcıya özel)
    mehmet = login(app, "mehmet@example.com")
    assert mehmet.post(f"/api/projects/{pid}/columns", json={"name": "Z"}).status_code == 403
    assert mehmet.put(f"/api/columns/{test_col['id']}/collapsed", json={"collapsed": True}).status_code == 200
    def collapsed(c):
        return {x["name"]: x["collapsed"] for x in c.get(f"/api/projects/{pid}/tasks").get_json()["columns"]}["Test"]
    assert collapsed(mehmet) == 1 and collapsed(client) == 0

    # Görev özel sütuna taşınır: durum = sütunun temel durumu
    task = client.post(f"/api/projects/{pid}/tasks", json={"title": "G", "priority": "Orta", "effort_points": 5}).get_json()
    moved = client.put(f"/api/tasks/{task['id']}/column", json={"column_id": test_col["id"]}).get_json()
    assert (moved["status"], moved["column_id"]) == ("Devam Ediyor", test_col["id"])
    assert client.get(f"/api/projects/{pid}/tasks").get_json()["stats"]["in_progress_count"] == 1
    # Tamamlandı sütununa: completed_at yazılır
    done_col = next(c for c in cols if c["status"] == "Tamamlandı")
    done = client.put(f"/api/tasks/{task['id']}/column", json={"column_id": done_col["id"]}).get_json()
    assert done["status"] == "Tamamlandı" and done["completed_at"]
    client.put(f"/api/tasks/{task['id']}/column", json={"column_id": test_col["id"]})
    # Başka projenin sütunu reddedilir
    other = client.post("/api/projects", json={"name": "Diğer"}).get_json()["id"]
    other_col = client.get(f"/api/projects/{other}/tasks").get_json()["columns"][0]["id"]
    assert client.put(f"/api/tasks/{task['id']}/column", json={"column_id": other_col}).status_code == 404
    # Özel sütun silinince görevleri varsayılan sütuna geçer
    res = client.delete(f"/api/columns/{test_col['id']}")
    assert res.status_code == 200 and res.get_json()["moved_tasks"] == 1
    t = next(x for x in client.get(f"/api/projects/{pid}/tasks").get_json()["tasks"] if x["id"] == task["id"])
    assert (t["column_id"], t["status"]) == (doing["id"], "Devam Ediyor")
    # Durum uç noktası görevi varsayılan sütuna taşır
    t = client.put(f"/api/tasks/{task['id']}/status", json={"status": "Yapılacak"}).get_json()
    assert t["column_id"] == next(c["id"] for c in cols if c["status"] == "Yapılacak")


# ======================================================================
# Alt görevler
# ======================================================================
def test_subtasks(app, client, setup):
    pid = setup["pid"]
    task = client.post(f"/api/projects/{pid}/tasks", json={"title": "Ana", "priority": "Orta", "effort_points": 3}).get_json()
    url = f"/api/tasks/{task['id']}/subtasks"
    assert client.post(url, json={"title": "   "}).status_code == 400
    assert client.post(url, json={"title": "x" * 151}).status_code == 400
    a = client.post(url, json={"title": "  Birinci  "}).get_json()
    b = client.post(url, json={"title": "İkinci"}).get_json()
    assert a["title"] == "Birinci" and a["is_done"] == 0
    assert client.put(f"/api/subtasks/{a['id']}", json={"is_done": True}).get_json()["is_done"] == 1
    t = next(x for x in client.get(f"/api/projects/{pid}/tasks").get_json()["tasks"] if x["id"] == task["id"])
    assert (t["subtask_done"], t["subtask_total"]) == (1, 2)
    # Üye olmayan erişemez
    zeynep = login(app, "zeynep@example.com")
    assert zeynep.get(url).status_code == 404
    assert zeynep.put(f"/api/subtasks/{b['id']}", json={"is_done": True}).status_code == 404
    assert client.delete(f"/api/subtasks/{b['id']}").status_code == 200
    assert [s["title"] for s in client.get(url).get_json()] == ["Birinci"]
    # Görev silinince alt görevler de silinir
    client.delete(f"/api/tasks/{task['id']}")
    assert _sql(app, "SELECT COUNT(*) FROM subtasks") == [(0,)]


# ======================================================================
# Notlar
# ======================================================================
def test_notes_crud_move_and_privacy(app, client, setup):
    assert client.post("/api/notes", json={"title": " "}).get_json()["field"] == "title"
    assert client.post("/api/notes", json={"title": "x", "color": "black"}).get_json()["field"] == "color"
    n1 = client.post("/api/notes", json={"title": "Bir", "content": "içerik", "color": "purple"}).get_json()
    n2 = client.post("/api/notes", json={"title": "İki"}).get_json()
    n3 = client.post("/api/notes", json={"title": "Üç", "status": "Yapılacaklar"}).get_json()
    assert (n1["status"], n1["color"], n2["color"]) == ("Fikirler", "purple", "yellow")
    # Sütunlar arası taşıma ve sıra
    client.put(f"/api/notes/{n1['id']}/move", json={"status": "Yapılacaklar", "index": 0})
    notes = client.get("/api/notes").get_json()
    assert [(n["title"], n["status"]) for n in notes] == [("İki", "Fikirler"), ("Bir", "Yapılacaklar"), ("Üç", "Yapılacaklar")]
    assert client.put(f"/api/notes/{n1['id']}/move", json={"status": "Bilinmeyen"}).status_code == 400
    # Renk değiştirme
    assert client.put(f"/api/notes/{n2['id']}", json={"color": "green"}).get_json()["color"] == "green"
    # Başkasının notuna erişilemez
    mehmet = login(app, "mehmet@example.com")
    assert mehmet.get("/api/notes").get_json() == []
    assert mehmet.put(f"/api/notes/{n2['id']}", json={"title": "x"}).status_code == 404
    assert mehmet.delete(f"/api/notes/{n2['id']}").status_code == 404
    assert client.delete(f"/api/notes/{n3['id']}").status_code == 200
    assert len(client.get("/api/notes").get_json()) == 2


# ======================================================================
# Takvim
# ======================================================================
def test_calendar_events_invites_and_visibility(app, client, setup, mailer):
    pid = setup["pid"]
    day = (date.today() + timedelta(days=3)).isoformat()
    base = {"title": "Sprint planlama", "start_at": f"{day}T10:00", "end_at": f"{day}T11:00", "project_id": pid}
    assert client.post("/api/events", json={**base, "end_at": f"{day}T09:00"}).get_json()["field"] == "end_at"
    assert client.post("/api/events", json={**base, "start_at": "yarın"}).get_json()["field"] == "start_at"
    # Proje toplantısına projede olmayan kişi davet edilemez
    assert client.post("/api/events", json={**base, "attendee_ids": [setup["zeynep"]]}).get_json()["field"] == "attendee_ids"

    mailer.sent.clear()
    res = client.post("/api/events", json={**base, "attendee_ids": [setup["mehmet"]], "location": "Oda 1"})
    assert res.status_code == 201
    event = res.get_json()
    assert [a["name"] for a in event["attendees"]] == ["Mehmet"] and event["can_edit"] is True
    assert mailer.sent and mailer.sent[0][0] == "mehmet@example.com" and "Sprint planlama" in mailer.sent[0][1]

    rng = f"/api/events?start={date.today().isoformat()}&end={(date.today() + timedelta(days=30)).isoformat()}"
    mehmet = login(app, "mehmet@example.com")
    seen = mehmet.get(rng).get_json()
    assert [e["title"] for e in seen] == ["Sprint planlama"] and seen[0]["can_edit"] is False
    assert seen[0]["my_response"] == "Bekliyor"
    assert mehmet.put(f"/api/events/{event['id']}/response", json={"response": "Katılıyor"}).get_json()["my_response"] == "Katılıyor"
    assert mehmet.put(f"/api/events/{event['id']}", json=base).status_code == 403
    zeynep = login(app, "zeynep@example.com")
    assert zeynep.get(rng).get_json() == []
    assert zeynep.put(f"/api/events/{event['id']}/response", json={"response": "Katılıyor"}).status_code == 404

    # Projesiz etkinlik: herhangi bir aktif kişi davet edilebilir
    personal = client.post("/api/events", json={"title": "Kahve", "kind": "Etkinlik", "start_at": f"{day}T15:00",
                                                "end_at": f"{day}T15:30", "attendee_ids": [setup["zeynep"]]})
    assert personal.status_code == 201
    assert [e["title"] for e in zeynep.get(rng).get_json()] == ["Kahve"]
    assert client.delete(f"/api/events/{personal.get_json()['id']}").status_code == 200
    assert zeynep.get(rng).get_json() == []


# ======================================================================
# Mesajlaşma
# ======================================================================
def test_project_group_and_direct_messages(app, client, setup):
    pid = setup["pid"]
    convs = client.get("/api/conversations").get_json()["conversations"]
    group = next(c for c in convs if c["project_id"] == pid)
    assert client.post(f"/api/conversations/{group['id']}/messages", json={"body": "   "}).status_code == 400
    m1 = client.post(f"/api/conversations/{group['id']}/messages", json={"body": "  Merhaba ekip  "}).get_json()
    assert m1["body"] == "Merhaba ekip" and m1["sender_name"] == "Ayşe"

    mehmet = login(app, "mehmet@example.com")
    data = mehmet.get("/api/conversations").get_json()
    assert data["unread_total"] == 1
    msgs = mehmet.get(f"/api/conversations/{group['id']}/messages").get_json()
    assert [m["body"] for m in msgs] == ["Merhaba ekip"]
    assert mehmet.get("/api/conversations").get_json()["unread_total"] == 0  # okundu
    m2 = mehmet.post(f"/api/conversations/{group['id']}/messages", json={"body": "Selam"}).get_json()
    # artımlı çekme (gerçek zamanlı yoklama)
    assert [m["id"] for m in client.get(f"/api/conversations/{group['id']}/messages?after={m1['id']}").get_json()] == [m2["id"]]

    # Proje üyesi olmayan grup mesajlarını göremez
    zeynep = login(app, "zeynep@example.com")
    assert zeynep.get(f"/api/conversations/{group['id']}/messages").status_code == 404
    assert all(c["kind"] != "project" for c in zeynep.get("/api/conversations").get_json()["conversations"])

    # Birebir mesaj
    dm = client.post("/api/conversations/direct", json={"person_id": setup["zeynep"]}).get_json()
    assert dm["kind"] == "dm" and dm["partner_name"] == "Zeynep"
    assert client.post("/api/conversations/direct", json={"person_id": setup["zeynep"]}).get_json()["id"] == dm["id"]
    assert client.post("/api/conversations/direct", json={"person_id": setup["ayse"]}).status_code == 400
    client.post(f"/api/conversations/{dm['id']}/messages", json={"body": "Özel mesaj"})
    assert zeynep.get("/api/conversations").get_json()["unread_total"] == 1
    assert mehmet.get(f"/api/conversations/{dm['id']}/messages").status_code == 404

    # Projeden çıkarılan kişi grubu artık göremez
    client.delete(f"/api/projects/{pid}/members/{setup['mehmet']}")
    assert mehmet.get(f"/api/conversations/{group['id']}/messages").status_code == 404


# ======================================================================
# Kişiler: A–Z (Türkçe), istatistikler, performans
# ======================================================================
def test_people_sorted_turkish_alphabet_with_stats(app, client, team):
    for name in ["Şule", "Zafer", "Çağrı", "İpek", "Ümit", "Can Ak", "ılgın"]:
        _person(client, name, f"{abs(hash(name))}@x.com")
    names = [p["name"] for p in client.get("/api/people").get_json()]
    order = ["Ayşe", "Can Ak", "Can Öztürk", "Çağrı", "Ece Yıldız", "ılgın", "İpek", "Mehmet Demir", "Şule", "Ümit", "Zafer", "Zeynep Kaya"]
    assert names == order
    person = next(p for p in client.get("/api/people").get_json() if p["name"] == "Ayşe")
    assert {"project_count", "open_task_count", "total_points"} <= person.keys()


def test_people_stats_and_performance(app, client, setup):
    pid = setup["pid"]
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    t1 = client.post(f"/api/projects/{pid}/tasks", json={"title": "a", "priority": "Orta", "effort_points": 5,
                                                         "assigned_person_id": setup["mehmet"]}).get_json()
    client.post(f"/api/projects/{pid}/tasks", json={"title": "b", "priority": "Orta", "effort_points": 3,
                                                    "assigned_person_id": setup["mehmet"]})
    client.put(f"/api/tasks/{t1['id']}/status", json={"status": "Tamamlandı"})
    late = client.post(f"/api/projects/{pid}/tasks", json={"title": "c", "priority": "Orta", "effort_points": 2,
                                                           "assigned_person_id": setup["mehmet"]}).get_json()
    _sql(app, "UPDATE tasks SET due_date = ? WHERE id = ?", (yesterday, late["id"]))
    mehmet = next(p for p in client.get("/api/people").get_json() if p["id"] == setup["mehmet"])
    assert (mehmet["project_count"], mehmet["open_task_count"], mehmet["total_points"]) == (1, 2, 10)

    perf = client.get("/api/performance").get_json()
    assert perf["scope"] == "all"
    row = next(p for p in perf["people"] if p["id"] == setup["mehmet"])
    assert (row["done_count"], row["done_points"], row["late_count"], row["with_due"], row["late_rate"]) == (1, 5, 1, 1, 100)
    # Yönetici olmayan yalnızca kendi projelerindeki kişileri görür
    zeynep = login(app, "zeynep@example.com")
    assert zeynep.get("/api/performance").get_json() == {"scope": "mine", "project_count": 0, "people": []}


# ======================================================================
# Mükerrer kişi birleştirme (hesabı olmayan eski kayıt + hesaplı kayıt)
# ======================================================================
def test_dedupe_people_merges_accountless_duplicates(tmp_path):
    from taskmanager import database

    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "d.sqlite3")})
    c = make_client(app)
    c.post("/api/auth/register", json={"name": "Ayşe Yılmaz", "email": "ayse.yilmaz@example.com", "password": PASSWORD})
    pid = c.post("/api/projects", json={"name": "Eski"}).get_json()["id"]
    # Eski sürümden kalma, şifresiz ve aynı isimli kayıt; projede Yürütücü ve bir göreve atanmış
    _sql(app, "INSERT INTO people (id, name, email) VALUES (50, ' ayşe  yılmaz ', 'ayse@example.com')")
    _sql(app, "INSERT INTO people (id, name, email) VALUES (51, 'Tek Kayıt', 'tek@example.com')")
    _sql(app, "INSERT INTO project_members (project_id, person_id, role) VALUES (?, 50, 'Yürütücü')", (pid,))
    task = c.post(f"/api/projects/{pid}/tasks", json={"title": "t", "priority": "Orta", "effort_points": 1}).get_json()
    _sql(app, "UPDATE tasks SET assigned_person_id = 50 WHERE id = ?", (task["id"],))

    conn = database.connect(app.config["DATABASE"])
    with conn:
        assert database.dedupe_people(conn) == 1
    conn.close()
    people = c.get("/api/people").get_json()
    assert [p["name"] for p in people] == ["Ayşe Yılmaz", "Tek Kayıt"]  # mükerrer görünmez
    assert _sql(app, "SELECT is_active, merged_into_id FROM people WHERE id = 50") == [(0, 1)]
    assert c.get(f"/api/projects/{pid}/tasks").get_json()["tasks"][0]["assigned_person_id"] == 1
    assert [m["id"] for m in c.get(f"/api/projects/{pid}/members").get_json()] == [1]
