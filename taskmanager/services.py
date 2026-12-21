"""İş mantığı katmanı: iş kuralları, doğrulama, yetki kontrolü ve hesaplamalar.

Yetki modeli
* Sistem rolü: 'admin' kullanıcı ekler / düzenler / pasife alır. 'member' sıradan kullanıcıdır.
* Proje rolü: 'Yürütücü' görev yürütücüsü olabilir. 'Üye' görevleri görür, oluşturur, düzenler,
  taşır ve siler.
* Proje yönetimi (projeyi düzenleme/arşivleme, üye ekleme/çıkarma, rol değiştirme, pano sütunları):
  Proje Lideri, projenin Yürütücüleri ve projeye üye olan sistem yöneticileri yapabilir.
* Kullanıcı YALNIZCA üyesi olduğu aktif projeleri ve bu projelerin görevlerini görebilir. Üyesi
  olmadığı bir projeye erişim denemesi 404 döner (projenin varlığı bile açığa çıkmaz).
* Projeler ve kişiler kalıcı olarak silinmez; pasife alınır (is_active = 0).
"""

import os
import re
import sqlite3
import time
from datetime import date, datetime

from flask import current_app

from . import notifications
from . import repository as repo
from .validators import PROJECT_NAME_MAX, clean_project_name, validate_project_name

PRIORITIES = ("Düşük", "Orta", "Yüksek")
STATUSES = ("Yapılacak", "Devam Ediyor", "Tamamlandı")
EFFORT_POINTS = (1, 2, 3, 5, 8, 13)          # görev iş yükü puanı (tasarım belgesi)
SUBTASK_POINTS = (0,) + EFFORT_POINTS         # alt görevde 0 = puan verilmemiş
TAGS = ("FEATURE", "FIX", "BUG", "IMPROVEMENT", "RESEARCH", "DOCUMENTATION", "OTHER")
LANGUAGES = ("tr", "en")
THEMES = ("light", "dark")
PROJECT_ROLES = (repo.LEAD, repo.MEMBER)
SYSTEM_ROLES = ("admin", "member")
PROJECT_TYPES = ("Yazılım", "Web", "Mobil", "Tasarım", "Pazarlama", "Araştırma", "Operasyon", "Diğer")
NOTE_STATUSES = ("Fikirler", "Yapılacaklar", "Tamamlananlar")
NOTE_COLORS = ("yellow", "green", "blue", "purple", "pink", "orange", "gray")
EVENT_KINDS = ("Toplantı", "Etkinlik")
EVENT_RESPONSES = ("Bekliyor", "Katılıyor", "Katılmıyor")

PROJECT_DESCRIPTION_MAX = 1000
TASK_TITLE_MAX = 150
TASK_DESCRIPTION_MAX = 2000
TASK_NOTE_MAX = 1000
SUBTASK_TITLE_MAX = 150
CUSTOM_TAG_MAX = 30
NOTE_PAGE_TITLE_MAX = 60
NOTE_PAGE_CONTENT_MAX = 20000
COLUMN_NAME_MAX = 40
PERSON_NAME_MAX = 100
EMAIL_MAX = 254
NOTE_TITLE_MAX = 100
NOTE_CONTENT_MAX = 2000
EVENT_TITLE_MAX = 150
EVENT_DESCRIPTION_MAX = 1000
EVENT_LOCATION_MAX = 200
MESSAGE_MAX = 2000
AVATAR_MAX_BYTES = 2 * 1024 * 1024

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^\+?[0-9\s\-()]{7,20}$")
PHONE_DIGITS = (10, 15)
COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
DATETIME_FORMAT = "%Y-%m-%dT%H:%M"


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


def parse_id_list(value, label, field):
    if value is None:
        return []
    if not isinstance(value, list):
        raise ServiceError(f"{label} bir liste olmalıdır.", field=field)
    ids = []
    for v in value:
        pid = parse_id(v, label, field=field)
        if pid not in ids:
            ids.append(pid)
    if len(ids) > 200:
        raise ServiceError(f"{label} en fazla 200 kişi içerebilir.", field=field)
    return ids


def parse_bool(value, label, field):
    if isinstance(value, bool):
        return value
    if value in (0, 1):
        return bool(value)
    raise ServiceError(f"{label} true veya false olmalıdır.", field=field)


def parse_choice(value, choices, label, field):
    if value not in choices:
        raise ServiceError(f"{label} şunlardan biri olmalıdır: {', '.join(choices)}.", field=field)
    return value


def parse_color(value, field="color"):
    if not isinstance(value, str) or not COLOR_RE.match(value.strip()):
        raise ServiceError("Renk #RRGGBB biçiminde olmalıdır (ör. #EDE9FE).", field=field)
    return value.strip().upper()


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


def parse_datetime(value, label, field):
    """'YYYY-MM-DDTHH:MM' (yerel saat)."""
    if not isinstance(value, str):
        raise ServiceError(f"{label} zorunludur.", field=field)
    text = value.strip()[:16]
    try:
        parsed = datetime.strptime(text, DATETIME_FORMAT)
    except ValueError:
        raise ServiceError(f"{label} geçerli bir tarih ve saat olmalıdır.", field=field)
    if not 2000 <= parsed.year <= 2100:
        raise ServiceError(f"{label} geçerli bir tarih ve saat olmalıdır.", field=field)
    return parsed.strftime(DATETIME_FORMAT)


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
def is_admin(user):
    return user["role"] == "admin"


