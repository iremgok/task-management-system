"""Teslim tarihi e-posta hatırlatmaları.

* Son teslim tarihine 1 gün kala, görevin atandığı kişiye e-posta gönderilir.
* Tamamlanmış ve atanmamış görevler için gönderim yapılmaz.
* Her gönderim task_notifications tablosuna kaydedilir; aynı görev + aynı teslim tarihi için
  hatırlatma yalnızca bir kez gönderilir. Başarısız gönderimler sınırlı sayıda yeniden denenir.
* Zamanlayıcı, Flask süreci içinde arka plan iş parçacığı olarak çalışır; tarayıcının açık
  olması gerekmez. Alternatif olarak `flask --app taskmanager send-reminders` komutu
  işletim sisteminin zamanlayıcısından (cron / Görev Zamanlayıcı) çağrılabilir.
"""

import logging
import smtplib
import threading
from datetime import date, timedelta
from email.message import EmailMessage

import click
from flask import current_app

from . import repository as repo

KIND_DUE_REMINDER = "due_reminder"
logger = logging.getLogger("taskmanager.notifications")


# ----------------------------------------------------------------- mailers
class ConsoleMailer:
    """SMTP yapılandırılmamışsa kullanılır: e-postayı göndermek yerine log'a yazar."""

    name = "console"

    def send(self, to, subject, body):
        logger.info("[E-POSTA (konsol modu)] Kime: %s | Konu: %s\n%s", to, subject, body)


class SmtpMailer:
    name = "smtp"

    def __init__(self, host, port, username, password, use_tls, use_ssl, sender, timeout=15):
        self.host, self.port = host, port
        self.username, self.password = username, password
        self.use_tls, self.use_ssl = use_tls, use_ssl
        self.sender, self.timeout = sender, timeout

    def send(self, to, subject, body):
        msg = EmailMessage()
        msg["From"] = self.sender
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)
        smtp_class = smtplib.SMTP_SSL if self.use_ssl else smtplib.SMTP
        with smtp_class(self.host, self.port, timeout=self.timeout) as smtp:
            if self.use_tls and not self.use_ssl:
                smtp.starttls()
            if self.username:
                smtp.login(self.username, self.password)
            smtp.send_message(msg)


def get_mailer():
    cfg = current_app.config
    if cfg.get("MAILER") is not None:  # testlerde sahte gönderici enjekte edilir
        return cfg["MAILER"]
    if cfg.get("SMTP_HOST"):
        return SmtpMailer(
            cfg["SMTP_HOST"], cfg["SMTP_PORT"], cfg.get("SMTP_USERNAME"), cfg.get("SMTP_PASSWORD"),
            cfg["SMTP_USE_TLS"], cfg["SMTP_USE_SSL"], cfg["MAIL_FROM"],
        )
    return ConsoleMailer()


# ---------------------------------------------------------------- messages
def build_reminder(task):
    due = date.fromisoformat(task["due_date"]).strftime("%d.%m.%Y")
    subject = f"Hatırlatma: {task['project_name']} #{task['task_number']} \"{task['title']}\" teslim tarihi yarın ({due})"
    lines = [
        f"Merhaba {task['person_name']},",
        "",
        f"Size atanmış olan aşağıdaki görevin son teslim tarihi yarın ({due}).",
        "",
        f"Görev     : #{task['task_number']} {task['title']}",
        f"Proje     : {task['project_name']}",
        f"Yürütücü  : {task.get('lead_person_name') or '-'}",
        f"Durum     : {task['status']}",
        f"Önem      : {task['priority']}",
        f"Etiket    : {task['tag']}",
        f"Puan      : {task['effort_points']}",
    ]
    if task.get("description"):
        lines += ["", "Açıklama:", task["description"]]
    if task.get("note"):
        lines += ["", "Not:", task["note"]]
    lines += ["", "Bu e-posta TaskFlow tarafından otomatik olarak gönderilmiştir."]
    return subject, "\n".join(lines)


# -------------------------------------------------- generic notifications
def _deliver(kind, to, subject, body):
    """E-postayı gönderir ve sonucu mail_log tablosuna yazar. Hiçbir hata dışarı sızmaz."""
    mailer = get_mailer()
    try:
        mailer.send(to, subject, body)
    except Exception as exc:  # noqa: BLE001 - gönderim hatası uygulamayı asla düşürmemeli
        error = f"{type(exc).__name__}: {exc}"[:500]
        logger.error("E-posta gönderilemedi (%s) -> %s: %s", kind, to, error)
        status = "failed"
    else:
        logger.info("E-posta gönderildi (%s) -> %s | %s", kind, to, subject)
        status, error = "sent", None
    try:
        repo.log_mail(kind, to, subject, status, mailer.name, error)
    except Exception:  # noqa: BLE001
        logger.exception("E-posta kaydı yazılamadı")
    return status


def send_mail(kind, to, subject, body):
    """Bilgilendirme e-postası gönderir.

    MAIL_ASYNC açıksa (varsayılan; testlerde kapalı) gönderim arka plan iş parçacığında yapılır,
    böylece yavaş bir SMTP sunucusu API isteğini bekletmez. SMTP ayarlı değilse e-posta log'a yazılır
    (konsol modu); SMTP hatası olursa kaydedilir ve uygulama çalışmaya devam eder.
    """
    if not to:
        return None
    app = current_app._get_current_object()
    if not app.config.get("MAIL_ASYNC", True):
        return _deliver(kind, to, subject, body)

    def worker():
        with app.app_context():
            _deliver(kind, to, subject, body)

    threading.Thread(target=worker, name=f"mail-{kind}", daemon=True).start()
    return "queued"


