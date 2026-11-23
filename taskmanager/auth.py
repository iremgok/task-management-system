"""Kimlik doğrulama: şifre hash'leme, oturum yönetimi, giriş denemesi sınırlama.

Güvenlik kararları:
* Şifreler Werkzeug'un scrypt tabanlı `generate_password_hash` fonksiyonuyla tuzlanıp hash'lenir;
  düz metin şifre hiçbir yerde saklanmaz veya loglanmaz.
* Oturum, imzalı (Flask SECRET_KEY) ve HttpOnly + SameSite=Lax bir çerezde tutulur. Girişte oturum
  temizlenir (session fixation'a karşı).
* Oturumda kişinin `session_version` değeri saklanır; şifre değişince bu değer artar ve diğer
  cihazlardaki eski oturumlar geçersiz olur.
* Hatalı girişte e-postanın var olup olmadığı belli edilmez; kullanıcı yoksa da sahte bir hash
  doğrulanır (zamanlama farkıyla kullanıcı tespiti zorlaşır).
* Aynı IP + e-posta için kısa sürede çok sayıda hatalı deneme geçici olarak engellenir.
* Durum değiştiren API isteklerinde `X-Requested-With: fetch` başlığı zorunludur (CSRF'e karşı:
  başka bir siteden gönderilen form bu başlığı ekleyemez, fetch ile eklemek CORS ön kontrolüne takılır).
"""

import re
import threading
import time

from flask import current_app, g, session
from werkzeug.security import check_password_hash, generate_password_hash

from . import repository as repo
from .services import ServiceError

PASSWORD_MIN = 8
PASSWORD_MAX = 128
CSRF_HEADER = "X-Requested-With"
CSRF_VALUE = "fetch"

_DUMMY_HASH = generate_password_hash("taskflow-dummy-password")


def validate_password(password, field="password"):
    if not isinstance(password, str) or not password:
        raise ServiceError("Şifre zorunludur.", field=field)
    if len(password) < PASSWORD_MIN:
        raise ServiceError(f"Şifre en az {PASSWORD_MIN} karakter olmalıdır.", field=field)
    if len(password) > PASSWORD_MAX:
        raise ServiceError(f"Şifre en fazla {PASSWORD_MAX} karakter olabilir.", field=field)
    if not re.search(r"[A-Za-zÇĞİÖŞÜçğıöşü]", password) or not re.search(r"\d", password):
        raise ServiceError("Şifre en az bir harf ve bir rakam içermelidir.", field=field)
    return password


def hash_password(password):
    return generate_password_hash(password)


def verify_password(password_hash, password):
    return bool(password_hash) and check_password_hash(password_hash, password)


# ------------------------------------------------------------- throttling
class LoginThrottle:
    """Bellek içi basit sınırlama: `max_failures` hatalı denemeden sonra `lock_seconds` kilit."""

    def __init__(self, max_failures=5, window_seconds=600, lock_seconds=300):
        self.max_failures = max_failures
        self.window = window_seconds
        self.lock = lock_seconds
        self._data = {}
        self._mutex = threading.Lock()

    def check(self, key):
        with self._mutex:
            entry = self._data.get(key)
            if entry and entry.get("locked_until", 0) > time.time():
                return int(entry["locked_until"] - time.time()) + 1
        return 0

    def fail(self, key):
        now = time.time()
        with self._mutex:
            entry = self._data.get(key)
            if not entry or now - entry["first"] > self.window:
                entry = {"first": now, "count": 0}
            entry["count"] += 1
            if entry["count"] >= self.max_failures:
                entry["locked_until"] = now + self.lock
            self._data[key] = entry

    def reset(self, key):
        with self._mutex:
            self._data.pop(key, None)


def _throttle():
    """Her uygulama örneğinin kendi sayaç tablosu olur (testler ve çoklu uygulama birbirini etkilemez)."""
    return current_app.extensions.setdefault("login_throttle", LoginThrottle())


# ---------------------------------------------------------------- session
def login_user(person_id, session_version):
    session.clear()
    session["uid"] = person_id
    session["sv"] = session_version
    session.permanent = True
    g.pop("current_user", None)


def logout_user():
    session.clear()
    g.pop("current_user", None)


def refresh_session_version(session_version):
    """Kullanıcı kendi şifresini değiştirdiğinde mevcut oturumu geçerli tutar."""
    session["sv"] = session_version


def current_user():
    """Geçerli oturumdaki kişi (dict) veya None. İstek boyunca önbelleğe alınır."""
    if "current_user" in g:
        return g.current_user
    user = None
    uid = session.get("uid")
    if uid is not None:
        state = repo.get_auth_state(uid)
        if state and state["password_hash"] and state["is_active"] and state["session_version"] == session.get("sv"):
            user = repo.get_person(uid)
        else:
            session.clear()
    g.current_user = user
    return user


def authenticate(email, password, client_ip):
    """Başarılıysa kişiyi döner; aksi halde anlaşılır bir ServiceError fırlatır."""
    email = (email or "").strip() if isinstance(email, str) else ""
    if not email or not isinstance(password, str) or not password:
        raise ServiceError("E-posta ve şifre zorunludur.", 400, field="email" if not email else "password")

    key = f"{client_ip}|{email}"
    throttle = _throttle()
    wait = throttle.check(key)
    if wait:
        raise ServiceError(f"Çok fazla hatalı deneme. Lütfen {wait} saniye sonra tekrar deneyin.", 429)

    creds = repo.get_credentials_by_email(email)
    if creds is None or not creds["password_hash"] or not creds["is_active"]:
        check_password_hash(_DUMMY_HASH, password)  # zamanlama farkını azalt
        throttle.fail(key)
        # Hesabı olmayan (şifresi tanımlanmamış) veya pasife alınmış kişi ile hiç olmayan e-posta aynı yanıtı alır:
        # böylece sistemde hangi e-postaların kayıtlı olduğu dışarıdan anlaşılamaz.
        raise ServiceError("E-posta veya şifre hatalı.", 401)
    if not check_password_hash(creds["password_hash"], password):
        throttle.fail(key)
        raise ServiceError("E-posta veya şifre hatalı.", 401)

    throttle.reset(key)
    login_user(creds["id"], creds["session_version"])
    return repo.get_person(creds["id"])
