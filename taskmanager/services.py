"""İş mantığı katmanı: iş kuralları, doğrulama, yetki kontrolü ve hesaplamalar.

Yetki modeli
* Sistem rolü: 'admin' kullanıcı ekler / düzenler (kişi yönetimi). 'member' sıradan kullanıcıdır.
* Proje rolü: 'Yürütücü' projeyi düzenler, üyeleri ve rolleri yönetir, görev yürütücüsü olabilir.
  'Üye' görevleri görür, oluşturur, düzenler, taşır ve siler.
* Kullanıcı YALNIZCA üyesi olduğu projeleri ve bu projelerin görevlerini görebilir. Üyesi olmadığı
  bir projeye erişim denemesi 404 döner (projenin varlığı bile açığa çıkmaz).
* Bu sürümde proje ve kişi silme yoktur; yalnızca görev silinebilir.
"""

import os
import re
import sqlite3
import time
from datetime import date

from flask import current_app

from . import repository as repo

PRIORITIES = ("Düşük", "Orta", "Yüksek")
STATUSES = ("Yapılacak", "Devam Ediyor", "Tamamlandı")
EFFORT_POINTS = (1, 2, 3, 5, 8, 13)
TAGS = ("FEATURE", "FIX", "BUG", "IMPROVEMENT", "RESEARCH", "DOCUMENTATION")
PROJECT_ROLES = (repo.LEAD, repo.MEMBER)
SYSTEM_ROLES = ("admin", "member")

PROJECT_NAME_MAX = 100
TASK_TITLE_MAX = 150
TASK_DESCRIPTION_MAX = 2000
TASK_NOTE_MAX = 1000
PERSON_NAME_MAX = 100
EMAIL_MAX = 254
AVATAR_MAX_BYTES = 2 * 1024 * 1024

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^\+?[0-9\s\-()]{7,20}$")
PHONE_DIGITS = (10, 15)


class ServiceError(Exception):
    """İş kuralı / yetki ihlali. HTTP durum kodunu ve (varsa) hatalı alanı taşır."""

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


def parse_optional_id(value, label, field):
    """None / boş metin -> None."""
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return None
    return parse_id(value, label, field=field)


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


# ------------------------------------------------------------- authorization
def require_admin(user):
    if user["role"] != "admin":
        raise ServiceError("Bu işlem için yönetici yetkisi gerekir.", 403)


def require_member(project_id, user):
    """Projeyi ve kullanıcının proje rolünü döner. Üye değilse proje 'yok' kabul edilir (404)."""
    project = repo.get_project(project_id)
    role = repo.member_role(project_id, user["id"]) if project else None
    if project is None or role is None:
        raise ServiceError("Proje bulunamadı.", 404)
    return {**project, "my_role": role}


def require_lead(project_id, user):
    project = require_member(project_id, user)
    if project["my_role"] != repo.LEAD:
        raise ServiceError("Bu işlem için projenin Yürütücüsü olmalısınız.", 403)
    return project


def require_person(person_id):
    person = repo.get_person(person_id)
    if person is None:
        raise ServiceError("Kişi bulunamadı.", 404)
    return person


def require_task(task_id, user):
    task = repo.get_task(task_id)
    if task is None or not repo.is_member(task["project_id"], user["id"]):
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


def ensure_lead_candidate(project_id, person_id):
    """Görev yürütücüsü, projede 'Yürütücü' rolündeki bir üye olmalıdır (None = belirtilmemiş)."""
    if person_id is None:
        return
    if repo.member_role(project_id, person_id) != repo.LEAD:
        raise ServiceError("Görev yürütücüsü, projede Yürütücü rolündeki kişilerden biri olmalıdır.",
                           field="lead_person_id")


# ---------------------------------------------------------------- projects
def list_projects(user):
    return repo.list_projects_for_user(user["id"])


def _clean_project_name(payload):
    return clean_text(payload.get("name"), "Proje adı", PROJECT_NAME_MAX, field="name")


def create_project(payload, user):
    """Projeyi oluşturan kişi otomatik olarak projenin Yürütücüsü olur."""
    project_id = repo.insert_project(_clean_project_name(payload), creator_id=user["id"])
    return require_member(project_id, user)


def get_project(project_id, user):
    return require_member(project_id, user)