def require_admin(user):
    if not is_admin(user):
        raise ServiceError("Bu işlem için yönetici yetkisi gerekir.", 403)


def _with_permissions(project, role, user):
    project = {**project, "my_role": role}
    project["is_leader"] = project.get("leader_id") == user["id"]
    project["can_manage"] = role == repo.LEAD or project["is_leader"] or is_admin(user)
    return project


def require_member(project_id, user, *, include_archived=False):
    """Projeyi ve kullanıcının proje rolünü döner. Üye değilse (veya proje arşivdeyse) proje 'yok' kabul edilir."""
    project = repo.get_project(project_id)
    role = repo.member_role(project_id, user["id"]) if project else None
    if project is None or role is None or (not project["is_active"] and not include_archived):
        raise ServiceError("Proje bulunamadı.", 404)
    return _with_permissions(project, role, user)


def require_manager(project_id, user, *, include_archived=False):
    """Proje Lideri, Yürütücü veya (projeye üye) sistem yöneticisi."""
    project = require_member(project_id, user, include_archived=include_archived)
    if not project["can_manage"]:
        raise ServiceError("Bu işlem için Proje Lideri, Yürütücü veya yönetici olmalısınız.", 403)
    return project


# Geriye dönük uyumluluk (eski ad).
require_lead = require_manager


def require_person(person_id, *, active=False):
    person = repo.get_person(person_id)
    if person is None or (active and not person["is_active"]):
        raise ServiceError("Kişi bulunamadı.", 404)
    return person


def require_task(task_id, user):
    task = repo.get_task(task_id)
    if task is None or not repo.is_member(task["project_id"], user["id"]):
        raise ServiceError("Görev bulunamadı.", 404)
    project = repo.get_project(task["project_id"])
    if not project["is_active"]:
        raise ServiceError("Görev bulunamadı.", 404)
    return task


def ensure_assignable(project_id, person_id):
    """Atanacak kişi var olmalı ve projenin (aktif) üyesi olmalı (None = atanmamış, serbest)."""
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
def list_projects(user, *, archived=False):
    projects = repo.list_projects_for_user(user["id"], active=not archived)
    return [_with_permissions(p, p["my_role"], user) for p in projects]


def _clean_project_name(payload):
    """Kural validators.validate_project_name'dedir; geçersizse anlaşılır hata mesajı üretilir (400)."""
    value = payload.get("name")
    if validate_project_name(value):
        return clean_project_name(value)
    return clean_text(value, "Proje adı", PROJECT_NAME_MAX, field="name")  # uygun mesajla ServiceError fırlatır


def _clean_project_fields(payload, current=None):
    current = current or {}
    name = _clean_project_name({"name": payload.get("name", current.get("name"))})
    project_type = payload.get("project_type", current.get("project_type") or "Yazılım")
    project_type = parse_choice(project_type, PROJECT_TYPES, "Proje türü", "project_type")
    description = clean_text(payload.get("description", current.get("description", "")), "Proje açıklaması",
                             PROJECT_DESCRIPTION_MAX, field="description", required=False)
    return name, project_type, description


def _active_person(person_id, label, field):
    person = repo.get_person(person_id)
    if person is None or not person["is_active"]:
        raise ServiceError(f"{label} bulunamadı veya pasif durumda.", 404 if person is None else 400, field=field)
    return person


def create_project(payload, user):
    """Proje adı, türü, açıklaması, Proje Lideri ve üyeleriyle proje oluşturur.

    Oluşturan kişi ve Proje Lideri 'Yürütücü', seçilen diğer kişiler 'Üye' olur. Projenin 3 varsayılan
    pano sütunu ve proje sohbet grubu otomatik oluşturulur. Eklenen kişilere bilgilendirme e-postası gider.
    """
    name, project_type, description = _clean_project_fields(payload)
    leader_id = parse_optional_id(payload.get("leader_id"), "Proje Lideri", "leader_id") or user["id"]
    leader = _active_person(leader_id, "Proje Lideri", "leader_id")
    member_ids = parse_id_list(payload.get("member_ids"), "Proje üyeleri", "member_ids")
    people = {pid: _active_person(pid, "Seçilen kişi", "member_ids") for pid in member_ids}
    project_id = repo.insert_project(name, creator_id=user["id"], project_type=project_type,
                                     description=description, leader_id=leader_id, member_ids=member_ids)
    project = require_member(project_id, user)
    if leader_id != user["id"]:
        notifications.notify_membership(leader, project, "added", user, repo.LEAD)
    for pid, person in people.items():
        if pid not in (user["id"], leader_id):
            notifications.notify_membership(person, project, "added", user, repo.MEMBER)
    return project


def get_project(project_id, user):
    return require_member(project_id, user)


