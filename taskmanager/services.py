"""İş mantığı katmanı: iş kurallarının doğrulanması ve hesaplamalar."""

import re
import sqlite3

from . import repository as repo

PRIORITIES = ("Düşük", "Orta", "Yüksek")
STATUSES = ("Yapılacak", "Devam Ediyor", "Tamamlandı")
EFFORT_POINTS = (1, 2, 3, 5, 8, 13)

PROJECT_NAME_MAX = 100
TASK_TITLE_MAX = 150
PERSON_NAME_MAX = 100
EMAIL_MAX = 254
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ServiceError(Exception):
    """İş kuralı ihlali. HTTP durum kodunu da taşır."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


# ----------------------------------------------------------------- helpers
def clean_text(value, field, max_len, min_len=1):
    """Baştaki/sondaki boşlukları temizler, sonra uzunluğu doğrular."""
    if value is None or not isinstance(value, str):
        raise ServiceError(f"{field} zorunludur.")
    cleaned = value.strip()
    if len(cleaned) < min_len:
        raise ServiceError(f"{field} boş olamaz.")
    if len(cleaned) > max_len:
        raise ServiceError(f"{field} en fazla {max_len} karakter olabilir.")
    return cleaned


def parse_id(value, field):
    """Pozitif tam sayı kimlik bekler (bool kabul edilmez)."""
    if isinstance(value, bool):
        raise ServiceError(f"{field} geçersiz.")
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if not isinstance(value, int) or value <= 0:
        raise ServiceError(f"{field} geçersiz.")
    return value


def parse_optional_person_id(value):
    """None / boş metin -> atanmamış (None)."""
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return None
    return parse_id(value, "Atanan kişi")


def parse_effort(value):
    if isinstance(value, bool):
        raise ServiceError("İş yükü puanı geçersiz.")
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if value is None:
        raise ServiceError("İş yükü puanı zorunludur.")
    if not isinstance(value, int) or value not in EFFORT_POINTS:
        allowed = ", ".join(str(p) for p in EFFORT_POINTS)
        raise ServiceError(f"İş yükü puanı yalnızca şu değerlerden biri olabilir: {allowed}.")
    return value


def require_project(project_id):
    project = repo.get_project(project_id)
    if project is None:
        raise ServiceError("Proje bulunamadı.", 404)
    return project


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
        raise ServiceError("Atanmak istenen kişi bulunamadı.", 404)
    if not repo.is_member(project_id, person_id):
        raise ServiceError("Görev yalnızca projenin üyelerinden birine atanabilir.")


# ---------------------------------------------------------------- projects
def list_projects():
    return repo.list_projects()


def create_project(payload):
    name = clean_text(payload.get("name"), "Proje adı", PROJECT_NAME_MAX)
    project_id = repo.insert_project(name)
    return repo.get_project(project_id)


def get_project(project_id):
    return require_project(project_id)


# ------------------------------------------------------------------ people
def list_people():
    return repo.list_people()


def create_person(payload):
    name = clean_text(payload.get("name"), "Kişi adı", PERSON_NAME_MAX)
    email = clean_text(payload.get("email"), "E-posta", EMAIL_MAX).lower()
    if not EMAIL_RE.match(email):
        raise ServiceError("Geçerli bir e-posta adresi giriniz.")
    try:
        person_id = repo.insert_person(name, email)
    except sqlite3.IntegrityError:
        raise ServiceError("Bu e-posta adresi zaten kayıtlı.", 409)
    return repo.get_person(person_id)


# ----------------------------------------------------------------- members
def list_members(project_id):
    require_project(project_id)
    return repo.list_members(project_id)


def add_member(project_id, payload):
    require_project(project_id)
    person_id = parse_id(payload.get("person_id"), "Kişi")
    person = repo.get_person(person_id)
    if person is None:
        raise ServiceError("Kişi bulunamadı.", 404)
    try:
        # Mükerrer üyelik veritabanındaki UNIQUE(project_id, person_id) kısıtı ile engellenir.
        repo.insert_member(project_id, person_id)
    except sqlite3.IntegrityError:
        raise ServiceError(f"{person['name']} bu projeye zaten üye.", 409)
    return person


# ------------------------------------------------------------------- tasks
def create_task(project_id, payload):
    require_project(project_id)
    title = clean_text(payload.get("title"), "Görev başlığı", TASK_TITLE_MAX)

    priority = payload.get("priority")
    if priority not in PRIORITIES:
        raise ServiceError("Önem derecesi 'Düşük', 'Orta' veya 'Yüksek' olmalıdır.")

    effort = parse_effort(payload.get("effort_points"))
    assignee = parse_optional_person_id(payload.get("assigned_person_id"))
    ensure_assignable(project_id, assignee)

    try:
        task_id = repo.insert_task(project_id, title, priority, effort, assignee)
    except sqlite3.IntegrityError as exc:
        raise ServiceError(f"Görev kaydedilemedi: {exc}")
    return repo.get_task(task_id)


def update_task_status(task_id, payload):
    require_task(task_id)
    status = payload.get("status")
    if status not in STATUSES:
        raise ServiceError("Durum 'Yapılacak', 'Devam Ediyor' veya 'Tamamlandı' olmalıdır.")
    repo.update_task_status(task_id, status)
    return repo.get_task(task_id)


def update_task_assignee(task_id, payload):
    task = require_task(task_id)
    if "assigned_person_id" not in payload:
        raise ServiceError("assigned_person_id alanı gönderilmelidir (atanmamış için null).")
    assignee = parse_optional_person_id(payload.get("assigned_person_id"))
    ensure_assignable(task["project_id"], assignee)
    repo.update_task_assignee(task_id, assignee)
    return repo.get_task(task_id)


# ---------------------------------------------------------------- workload
def project_board(project_id):
    """Projenin görevleri ve açık iş yükü özeti.

    Açık iş yükü = 'Yapılacak' + 'Devam Ediyor' durumundaki görevlerin puan toplamı.
    'Tamamlandı' görevler dahil edilmez. Her görev en fazla bir kişiye atanır,
    bu yüzden puanın tamamı atanan kişiye yazılır.
    """
    project = require_project(project_id)
    members = repo.member_open_workloads(project_id)
    unassigned = repo.unassigned_open_workload(project_id)
    total_open = sum(m["open_points"] for m in members) + unassigned["open_points"]
    return {
        "project": project,
        "tasks": repo.list_tasks(project_id),
        "workload": {
            "members": members,
            "unassigned_open_points": unassigned["open_points"],
            "unassigned_open_task_count": unassigned["open_task_count"],
            "total_open_points": total_open,
        },
    }