def update_project(project_id, payload, user):
    require_lead(project_id, user)
    repo.update_project(project_id, _clean_project_name(payload))
    return require_member(project_id, user)


# ------------------------------------------------------------------ people
def list_people(user):
    return repo.list_people()


def _clean_person(payload):
    name = clean_text(payload.get("name"), "Ad Soyad", PERSON_NAME_MAX, field="name")
    # E-posta yalnızca trim edilir; büyük/küçük harf korunur (benzersizlik harfe duyarlı).
    email = clean_text(payload.get("email"), "E-posta", EMAIL_MAX, field="email")
    if not EMAIL_RE.match(email):
        raise ServiceError("Geçerli bir e-posta adresi giriniz (ör. ad@alanadi.com).", field="email")
    phone = parse_phone(payload.get("phone"))
    return name, email, phone


def _parse_system_role(value):
    if value not in SYSTEM_ROLES:
        raise ServiceError("Rol 'admin' veya 'member' olmalıdır.", field="role")
    return value


def _duplicate_email_error():
    return ServiceError("Bu e-posta adresi zaten kayıtlı.", 409, field="email")


def _insert_account(payload, role):
    from .auth import hash_password, validate_password  # döngüsel import'u önler

    name, email, phone = _clean_person(payload)
    password = validate_password(payload.get("password"))
    try:
        person_id = repo.insert_person(name, email, phone, password_hash=hash_password(password), role=role)
    except sqlite3.IntegrityError:
        raise _duplicate_email_error()
    return repo.get_person(person_id)


def register(payload):
    """Giriş ekranından hesap oluşturma. Sistemde hiç yönetici yoksa ilk hesap yönetici olur."""
    if not current_app.config.get("ALLOW_REGISTRATION", True):
        raise ServiceError("Yeni hesap oluşturma kapalı. Yöneticinize başvurun.", 403)
    role = "admin" if repo.count_admins() == 0 else "member"
    return _insert_account(payload, role)


def create_person(payload, user):
    """Yönetici: yeni kullanıcı hesabı (ad soyad, e-posta, telefon, şifre, rol)."""
    require_admin(user)
    return _insert_account(payload, _parse_system_role(payload.get("role", "member")))


def update_person(person_id, payload, user):
    """Yönetici: herhangi bir kişinin bilgilerini, rolünü ve (isteğe bağlı) şifresini günceller."""
    from .auth import hash_password, validate_password

    require_admin(user)
    current = require_person(person_id)
    merged = {**current, **{k: v for k, v in payload.items() if k in ("name", "email", "phone")}}
    name, email, phone = _clean_person(merged)
    role = _parse_system_role(payload.get("role", current["role"]))
    if person_id == user["id"] and role != "admin":
        raise ServiceError("Kendi yönetici yetkinizi kaldıramazsınız.", field="role")
    new_password = payload.get("password")
    if new_password:
        validate_password(new_password)
    try:
        repo.update_person(person_id, name, email, phone, role=role)
    except sqlite3.IntegrityError:
        raise _duplicate_email_error()
    if new_password:
        repo.set_password(person_id, hash_password(new_password))
    return repo.get_person(person_id)


# --------------------------------------------------------------- my account
def update_me(user, payload):
    merged = {**user, **{k: v for k, v in payload.items() if k in ("name", "email", "phone")}}
    name, email, phone = _clean_person(merged)
    try:
        repo.update_person(user["id"], name, email, phone)
    except sqlite3.IntegrityError:
        raise _duplicate_email_error()
    return repo.get_person(user["id"])


def change_password(user, payload):
    """Mevcut şifre doğrulanır; yeni şifre kurallara uymalıdır. Yeni oturum sürümünü döner."""
    from .auth import hash_password, validate_password, verify_password

    state = repo.get_auth_state(user["id"])
    if not verify_password(state["password_hash"], payload.get("current_password") or ""):
        raise ServiceError("Mevcut şifre hatalı.", field="current_password")
    new_password = validate_password(payload.get("new_password"), field="new_password")
    if verify_password(state["password_hash"], new_password):
        raise ServiceError("Yeni şifre mevcut şifreden farklı olmalıdır.", field="new_password")
    return repo.set_password(user["id"], hash_password(new_password))