def update_project(project_id, payload, user):
    project = require_manager(project_id, user)
    name, project_type, description = _clean_project_fields(payload, project)
    leader_id = parse_optional_id(payload.get("leader_id"), "Proje Lideri", "leader_id")
    newly_added = None
    if leader_id is not None and leader_id != project["leader_id"]:
        leader = _active_person(leader_id, "Proje Lideri", "leader_id")
        if not repo.is_member(project_id, leader_id):
            newly_added = leader
    repo.update_project(project_id, name, project_type=project_type, description=description,
                        leader_id=leader_id if leader_id != project["leader_id"] else None)
    updated = require_member(project_id, user)
    if newly_added:
        notifications.notify_membership(newly_added, updated, "added", user, repo.LEAD)
    return updated


def archive_project(project_id, user):
    """Pasif silme: proje gizlenir, tüm verisi veritabanında korunur."""
    project = require_manager(project_id, user)
    repo.set_project_active(project_id, False)
    return {**project, "is_active": 0}


def restore_project(project_id, user):
    project = require_manager(project_id, user, include_archived=True)
    if project["is_active"]:
        raise ServiceError("Proje zaten aktif.")
    repo.set_project_active(project_id, True)
    return require_member(project_id, user)


# ------------------------------------------------------------------ people
def list_people(user, *, include_inactive=False):
    if include_inactive:
        require_admin(user)
    return repo.list_people(include_inactive=include_inactive)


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


def _ensure_not_last_admin(person):
    if person["role"] == "admin" and person["has_account"] and repo.count_admins() <= 1:
        raise ServiceError("Sistemdeki son aktif yönetici pasife alınamaz. Önce başka bir yönetici atayın.", 409)


def deactivate_person(person_id, user):
    """Yönetici: kişiyi pasife alır (kayıt silinmez)."""
    require_admin(user)
    if person_id == user["id"]:
        raise ServiceError("Kendi hesabınızı Hesabım > Hesabı Sil ile kapatabilirsiniz.")
    person = require_person(person_id)
    if not person["is_active"]:
        raise ServiceError(f"{person['name']} zaten pasif.")
    _ensure_not_last_admin(person)
    repo.deactivate_person(person_id)
    return repo.get_person(person_id)


def activate_person(person_id, user):
    require_admin(user)
    person = require_person(person_id)
    if person["is_active"]:
        raise ServiceError(f"{person['name']} zaten aktif.")
    repo.activate_person(person_id)
    return repo.get_person(person_id)


def deactivate_people(payload, user):
    """Yönetici: birden fazla kişiyi tek seferde pasife alır. Önce tümü doğrulanır, sonra uygulanır."""
    require_admin(user)
    ids = parse_id_list(payload.get("person_ids"), "Kişiler", "person_ids")
    if not ids:
        raise ServiceError("Pasife alınacak en az bir kişi seçin.", field="person_ids")
    if user["id"] in ids:
        raise ServiceError("Kendi hesabınızı Hesabım > Hesabı Sil ile kapatabilirsiniz.", field="person_ids")
    people = [require_person(pid) for pid in ids]
    admins_left = repo.count_admins() - sum(1 for p in people if p["is_active"] and p["role"] == "admin" and p["has_account"])
    if admins_left < 1:
        raise ServiceError("Sistemde en az bir aktif yönetici kalmalıdır.", 409, field="person_ids")
    for p in people:
        if p["is_active"]:
            repo.deactivate_person(p["id"])
    return {"deactivated": [p["id"] for p in people if p["is_active"]]}


def performance(user):
    """Kişi performansı: yönetici tüm aktif projeleri, diğer kullanıcılar üyesi oldukları projeleri görür."""
    project_ids = repo.active_project_ids(None if is_admin(user) else user["id"])
    rows = repo.performance(today().isoformat(), project_ids)
    for r in rows:
        r["late_rate"] = round(100 * r["late_count"] / r["with_due"]) if r["with_due"] else 0
        r["completion_rate"] = round(100 * r["done_count"] / r["total_tasks"]) if r["total_tasks"] else 0
    return {"scope": "all" if is_admin(user) else "mine", "project_count": len(project_ids), "people": rows}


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


def set_preferences(user, payload):
    """Hesabım: dil (tr/en) ve tema (light/dark)."""
    language = parse_choice(payload.get("language", user.get("language", "tr")), LANGUAGES, "Dil", "language")
    theme = parse_choice(payload.get("theme", user.get("theme", "light")), THEMES, "Tema", "theme")
    repo.set_preferences(user["id"], language, theme)
    return repo.get_person(user["id"])


DELETE_CONFIRM_TEXT = "HESABIMI SİL"


