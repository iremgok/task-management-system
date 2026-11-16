"""İş mantığı katmanı: iş kurallarının doğrulanması ve hesaplamalar."""

import re
import sqlite3
from datetime import date

from . import repository as repo

PRIORITIES = ("Düşük", "Orta", "Yüksek")
STATUSES = ("Yapılacak", "Devam Ediyor", "Tamamlandı")
EFFORT_POINTS = (1, 2, 3, 5, 8, 13)
TAGS = ("FEATURE", "FIX", "BUG", "IMPROVEMENT", "RESEARCH", "DOCUMENTATION")

PROJECT_NAME_MAX = 100
TASK_TITLE_MAX = 150
TASK_DESCRIPTION_MAX = 2000
TASK_NOTE_MAX = 1000
PERSON_NAME_MAX = 100
EMAIL_MAX = 254

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^\+?[0-9\s\-()]{7,20}$")
PHONE_DIGITS = (10, 15)


class ServiceError(Exception):
    """İş kuralı ihlali. HTTP durum kodunu ve (varsa) hatalı alanı taşır."""

    def __init__(self, message, status=400, field=None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.field = field


def today():
    return date.today()


# ----------------------------------------------------------------- helpers
def clean_text(value, label, max_len, *, field=None, required=True):
    """Baştaki/sondaki boşlukları temizler, sonra uzunluğu doğrular."""
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise ServiceError(f"{label} metin olmalıdır.", field=field)
    cleaned = value.strip()
    if required and not cleaned:
        raise ServiceError(f"{label} boş olamaz.", field=field)
    if len(cleaned) > max_len:
        raise ServiceError(f"{label} en fazla {max_len} karakter olabilir.", field=field)
    return cleaned


def parse_id(value, label, field=None):
    """Pozitif tam sayı kimlik bekler (bool kabul edilmez)."""
    if isinstance(value, bool):
        raise ServiceError(f"{label} geçersiz.", field=field)
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if not isinstance(value, int) or value <= 0:
        raise ServiceError(f"{label} geçersiz.", field=field)
    return value


def parse_optional_person_id(value):
    """None / boş metin -> atanmamış (None)."""
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return None
    return parse_id(value, "Atanan kişi", field="assigned_person_id")


def parse_effort(value):
    if isinstance(value, bool):
        raise ServiceError("İş yükü puanı geçersiz.", field="effort_points")
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if value is None:
        raise ServiceError("İş yükü puanı zorunludur.", field="effort_points")
    if not isinstance(value, int) or value not in EFFORT_POINTS:
        allowed = ", ".join(str(p) for p in EFFORT_POINTS)
        raise ServiceError(f"İş yükü puanı yalnızca şu değerlerden biri olabilir: {allowed}.", field="effort_points")
    return value


def parse_due_date(value):
    """'YYYY-MM-DD' veya boş (None)."""
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return None
    if not isinstance(value, str):
        raise ServiceError("Son teslim tarihi YYYY-AA-GG biçiminde olmalıdır.", field="due_date")
    text = value.strip()
    try:
        parsed = date.fromisoformat(text)
    except ValueError:
        raise ServiceError("Son teslim tarihi geçerli bir tarih olmalıdır (YYYY-AA-GG).", field="due_date")
    if len(text) != 10 or not 2000 <= parsed.year <= 2100:
        raise ServiceError("Son teslim tarihi geçerli bir tarih olmalıdır (YYYY-AA-GG).", field="due_date")
    return parsed.isoformat()


def parse_phone(value):
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return None
    if not isinstance(value, str):
        raise ServiceError("Telefon numarası geçersiz.", field="phone")
    phone = re.sub(r"\s+", " ", value.strip())
    digits = sum(ch.isdigit() for ch in phone)
    if not PHONE_RE.match(phone) or not PHONE_DIGITS[0] <= digits <= PHONE_DIGITS[1]:
        raise ServiceError(
            "Telefon numarası 10-15 haneli olmalı; yalnızca rakam, boşluk, '+', '-' ve parantez içerebilir.",
            field="phone",
        )
    return phone


def require_project(project_id):
    project = repo.get_project(project_id)
    if project is None:
        raise ServiceError("Proje bulunamadı.", 404)
    return project


def require_person(person_id):
    person = repo.get_person(person_id)
    if person is None:
        raise ServiceError("Kişi bulunamadı.", 404)
    return person


def require_task(task_id):
    task = repo.get_task(task_id)
    if task is None:
        raise ServiceError("Görev bulunamadı.", 404)
    return task


def ensure_assignable(project_id, person_id):
    """Atanacak kişi var olmalı ve projenin üyesi olmalı (None = atanmamış, serbest)."""
    if person_id is None:
        return
    if repo.get_person(person_id) is None:
        raise ServiceError("Atanmak istenen kişi bulunamadı.", 404, field="assigned_person_id")
    if not repo.is_member(project_id, person_id):
        raise ServiceError("Görev yalnızca projenin üyelerinden birine atanabilir.", field="assigned_person_id")


# ---------------------------------------------------------------- projects
def list_projects():
    return repo.list_projects()


def _clean_project_name(payload):
    return clean_text(payload.get("name"), "Proje adı", PROJECT_NAME_MAX, field="name")


def create_project(payload):
    project_id = repo.insert_project(_clean_project_name(payload))
    return repo.get_project(project_id)


def get_project(project_id):
    return require_project(project_id)


def update_project(project_id, payload):
    require_project(project_id)
    repo.update_project(project_id, _clean_project_name(payload))
    return repo.get_project(project_id)


def delete_project(project_id):
    project = require_project(project_id)
    result = repo.delete_project(project_id)
    return {"project": project, **result}


# ------------------------------------------------------------------ people
def list_people():
    return repo.list_people()


def _clean_person(payload):
    name = clean_text(payload.get("name"), "Ad Soyad", PERSON_NAME_MAX, field="name")
    # E-posta yalnızca trim edilir; büyük/küçük harf korunur (benzersizlik harfe duyarlı).
    email = clean_text(payload.get("email"), "E-posta", EMAIL_MAX, field="email")
    if not EMAIL_RE.match(email):
        raise ServiceError("Geçerli bir e-posta adresi giriniz (ör. ad@alanadi.com).", field="email")
    phone = parse_phone(payload.get("phone"))
    return name, email, phone


def _duplicate_email_error():
    return ServiceError("Bu e-posta adresi zaten kayıtlı.", 409, field="email")


def create_person(payload):
    name, email, phone = _clean_person(payload)
    try:
        person_id = repo.insert_person(name, email, phone)
    except sqlite3.IntegrityError:
        raise _duplicate_email_error()
    return repo.get_person(person_id)


def update_person(person_id, payload):
    current = require_person(person_id)
    merged = {**current, **{k: v for k, v in payload.items() if k in ("name", "email", "phone")}}
    name, email, phone = _clean_person(merged)
    try:
        repo.update_person(person_id, name, email, phone)
    except sqlite3.IntegrityError:
        raise _duplicate_email_error()
    return repo.get_person(person_id)


def delete_person(person_id):
    person = require_person(person_id)
    return {"person": person, **repo.delete_person(person_id)}


# ----------------------------------------------------------------- members
def list_members(project_id):
    require_project(project_id)
    return repo.list_members(project_id)


def add_member(project_id, payload):
    require_project(project_id)
    person_id = parse_id(payload.get("person_id"), "Kişi", field="person_id")
    person = require_person(person_id)
    try:
        # Mükerrer üyelik veritabanındaki UNIQUE(project_id, person_id) kısıtı ile engellenir.
        repo.insert_member(project_id, person_id)
    except sqlite3.IntegrityError:
        raise ServiceError(f"{person['name']} bu projeye zaten üye.", 409, field="person_id")
    return person


def remove_member(project_id, person_id):
    require_project(project_id)
    person = require_person(person_id)
    if not repo.is_member(project_id, person_id):
        raise ServiceError(f"{person['name']} bu projenin üyesi değil.", 404)
    unassigned = repo.remove_member(project_id, person_id)
    return {"person": person, "unassigned_tasks": unassigned}


# ------------------------------------------------------------------- tasks
_TASK_DEFAULTS = {"description": "", "note": "", "tag": "FEATURE", "due_date": None, "assigned_person_id": None}


def _ensure_not_past(due_date):
    if due_date is not None and due_date < today().isoformat():
        raise ServiceError("Son teslim tarihi bugünden önce olamaz.", field="due_date")


def _clean_task_fields(project_id, data):
    """Bir görevin düzenlenebilir alanlarının tamamını doğrular ve temizlenmiş halini döner."""
    priority = data.get("priority")
    if priority not in PRIORITIES:
        raise ServiceError("Önem derecesi 'Düşük', 'Orta' veya 'Yüksek' olmalıdır.", field="priority")
    tag = data.get("tag")
    if tag not in TAGS:
        raise ServiceError(f"Etiket şunlardan biri olmalıdır: {', '.join(TAGS)}.", field="tag")

    fields = {
        "title": clean_text(data.get("title"), "Görev başlığı", TASK_TITLE_MAX, field="title"),
        "description": clean_text(data.get("description"), "Görev açıklaması", TASK_DESCRIPTION_MAX,
                                  field="description", required=False),
        "note": clean_text(data.get("note"), "Görev notu", TASK_NOTE_MAX, field="note", required=False),
        "priority": priority,
        "tag": tag,
        "effort_points": parse_effort(data.get("effort_points")),
        "due_date": parse_due_date(data.get("due_date")),
        "assigned_person_id": parse_optional_person_id(data.get("assigned_person_id")),
    }
    ensure_assignable(project_id, fields["assigned_person_id"])
    return fields


def create_task(project_id, payload):
    require_project(project_id)
    fields = _clean_task_fields(project_id, {**_TASK_DEFAULTS, **payload})
    _ensure_not_past(fields["due_date"])
    try:
        # Yeni görev her zaman 'Yapılacak' durumunda başlar; istemcinin gönderdiği durum yok sayılır.
        task_id = repo.insert_task(
            project_id, fields["title"], fields["priority"], fields["effort_points"], fields["assigned_person_id"],
            description=fields["description"], note=fields["note"], tag=fields["tag"], due_date=fields["due_date"],
        )
    except sqlite3.IntegrityError as exc:
        raise ServiceError(f"Görev kaydedilemedi: {exc}")
    return repo.get_task(task_id)


def update_task(task_id, payload):
    """Kısmi güncelleme: yalnızca gönderilen alanlar değişir, sonuç bütün olarak doğrulanır."""
    task = require_task(task_id)
    editable = {k: payload[k] for k in repo.TASK_EDITABLE_COLUMNS if k in payload}
    fields = _clean_task_fields(task["project_id"], {**task, **editable})
    if fields["due_date"] != task["due_date"]:  # geçmiş tarihli mevcut görev aynen kaydedilebilir
        _ensure_not_past(fields["due_date"])
    repo.update_task(task_id, fields)
    if "status" in payload:
        _set_status(task_id, payload["status"])
    return repo.get_task(task_id)


def delete_task(task_id):
    task = require_task(task_id)
    repo.delete_task(task_id)
    return task


def _set_status(task_id, status):
    if status not in STATUSES:
        raise ServiceError("Durum 'Yapılacak', 'Devam Ediyor' veya 'Tamamlandı' olmalıdır.", field="status")
    repo.update_task_status(task_id, status)


def update_task_status(task_id, payload):
    require_task(task_id)
    _set_status(task_id, payload.get("status"))
    return repo.get_task(task_id)


def update_task_assignee(task_id, payload):
    task = require_task(task_id)
    if "assigned_person_id" not in payload:
        raise ServiceError("assigned_person_id alanı gönderilmelidir (atanmamış için null).")
    assignee = parse_optional_person_id(payload.get("assigned_person_id"))
    ensure_assignable(task["project_id"], assignee)
    repo.update_task_assignee(task_id, assignee)
    return repo.get_task(task_id)


# ------------------------------------------------------------ board/stats
def project_board(project_id):
    """Projenin görevleri, üye istatistikleri ve pano özet sayıları.

    * stats: açık / devam eden / tamamlanan / atanmamış (açık) görev SAYILARI.
    * members: her üyenin toplam görev, kazanılan puan (tamamlanan görevlerin puanı),
      tamamlanan, devam eden, geciken (teslim tarihi geçmiş ve tamamlanmamış) görev sayıları
      ve açık iş yükü (tamamlanmamış görev puanları toplamı).
    * workload: açık iş yükü puan özeti (ilk sürümle uyumluluk için korunur).
    """
    project = require_project(project_id)
    today_iso = today().isoformat()
    members = repo.member_stats(project_id, today_iso)
    stats = repo.project_stats(project_id, today_iso)
    return {
        "project": project,
        "today": today_iso,
        "tasks": repo.list_tasks(project_id),
        "members": members,
        "stats": stats,
        "workload": {
            "members": [
                {"person_id": m["id"], "name": m["name"],
                 "open_points": m["open_points"], "open_task_count": m["open_task_count"]}
                for m in members
            ],
            "unassigned_open_points": stats["unassigned_open_points"],
            "unassigned_open_task_count": stats["unassigned_open_count"],
            "total_open_points": stats["open_points"],
        },
    }