def _avatar_dir():
    """Profil fotoğrafları veritabanı dosyasının yanındaki avatars/ klasöründe tutulur
    (AVATAR_DIR ile değiştirilebilir). Böylece test veritabanları gerçek fotoğraflara dokunmaz."""
    path = current_app.config.get("AVATAR_DIR") or os.path.join(
        os.path.dirname(os.path.abspath(current_app.config["DATABASE"])), "avatars")
    os.makedirs(path, exist_ok=True)
    return path


def sniff_image(data):
    """Dosya içeriğinden (uzantıdan değil) görsel türünü tespit eder."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return None


def save_avatar(user, file_storage):
    if file_storage is None:
        raise ServiceError("Bir görsel dosyası seçiniz.", field="avatar")
    data = file_storage.read(AVATAR_MAX_BYTES + 1)
    if len(data) > AVATAR_MAX_BYTES:
        raise ServiceError("Profil fotoğrafı en fazla 2 MB olabilir.", field="avatar")
    if not data or sniff_image(data) is None:
        raise ServiceError("Yalnızca PNG, JPEG, WEBP veya GIF görseller yüklenebilir.", field="avatar")
    with open(os.path.join(_avatar_dir(), f"{user['id']}.img"), "wb") as fh:
        fh.write(data)
    repo.set_avatar_version(user["id"], int(time.time() * 1000))
    return repo.get_person(user["id"])


def remove_avatar(user):
    path = os.path.join(_avatar_dir(), f"{user['id']}.img")
    if os.path.exists(path):
        os.remove(path)
    repo.set_avatar_version(user["id"], None)
    return repo.get_person(user["id"])


def avatar_file(person_id):
    """(içerik, mimetype) veya 404. Dosya belleğe okunur (en fazla 2 MB); böylece açık dosya tanıtıcısı
    kalmaz ve fotoğraf hemen değiştirilebilir/silinebilir (Windows'ta dosya kilidi oluşmaz)."""
    person = require_person(person_id)
    path = os.path.join(_avatar_dir(), f"{person_id}.img")
    if not person["avatar_version"] or not os.path.exists(path):
        raise ServiceError("Profil fotoğrafı yok.", 404)
    with open(path, "rb") as fh:
        data = fh.read()
    return data, sniff_image(data) or "application/octet-stream"


# ----------------------------------------------------------------- members
def list_members(project_id, user):
    require_member(project_id, user)
    return repo.list_members(project_id)


def _parse_project_role(value):
    if value not in PROJECT_ROLES:
        raise ServiceError("Proje rolü 'Yürütücü' veya 'Üye' olmalıdır.", field="role")
    return value


def add_member(project_id, payload, user):
    require_lead(project_id, user)
    person_id = parse_id(payload.get("person_id"), "Kişi", field="person_id")
    role = _parse_project_role(payload.get("role", repo.MEMBER))
    person = require_person(person_id)
    try:
        # Mükerrer üyelik veritabanındaki UNIQUE(project_id, person_id) kısıtı ile engellenir.
        repo.insert_member(project_id, person_id, role)
    except sqlite3.IntegrityError:
        raise ServiceError(f"{person['name']} bu projeye zaten üye.", 409, field="person_id")
    return {**person, "project_role": role}


def _ensure_not_last_lead(project_id, person_id):
    if repo.member_role(project_id, person_id) == repo.LEAD and repo.count_leads(project_id) <= 1:
        raise ServiceError("Projede en az bir Yürütücü bulunmalıdır.", field="role")


def update_member_role(project_id, person_id, payload, user):
    require_lead(project_id, user)
    person = require_person(person_id)
    if not repo.is_member(project_id, person_id):
        raise ServiceError(f"{person['name']} bu projenin üyesi değil.", 404)
    role = _parse_project_role(payload.get("role"))
    if role != repo.LEAD:
        _ensure_not_last_lead(project_id, person_id)
    cleared = repo.set_member_role(project_id, person_id, role)
    return {**person, "project_role": role, "cleared_lead_tasks": cleared}


def remove_member(project_id, person_id, user):
    require_lead(project_id, user)
    person = require_person(person_id)
    if not repo.is_member(project_id, person_id):
        raise ServiceError(f"{person['name']} bu projenin üyesi değil.", 404)
    _ensure_not_last_lead(project_id, person_id)
    unassigned = repo.remove_member(project_id, person_id)
    return {"person": person, "unassigned_tasks": unassigned}


# ------------------------------------------------------------------- tasks
_TASK_DEFAULTS = {"description": "", "note": "", "tag": "FEATURE", "due_date": None,
                  "assigned_person_id": None, "lead_person_id": None}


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
        "assigned_person_id": parse_optional_id(data.get("assigned_person_id"), "Atanan kişi", "assigned_person_id"),
        "lead_person_id": parse_optional_id(data.get("lead_person_id"), "Görev yürütücüsü", "lead_person_id"),
    }
    ensure_assignable(project_id, fields["assigned_person_id"])
    ensure_lead_candidate(project_id, fields["lead_person_id"])
    return fields