def delete_me(user, payload):
    """Hesabı Sil (pasif silme), 2 adımlı onay: şifre + onay metni. Kayıtlar veritabanında kalır."""
    from .auth import verify_password

    state = repo.get_auth_state(user["id"])
    if not verify_password(state["password_hash"], payload.get("password") or ""):
        raise ServiceError("Şifre hatalı.", field="password")
    if (payload.get("confirm") or "").strip() != DELETE_CONFIRM_TEXT:
        raise ServiceError(f"Onaylamak için \"{DELETE_CONFIRM_TEXT}\" yazın.", field="confirm")
    _ensure_not_last_admin(user)
    repo.deactivate_person(user["id"])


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
    """Sistemde kayıtlı (aktif) bir kişiyi projeye ekler ve kişiye e-posta ile bilgi verir."""
    project = require_manager(project_id, user)
    person_id = parse_id(payload.get("person_id"), "Kişi", field="person_id")
    role = _parse_project_role(payload.get("role", repo.MEMBER))
    person = require_person(person_id)
    if not person["is_active"]:
        raise ServiceError(f"{person['name']} pasif durumda; projeye eklenemez.", field="person_id")
    try:
        # Mükerrer üyelik veritabanındaki UNIQUE(project_id, person_id) kısıtı ile engellenir.
        repo.insert_member(project_id, person_id, role)
    except sqlite3.IntegrityError:
        raise ServiceError(f"{person['name']} bu projeye zaten üye.", 409, field="person_id")
    notifications.notify_membership(person, project, "added", user, role)
    return {**person, "project_role": role}


def _ensure_not_last_lead(project_id, person_id):
    if repo.member_role(project_id, person_id) == repo.LEAD and repo.count_leads(project_id) <= 1:
        raise ServiceError("Projede en az bir Yürütücü bulunmalıdır.", field="role")


def update_member_role(project_id, person_id, payload, user):
    project = require_manager(project_id, user)
    person = require_person(person_id)
    if not repo.is_member(project_id, person_id):
        raise ServiceError(f"{person['name']} bu projenin üyesi değil.", 404)
    role = _parse_project_role(payload.get("role"))
    if role != repo.LEAD:
        if project["leader_id"] == person_id:
            raise ServiceError("Proje Lideri Yürütücü rolünde kalmalıdır. Önce yeni bir lider seçin.", field="role")
        _ensure_not_last_lead(project_id, person_id)
    cleared = repo.set_member_role(project_id, person_id, role)
    return {**person, "project_role": role, "cleared_lead_tasks": cleared}


def remove_member(project_id, person_id, user):
    project = require_manager(project_id, user)
    person = require_person(person_id)
    if not repo.is_member(project_id, person_id):
        raise ServiceError(f"{person['name']} bu projenin üyesi değil.", 404)
    if project["leader_id"] == person_id:
        raise ServiceError("Proje Lideri projeden çıkarılamaz. Önce Düzenle ekranından yeni bir lider seçin.", 409)
    _ensure_not_last_lead(project_id, person_id)
    unassigned = repo.remove_member(project_id, person_id)
    notifications.notify_membership(person, project, "removed", user)
    return {"person": person, "unassigned_tasks": unassigned}


# ----------------------------------------------------------- board columns
def _require_column(column_id, user, *, manage=True):
    column = repo.get_column(column_id)
    if column is None:
        raise ServiceError("Sütun bulunamadı.", 404)
    (require_manager if manage else require_member)(column["project_id"], user)
    return column


def create_column(project_id, payload, user):
    require_manager(project_id, user)
    name = clean_text(payload.get("name"), "Sütun adı", COLUMN_NAME_MAX, field="name")
    status = parse_choice(payload.get("status", "Devam Ediyor"), STATUSES, "Sütunun temel durumu", "status")
    color = parse_color(payload.get("color", "#EDE9FE"))
    try:
        column_id = repo.insert_column(project_id, name, status, color)
    except sqlite3.IntegrityError:
        raise ServiceError(f"\"{name}\" adlı bir sütun zaten var.", 409, field="name")
    return repo.get_column(column_id)


def update_column(column_id, payload, user):
    column = _require_column(column_id, user)
    name = clean_text(payload.get("name", column["name"]), "Sütun adı", COLUMN_NAME_MAX, field="name")
    color = parse_color(payload.get("color", column["color"]))
    try:
        repo.update_column(column_id, name, color)
    except sqlite3.IntegrityError:
        raise ServiceError(f"\"{name}\" adlı bir sütun zaten var.", 409, field="name")
    return repo.get_column(column_id)


def delete_column(column_id, user, payload=None):
    """Sütunu siler (varsayılan sütunlar dahil). Panoda en az bir sütun kalmalıdır.

    İçindeki görevler hedef sütuna taşınır (target_column_id; verilmezse aynı durumdaki başka bir sütun,
    o da yoksa panonun ilk sütunu) ve hedef sütunun durumunu alır.
    """
    column = _require_column(column_id, user)
    columns = [c for c in repo.list_columns(column["project_id"]) if c["id"] != column_id]
    if not columns:
        raise ServiceError("Panoda en az bir sütun kalmalıdır.")
    target_id = parse_optional_id((payload or {}).get("target_column_id"), "Hedef sütun", "target_column_id")
    if target_id is not None:
        target = next((c for c in columns if c["id"] == target_id), None)
        if target is None:
            raise ServiceError("Hedef sütun bu projede bulunamadı.", field="target_column_id")
    else:
        target = next((c for c in columns if c["status"] == column["status"]), columns[0])
    moved = repo.delete_column(column, target)
    return {"column": column, "moved_tasks": moved, "target": target}


