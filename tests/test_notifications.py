"""Teslim tarihi e-posta hatırlatmaları."""

from datetime import date, timedelta

import pytest

from taskmanager import notifications, repository

TODAY = date(2030, 3, 10)
TOMORROW = (TODAY + timedelta(days=1)).isoformat()


class FakeMailer:
    name = "fake"

    def __init__(self, fail_times=0):
        self.sent = []
        self.fail_times = fail_times

    def send(self, to, subject, body):
        if self.fail_times > 0:
            self.fail_times -= 1
            raise ConnectionError("SMTP sunucusuna bağlanılamadı")
        self.sent.append((to, subject, body))


@pytest.fixture
def mailer(app):
    fake = FakeMailer()
    app.config["MAILER"] = fake
    return fake


def make_task(client, pid, **kw):
    body = {"title": "Rapor", "priority": "Orta", "effort_points": 3, **kw}
    res = client.post(f"/api/projects/{pid}/tasks", json=body)
    assert res.status_code == 201, res.get_json()
    return res.get_json()


def run(app):
    with app.app_context():
        return notifications.send_due_reminders(TODAY)


def test_reminder_sent_one_day_before_once(app, client, setup, mailer):
    task = make_task(client, setup["pid"], assigned_person_id=setup["ayse"], due_date=TOMORROW, title="Sunum", lead_person_id=setup["ayse"])
    make_task(client, setup["pid"], assigned_person_id=setup["ayse"], due_date=(TODAY + timedelta(days=2)).isoformat())
    make_task(client, setup["pid"], assigned_person_id=setup["ayse"], due_date=TODAY.isoformat())

    summary = run(app)
    assert summary["sent"] == 1
    to, subject, body = mailer.sent[0]
    assert to == "ayse@example.com"
    assert f"#{task['task_number']}" in subject and "Sunum" in subject
    assert "Demo Proje" in body and "Yürütücü  : Ayşe" in body

    # ikinci tarama aynı hatırlatmayı tekrar göndermez
    assert run(app)["sent"] == 0
    assert len(mailer.sent) == 1

    log = client.get("/api/notifications").get_json()["items"]
    assert len(log) == 1 and log[0]["status"] == "sent" and log[0]["sent_at"]


def test_no_reminder_for_done_or_unassigned(app, client, setup, mailer):
    done = make_task(client, setup["pid"], assigned_person_id=setup["ayse"], due_date=TOMORROW)
    client.put(f"/api/tasks/{done['id']}/status", json={"status": "Tamamlandı"})
    make_task(client, setup["pid"], due_date=TOMORROW)  # atanmamış
    assert run(app)["checked"] == 0
    assert mailer.sent == []


def test_failed_send_is_logged_and_retried(app, client, setup):
    app.config["MAILER"] = fake = FakeMailer(fail_times=1)
    make_task(client, setup["pid"], assigned_person_id=setup["mehmet"], due_date=TOMORROW)

    first = run(app)
    assert first["failed"] == 1 and fake.sent == []
    item = client.get("/api/notifications").get_json()["items"][0]
    assert item["status"] == "failed" and "SMTP" in item["last_error"] and item["attempts"] == 1

    second = run(app)
    assert second["sent"] == 1 and len(fake.sent) == 1
    item = client.get("/api/notifications").get_json()["items"][0]
    assert item["status"] == "sent" and item["attempts"] == 2


def test_retry_limit(app, client, setup):
    app.config["MAILER"] = fake = FakeMailer(fail_times=99)
    app.config["REMINDER_MAX_ATTEMPTS"] = 2
    make_task(client, setup["pid"], assigned_person_id=setup["mehmet"], due_date=TOMORROW)
    assert run(app)["failed"] == 1
    assert run(app)["failed"] == 1
    assert run(app)["skipped"] == 1  # deneme hakkı bitti
    assert fake.sent == []


def test_new_due_date_gets_new_reminder(app, client, setup, mailer):
    task = make_task(client, setup["pid"], assigned_person_id=setup["ayse"], due_date=TOMORROW)
    run(app)
    later = (TODAY + timedelta(days=5))
    client.put(f"/api/tasks/{task['id']}", json={"due_date": (later + timedelta(days=1)).isoformat()})
    with app.app_context():
        notifications.send_due_reminders(later)
    assert len(mailer.sent) == 2


def test_claim_is_atomic(app, client, setup):
    task = make_task(client, setup["pid"], assigned_person_id=setup["ayse"], due_date=TOMORROW)
    with app.app_context():
        first = repository.claim_notification(task["id"], "due_reminder", TOMORROW, "a@x.com", 3)
        second = repository.claim_notification(task["id"], "due_reminder", TOMORROW, "a@x.com", 3)
    assert first is not None and second is None


def test_run_endpoint(client, setup, mailer):
    res = client.post("/api/notifications/run")
    assert res.status_code == 200 and res.get_json()["mailer"] == "fake"