def create_task(project_id, payload, user):
    require_member(project_id, user)
    fields = _clean_task_fields(project_id, {**_TASK_DEFAULTS, **payload})
    _ensure_not_past(fields["due_date"])
    try:
        # Yeni görev her zaman 'Yapılacak' durumunda başlar; istemcinin gönderdiği durum yok sayılır.
        task_id = repo.insert_task(
            project_id, fields["title"], fields["priority"], fields["effort_points"], fields["assigned_person_id"],
            description=fields["description"], note=fields["note"], tag=fields["tag"],
            due_date=fields["due_date"], lead_person_id=fields["lead_person_id"],
        )
    except sqlite3.IntegrityError as exc:
        raise ServiceError(f"Görev kaydedilemedi: {exc}")
    return repo.get_task(task_id)


def update_task(task_id, payload, user):
    """Kısmi güncelleme: yalnızca gönderilen alanlar değişir, sonuç bütün olarak doğrulanır."""
    task = require_task(task_id, user)
    editable = {k: payload[k] for k in repo.TASK_EDITABLE_COLUMNS if k in payload}
    current = dict(task)
    # Rolü sonradan değişen eski yürütücü, başka alan düzenlenirken hataya yol açmasın.
    if "lead_person_id" not in editable and current["lead_person_id"] is not None \
            and repo.member_role(task["project_id"], current["lead_person_id"]) != repo.LEAD:
        current["lead_person_id"] = None
    fields = _clean_task_fields(task["project_id"], {**current, **editable})
    if fields["due_date"] != task["due_date"]:  # geçmiş tarihli mevcut görev aynen kaydedilebilir
        _ensure_not_past(fields["due_date"])
    repo.update_task(task_id, fields)
    if "status" in payload:
        _set_status(task_id, payload["status"])
    return repo.get_task(task_id)


def delete_task(task_id, user):
    task = require_task(task_id, user)
    repo.delete_task(task_id)
    return task


def _set_status(task_id, status):
    if status not in STATUSES:
        raise ServiceError("Durum 'Yapılacak', 'Devam Ediyor' veya 'Tamamlandı' olmalıdır.", field="status")
    repo.update_task_status(task_id, status)


def update_task_status(task_id, payload, user):
    require_task(task_id, user)
    _set_status(task_id, payload.get("status"))
    return repo.get_task(task_id)


def update_task_assignee(task_id, payload, user):
    task = require_task(task_id, user)
    if "assigned_person_id" not in payload:
        raise ServiceError("assigned_person_id alanı gönderilmelidir (atanmamış için null).")
    assignee = parse_optional_id(payload.get("assigned_person_id"), "Atanan kişi", "assigned_person_id")
    ensure_assignable(task["project_id"], assignee)
    repo.update_task_assignee(task_id, assignee)
    return repo.get_task(task_id)


# ------------------------------------------------------------ board/stats
def project_board(project_id, user):
    """Projenin görevleri, üye istatistikleri ve pano özetleri.

    * stats: açık / devam eden / tamamlanan / atanmamış görev SAYILARI ve puan karşılıkları.
      Açık iş yükü yalnızca 'Yapılacak' + 'Devam Ediyor' görevlerinin puan toplamıdır.
    * members: üyenin proje rolü, toplam görev, kazanılan puan, tamamlanan, devam eden, geciken
      görev sayıları ve açık iş yükü.
    * workload: açık iş yükü puan özeti (kişi başına + atanmamış ayrı).
    """
    project = require_member(project_id, user)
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