def set_column_collapsed(column_id, payload, user):
    column = _require_column(column_id, user, manage=False)
    collapsed = parse_bool(payload.get("collapsed"), "collapsed", "collapsed")
    repo.set_column_pref(user["id"], column_id, collapsed)
    return {**column, "collapsed": int(collapsed)}


# ------------------------------------------------------------------- tasks
_TASK_DEFAULTS = {"description": "", "note": "", "tag": "FEATURE", "custom_tag": None, "due_date": None,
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
        "custom_tag": (clean_text(data.get("custom_tag"), "Diğer etiketi", CUSTOM_TAG_MAX, field="custom_tag")
                       if tag == "OTHER" else None),
        "effort_points": parse_effort(data.get("effort_points")),
        "due_date": parse_due_date(data.get("due_date")),
        "assigned_person_id": parse_optional_id(data.get("assigned_person_id"), "Atanan kişi", "assigned_person_id"),
        "lead_person_id": parse_optional_id(data.get("lead_person_id"), "Görev yürütücüsü", "lead_person_id"),
    }
    ensure_assignable(project_id, fields["assigned_person_id"])
    ensure_lead_candidate(project_id, fields["lead_person_id"])
    return fields


def create_task(project_id, payload, user):
    """Görev (ve isteğe bağlı alt görevleri) oluşturur. Alt görevler görevle birlikte doğrulanır."""
    require_member(project_id, user)
    fields = _clean_task_fields(project_id, {**_TASK_DEFAULTS, **payload})
    _ensure_not_past(fields["due_date"])
    raw_subtasks = payload.get("subtasks") or []
    if not isinstance(raw_subtasks, list) or len(raw_subtasks) > 50:
        raise ServiceError("Alt görevler en fazla 50 öğelik bir liste olmalıdır.", field="subtasks")
    subtasks = [_clean_subtask(project_id, fields["effort_points"], s if isinstance(s, dict) else {}) for s in raw_subtasks]
    try:
        # Yeni görev her zaman 'Yapılacak' durumunda başlar; istemcinin gönderdiği durum yok sayılır.
        task_id = repo.insert_task(
            project_id, fields["title"], fields["priority"], fields["effort_points"], fields["assigned_person_id"],
            description=fields["description"], note=fields["note"], tag=fields["tag"], custom_tag=fields["custom_tag"],
            due_date=fields["due_date"], lead_person_id=fields["lead_person_id"],
        )
    except sqlite3.IntegrityError as exc:
        raise ServiceError(f"Görev kaydedilemedi: {exc}")
    for s in subtasks:
        repo.insert_subtask(task_id, s["title"], s["assigned_person_id"], s["effort_points"])
    return repo.get_task(task_id)


def update_task(task_id, payload, user):
    """Kısmi güncelleme: yalnızca gönderilen alanlar değişir, sonuç bütün olarak doğrulanır."""
    task = require_task(task_id, user)
    editable = {k: payload[k] for k in repo.TASK_EDITABLE_COLUMNS if k in payload}
    current = dict(task)
    # Ayrılan/rolü değişen eski kişiler, başka alan düzenlenirken hataya yol açmasın.
    if "lead_person_id" not in editable and current["lead_person_id"] is not None \
            and repo.member_role(task["project_id"], current["lead_person_id"]) != repo.LEAD:
        current["lead_person_id"] = None
    if "assigned_person_id" not in editable and current["assigned_person_id"] is not None \
            and not repo.is_member(task["project_id"], current["assigned_person_id"]):
        current["assigned_person_id"] = None
    fields = _clean_task_fields(task["project_id"], {**current, **editable})
    if fields["due_date"] != task["due_date"]:  # geçmiş tarihli mevcut görev aynen kaydedilebilir
        _ensure_not_past(fields["due_date"])
    repo.update_task(task_id, fields)
    if "status" in payload:
        _set_status(task, payload["status"])
    return repo.get_task(task_id)


def delete_task(task_id, user):
    task = require_task(task_id, user)
    repo.delete_task(task_id)
    return task


def _set_status(task, status):
    """Durum değişikliği: görev, yeni durumun varsayılan sütununa taşınır (durum aynıysa sütun korunur)."""
    if status not in STATUSES:
        raise ServiceError("Durum 'Yapılacak', 'Devam Ediyor' veya 'Tamamlandı' olmalıdır.", field="status")
    if task["status"] == status and task["column_id"] is not None:
        return
    column_id = repo.default_column_id(task["project_id"], status)
    if column_id is None:
        raise ServiceError(f"Panoda '{status}' durumunda bir sütun yok. Önce bu durumda bir sütun ekleyin.", field="status")
    repo.move_task(task["id"], status, column_id)


def update_task_status(task_id, payload, user):
    task = require_task(task_id, user)
    _set_status(task, payload.get("status"))
    return repo.get_task(task_id)