def notify_membership(person, project, action, actor, role=None):
    """Projeye eklenen / projeden çıkarılan kişiye bilgilendirme e-postası."""
    added = action == "added"
    subject = (f"\"{project['name']}\" projesine eklendiniz" if added
               else f"\"{project['name']}\" projesinden çıkarıldınız")
    lines = [
        f"Merhaba {person['name']},",
        "",
        (f"{actor['name']} sizi \"{project['name']}\" projesine {role or 'Üye'} olarak ekledi."
         if added else f"{actor['name']} sizi \"{project['name']}\" projesinden çıkardı."),
        "",
        f"Proje     : {project['name']}",
        f"Proje türü: {project.get('project_type') or '-'}",
        f"İşlem     : {'Projeye eklenme' if added else 'Projeden çıkarılma'}",
        f"İşlemi yapan: {actor['name']} <{actor['email']}>",
    ]
    if added:
        lines += ["", "Projeyi TaskFlow'da \"Üzerimdeki Projeler\" ekranında görebilirsiniz."]
    else:
        lines += ["", "Bu projedeki görev atamalarınız kaldırıldı; geçmiş kayıtlar korunur."]
    lines += ["", "Bu e-posta TaskFlow tarafından otomatik olarak gönderilmiştir."]
    return send_mail("member_added" if added else "member_removed", person["email"], subject, "\n".join(lines))


def notify_event_invite(person, event, organizer):
    when = f"{event['start_at'].replace('T', ' ')} – {event['end_at'][11:]}"
    subject = f"Davet: {event['title']} ({when})"
    lines = [
        f"Merhaba {person['name']},",
        "",
        f"{organizer['name']} sizi bir {event['kind'].lower()}ya davet etti." if event["kind"] == "Toplantı"
        else f"{organizer['name']} sizi bir etkinliğe davet etti.",
        "",
        f"Başlık : {event['title']}",
        f"Zaman  : {when}",
        f"Proje  : {event.get('project_name') or '-'}",
        f"Yer    : {event.get('location') or '-'}",
    ]
    if event.get("description"):
        lines += ["", event["description"]]
    lines += ["", "Daveti TaskFlow > Takvim ekranından yanıtlayabilirsiniz.",
              "", "Bu e-posta TaskFlow tarafından otomatik olarak gönderilmiştir."]
    return send_mail("event_invite", person["email"], subject, "\n".join(lines))


# --------------------------------------------------------------- sending
def send_due_reminders(today=None):
    """Yarın teslim edilecek görevler için hatırlatma gönderir ve özet döner."""
    today = today or date.today()
    due_date = (today + timedelta(days=1)).isoformat()
    mailer = get_mailer()
    max_attempts = current_app.config["REMINDER_MAX_ATTEMPTS"]
    summary = {"due_date": due_date, "mailer": mailer.name, "checked": 0, "sent": 0, "failed": 0, "skipped": 0}

    for task in repo.due_reminder_candidates(due_date):
        summary["checked"] += 1
        notification_id = repo.claim_notification(
            task["id"], KIND_DUE_REMINDER, task["due_date"], task["email"], max_attempts
        )
        if notification_id is None:  # zaten gönderilmiş / deneme hakkı bitmiş / başka süreç gönderiyor
            summary["skipped"] += 1
            continue
        subject, body = build_reminder(task)
        try:
            mailer.send(task["email"], subject, body)
        except Exception as exc:  # noqa: BLE001 - her türlü gönderim hatası kaydedilmeli
            error = f"{type(exc).__name__}: {exc}"[:500]
            repo.mark_notification(notification_id, "failed", error)
            summary["failed"] += 1
            logger.error("Hatırlatma gönderilemedi: %s #%s -> %s (%s)", task["project_name"], task["task_number"], task["email"], error)
        else:
            repo.mark_notification(notification_id, "sent")
            summary["sent"] += 1
            logger.info("Hatırlatma gönderildi: %s #%s -> %s", task["project_name"], task["task_number"], task["email"])

    if summary["checked"]:
        logger.info("Hatırlatma taraması tamamlandı: %s", summary)
    return summary


# -------------------------------------------------------------- scheduler
class ReminderScheduler:
    """Belirli aralıklarla send_due_reminders() çalıştıran arka plan iş parçacığı."""

    def __init__(self, app, interval_seconds):
        self.app = app
        self.interval = max(10, int(interval_seconds))
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="reminder-scheduler", daemon=True)

    def start(self):
        self._thread.start()
        logger.info("Hatırlatma zamanlayıcısı başladı (her %s saniyede bir).", self.interval)
        return self

    def stop(self):
        self._stop.set()

    def run_once(self):
        try:
            with self.app.app_context():
                send_due_reminders()
        except Exception:  # noqa: BLE001 - zamanlayıcı hiçbir hatada durmamalı
            logger.exception("Hatırlatma taraması sırasında beklenmeyen hata")

    def _run(self):
        self.run_once()
        while not self._stop.wait(self.interval):
            self.run_once()


def start_scheduler(app):
    if "reminder_scheduler" in app.extensions:
        return app.extensions["reminder_scheduler"]
    scheduler = ReminderScheduler(app, app.config["REMINDER_INTERVAL_SECONDS"]).start()
    app.extensions["reminder_scheduler"] = scheduler
    return scheduler


# ------------------------------------------------------------------- CLI
@click.command("send-reminders")
@click.option("--date", "today_str", default=None, help="Bugün kabul edilecek tarih (YYYY-AA-GG), test için.")
def send_reminders_command(today_str):
    """Teslim tarihi yarın olan görevler için hatırlatmaları bir kez gönderir."""
    today = date.fromisoformat(today_str) if today_str else None
    click.echo(send_due_reminders(today))


def init_app(app):
    app.cli.add_command(send_reminders_command)