def move_task_to_column(task_id, payload, user):
    """Sürükle-bırak: görevi bir sütuna taşır; görevin durumu sütunun temel durumu olur."""
    task = require_task(task_id, user)
    column_id = parse_id(payload.get("column_id"), "Sütun", field="column_id")
    column = repo.get_column(column_id)
    if column is None or column["project_id"] != task["project_id"]:
        raise ServiceError("Sütun bu projeye ait değil.", 404, field="column_id")
    repo.move_task(task_id, column["status"], column_id)
    return repo.get_task(task_id)


def update_task_assignee(task_id, payload, user):
    task = require_task(task_id, user)
    if "assigned_person_id" not in payload:
        raise ServiceError("assigned_person_id alanı gönderilmelidir (atanmamış için null).")
    assignee = parse_optional_id(payload.get("assigned_person_id"), "Atanan kişi", "assigned_person_id")
    ensure_assignable(task["project_id"], assignee)
    repo.update_task_assignee(task_id, assignee)
    return repo.get_task(task_id)


# ---------------------------------------------------------------- subtasks
def list_subtasks(task_id, user):
    require_task(task_id, user)
    return repo.list_subtasks(task_id)


def _clean_subtask(project_id, parent_points, data, current=None):
    """Alt görev: başlık, (isteğe bağlı) projenin bir üyesine atama ve ana görevden DÜŞÜK puan (0 her zaman serbest).

    current verilirse (kısmi güncelleme) yalnızca data'da gönderilen alanlar doğrulanır; diğerleri aynen kalır.
    """
    current = current or {"title": None, "assigned_person_id": None, "effort_points": 0}
    out = {k: current[k] for k in ("title", "assigned_person_id", "effort_points")}
    if "title" in data or out["title"] is None:
        out["title"] = clean_text(data.get("title"), "Alt görev", SUBTASK_TITLE_MAX, field="title")
    if "assigned_person_id" in data:
        assignee = parse_optional_id(data.get("assigned_person_id"), "Alt görev sorumlusu", "assigned_person_id")
        if assignee is not None and not repo.is_member(project_id, assignee):
            raise ServiceError("Alt görev yalnızca projenin üyelerinden birine atanabilir.", field="assigned_person_id")
        out["assigned_person_id"] = assignee
    if "effort_points" in data:
        points = data.get("effort_points")
        no_points = points is None or points == "" or (type(points) is int and points == 0)
        points = 0 if no_points else parse_effort(points)
        if points and points >= parent_points:
            raise ServiceError(f"Alt görevin puanı ana görevin puanından ({parent_points}) düşük olmalıdır.",
                               field="effort_points")
        out["effort_points"] = points
    return out


def create_subtask(task_id, payload, user):
    task = require_task(task_id, user)
    fields = _clean_subtask(task["project_id"], task["effort_points"], payload)
    if len(repo.list_subtasks(task_id)) >= 50:
        raise ServiceError("Bir göreve en fazla 50 alt görev eklenebilir.", field="title")
    subtask_id = repo.insert_subtask(task_id, fields["title"], fields["assigned_person_id"], fields["effort_points"])
    return repo.get_subtask(subtask_id)


def _require_subtask(subtask_id, user):
    subtask = repo.get_subtask(subtask_id)
    if subtask is None:
        raise ServiceError("Alt görev bulunamadı.", 404)
    require_task(subtask["task_id"], user)
    return subtask


def update_subtask(subtask_id, payload, user):
    subtask = _require_subtask(subtask_id, user)
    task = repo.get_task(subtask["task_id"])
    fields = _clean_subtask(task["project_id"], task["effort_points"], payload, subtask)
    is_done = parse_bool(payload.get("is_done", bool(subtask["is_done"])), "is_done", "is_done")
    repo.update_subtask(subtask_id, fields["title"], is_done, fields["assigned_person_id"], fields["effort_points"])
    return repo.get_subtask(subtask_id)


def delete_subtask(subtask_id, user):
    subtask = _require_subtask(subtask_id, user)
    repo.delete_subtask(subtask_id)
    return subtask


# ------------------------------------------------------------ board/stats
def project_board(project_id, user):
    """Projenin sütunları, görevleri, üye istatistikleri ve pano özetleri.

    * columns: pano sütunları (varsayılan + özel), kullanıcının daraltma tercihiyle.
    * stats: açık / devam eden / tamamlanan / atanmamış görev SAYILARI ve puan karşılıkları.
      Açık iş yükü yalnızca 'Yapılacak' + 'Devam Ediyor' görevlerinin puan toplamıdır.
    * members: üyenin proje rolü, toplam görev, kazanılan puan, tamamlanan, devam eden, geciken
      görev sayıları ve açık iş yükü (A–Z).
    * workload: açık iş yükü puan özeti (kişi başına + atanmamış ayrı).
    """
    project = require_member(project_id, user)
    today_iso = today().isoformat()
    members = repo.member_stats(project_id, today_iso)
    stats = repo.project_stats(project_id, today_iso)
    return {
        "project": project,
        "today": today_iso,
        "columns": repo.list_columns(project_id, user["id"]),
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


# ------------------------------------------------------------------- notes
def _require_note(note_id, user):
    note = repo.get_note(note_id)
    if note is None or note["owner_id"] != user["id"]:
        raise ServiceError("Not bulunamadı.", 404)
    return note


def _clean_note(payload, current=None):
    current = current or {}
    title = clean_text(payload.get("title", current.get("title")), "Not başlığı", NOTE_TITLE_MAX, field="title")
    content = clean_text(payload.get("content", current.get("content", "")), "Not içeriği", NOTE_CONTENT_MAX,
                         field="content", required=False)
    color = parse_choice(payload.get("color", current.get("color", "yellow")), NOTE_COLORS, "Not rengi", "color")
    raw_date = payload.get("note_date", current.get("note_date"))
    try:
        note_date = parse_due_date(raw_date)
    except ServiceError:
        raise ServiceError("Takvim tarihi geçerli bir tarih olmalıdır (YYYY-AA-GG).", field="note_date")
    return title, content, color, note_date


def list_notes(user):
    return repo.list_notes(user["id"])


def create_note(payload, user):
    title, content, color, note_date = _clean_note(payload)
    status = parse_choice(payload.get("status", NOTE_STATUSES[0]), NOTE_STATUSES, "Not sütunu", "status")
    if len(repo.list_notes(user["id"])) >= 500:
        raise ServiceError("En fazla 500 not oluşturabilirsiniz.")
    return repo.get_note(repo.insert_note(user["id"], title, content, color, status, note_date))


def update_note(note_id, payload, user):
    note = _require_note(note_id, user)
    title, content, color, note_date = _clean_note(payload, note)
    repo.update_note(note_id, title, content, color, note_date)
    if "status" in payload and payload["status"] != note["status"]:
        move_note(note_id, {"status": payload["status"]}, user)
    return repo.get_note(note_id)


def move_note(note_id, payload, user):
    note = _require_note(note_id, user)
    status = parse_choice(payload.get("status"), NOTE_STATUSES, "Not sütunu", "status")
    index = payload.get("index")
    if index is not None and (isinstance(index, bool) or not isinstance(index, int) or index < 0):
        raise ServiceError("Sıra geçersiz.", field="index")
    repo.move_note(note, status, index)
    return repo.get_note(note_id)


def delete_note(note_id, user):
    note = _require_note(note_id, user)
    repo.delete_note(note_id)
    return note


# -------------------------------------------------------------- note pages
def _require_page(page_id, user):
    page = repo.get_note_page(page_id)
    if page is None or page["owner_id"] != user["id"]:
        raise ServiceError("Not sayfası bulunamadı.", 404)
    return page


def list_note_pages(user):
    return repo.list_note_pages(user["id"])


def default_note_page(user):
    return repo.default_note_page(user["id"])


def get_note_page(page_id, user):
    return _require_page(page_id, user)


def create_note_page(payload, user):
    title = clean_text(payload.get("title") or "Yeni Not", "Sayfa başlığı", NOTE_PAGE_TITLE_MAX, field="title")
    if repo.count_note_pages(user["id"]) >= 100:
        raise ServiceError("En fazla 100 not sayfası oluşturabilirsiniz.")
    return repo.get_note_page(repo.insert_note_page(user["id"], title))


def update_note_page(page_id, payload, user):
    page = _require_page(page_id, user)
    title = clean_text(payload.get("title", page["title"]), "Sayfa başlığı", NOTE_PAGE_TITLE_MAX, field="title")
    content = payload.get("content", page["content"])
    if not isinstance(content, str):
        raise ServiceError("İçerik metin olmalıdır.", field="content")
    if len(content) > NOTE_PAGE_CONTENT_MAX:
        raise ServiceError(f"İçerik en fazla {NOTE_PAGE_CONTENT_MAX} karakter olabilir.", field="content")
    repo.update_note_page(page_id, title, content)
    return repo.get_note_page(page_id)


def delete_note_page(page_id, user):
    page = _require_page(page_id, user)
    if page["is_default"]:
        raise ServiceError("Notlar ekranındaki ana metin alanı silinemez; içeriğini temizleyebilirsiniz.")
    repo.delete_note_page(page_id)
    return page


# ------------------------------------------------------------------ events
def _event_with_flags(event, user):
    me = next((a for a in event["attendees"] if a["id"] == user["id"]), None)
    return {**event, "can_edit": event["created_by"] == user["id"], "my_response": me["response"] if me else None}


def _require_event(event_id, user, *, edit=False):
    event = repo.get_event(event_id)
    visible = event is not None and (
        event["created_by"] == user["id"] or any(a["id"] == user["id"] for a in event["attendees"]))
    if not visible:
        raise ServiceError("Etkinlik bulunamadı.", 404)
    if edit and event["created_by"] != user["id"]:
        raise ServiceError("Etkinliği yalnızca oluşturan kişi düzenleyebilir veya silebilir.", 403)
    return event


def _clean_event(payload, user):
    fields = {
        "title": clean_text(payload.get("title"), "Başlık", EVENT_TITLE_MAX, field="title"),
        "description": clean_text(payload.get("description"), "Açıklama", EVENT_DESCRIPTION_MAX,
                                  field="description", required=False),
        "location": clean_text(payload.get("location"), "Yer / bağlantı", EVENT_LOCATION_MAX,
                               field="location", required=False),
        "kind": parse_choice(payload.get("kind", "Toplantı"), EVENT_KINDS, "Tür", "kind"),
        "start_at": parse_datetime(payload.get("start_at"), "Başlangıç", "start_at"),
        "end_at": parse_datetime(payload.get("end_at"), "Bitiş", "end_at"),
        "project_id": parse_optional_id(payload.get("project_id"), "Proje", "project_id"),
        "created_by": user["id"],
    }
    if fields["end_at"] <= fields["start_at"]:
        raise ServiceError("Bitiş zamanı başlangıçtan sonra olmalıdır.", field="end_at")
    attendee_ids = [pid for pid in parse_id_list(payload.get("attendee_ids"), "Davetliler", "attendee_ids")
                    if pid != user["id"]]
    if fields["project_id"] is not None:
        try:
            project = require_member(fields["project_id"], user)
        except ServiceError:
            raise ServiceError("Proje bulunamadı.", 404, field="project_id")
        member_ids = {m["id"] for m in repo.list_members(project["id"])}
        outsiders = [pid for pid in attendee_ids if pid not in member_ids]
        if outsiders:
            raise ServiceError("Davetliler seçilen projenin üyeleri olmalıdır.", field="attendee_ids")
    else:
        for pid in attendee_ids:
            _active_person(pid, "Davetli", "attendee_ids")
    return fields, attendee_ids


def list_events(user, start, end):
    start = parse_due_date(start) if start else None
    end = parse_due_date(end) if end else None
    if not start or not end or end <= start:
        raise ServiceError("Geçerli bir tarih aralığı verin (start < end, YYYY-AA-GG).")
    events = repo.list_events_for_user(user["id"], f"{start}T00:00", f"{end}T00:00")
    return [_event_with_flags(e, user) for e in events]


def create_event(payload, user):
    fields, attendee_ids = _clean_event(payload, user)
    event = repo.get_event(repo.insert_event(fields, attendee_ids))
    for attendee in event["attendees"]:
        notifications.notify_event_invite(attendee, event, user)
    return _event_with_flags(event, user)


def update_event(event_id, payload, user):
    before = _require_event(event_id, user, edit=True)
    fields, attendee_ids = _clean_event(payload, user)
    repo.update_event(event_id, fields, attendee_ids)
    event = repo.get_event(event_id)
    previous = {a["id"] for a in before["attendees"]}
    for attendee in event["attendees"]:
        if attendee["id"] not in previous:
            notifications.notify_event_invite(attendee, event, user)
    return _event_with_flags(event, user)


def delete_event(event_id, user):
    event = _require_event(event_id, user, edit=True)
    repo.delete_event(event_id)
    return event


def respond_event(event_id, payload, user):
    event = _require_event(event_id, user)
    if not any(a["id"] == user["id"] for a in event["attendees"]):
        raise ServiceError("Bu etkinliğe davetli değilsiniz.", 403)
    response = parse_choice(payload.get("response"), EVENT_RESPONSES, "Yanıt", "response")
    repo.set_event_response(event_id, user["id"], response)
    return _event_with_flags(repo.get_event(event_id), user)


# ---------------------------------------------------------------- messages
def _require_conversation(conversation_id, user):
    conv = repo.get_conversation(conversation_id)
    ok = False
    if conv is not None:
        if conv["kind"] == "project":
            ok = bool(conv["project_active"]) and repo.is_member(conv["project_id"], user["id"])
        else:
            ok = user["id"] in repo.conversation_participants(conversation_id)
    if not ok:
        raise ServiceError("Sohbet bulunamadı.", 404)
    return conv


def list_conversations(user):
    conversations = repo.list_conversations(user["id"])
    return {"conversations": conversations, "unread_total": sum(c["unread"] for c in conversations)}


def open_direct_conversation(payload, user):
    person_id = parse_id(payload.get("person_id"), "Kişi", field="person_id")
    if person_id == user["id"]:
        raise ServiceError("Kendinize mesaj gönderemezsiniz.", field="person_id")
    _active_person(person_id, "Kişi", "person_id")
    cid = repo.get_or_create_dm(user["id"], person_id)
    return next(c for c in repo.list_conversations(user["id"]) if c["id"] == cid)


def list_messages(conversation_id, user, *, after_id=0, before_id=None):
    _require_conversation(conversation_id, user)
    messages = repo.list_messages(conversation_id, after_id=after_id, before_id=before_id)
    if messages and not before_id:
        repo.mark_read(conversation_id, user["id"], messages[-1]["id"])
    return messages


def send_message(conversation_id, payload, user):
    conv = _require_conversation(conversation_id, user)
    body = clean_text(payload.get("body"), "Mesaj", MESSAGE_MAX, field="body")
    if conv["kind"] == "dm":
        others = [pid for pid in repo.conversation_participants(conversation_id) if pid != user["id"]]
        if others and not repo.get_person(others[0])["is_active"]:
            raise ServiceError("Bu kişinin hesabı pasif; mesaj gönderilemez.", field="body")
    message_id = repo.insert_message(conversation_id, user["id"], body)
    repo.mark_read(conversation_id, user["id"], message_id)
    return repo.get_message(message_id)
