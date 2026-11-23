"""TaskFlow — Proje ve Görev Yönetim Sistemi. Flask uygulama fabrikası."""

import logging
import mimetypes
import os
import secrets
from datetime import timedelta

from flask import Flask, jsonify, redirect, render_template, request, url_for

from . import auth, database, demo_data, notifications
from .routes import api

APP_NAME = "TaskFlow"

# Windows kayıt defteri .js dosyalarını bazen text/plain olarak eşler; ES modülleri
# tarayıcıda yüklenebilsin diye doğru MIME türünü zorunlu kılıyoruz.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")


def _env_bool(name, default):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on", "evet"}


def _secret_key(instance_path):
    """SECRET_KEY ortam değişkeninden; yoksa instance/secret_key dosyasında kalıcı olarak üretilir."""
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = os.path.join(instance_path, "secret_key")
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(secrets.token_hex(32))
    with open(path, encoding="utf-8") as fh:
        return fh.read().strip()


def _configure_logging(app):
    """taskmanager.* log kayıtlarını instance/taskmanager.log dosyasına da yazar."""
    logger = logging.getLogger("taskmanager")
    logger.setLevel(logging.INFO)
    log_path = os.path.join(app.instance_path, "taskmanager.log")
    if not any(getattr(h, "baseFilename", None) == os.path.abspath(log_path) for h in logger.handlers):
        handler = logging.FileHandler(log_path, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s"))
        logger.addHandler(handler)


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    os.makedirs(app.instance_path, exist_ok=True)
    app.config.from_mapping(
        APP_NAME=APP_NAME,
        DATABASE=os.environ.get("TASKMANAGER_DB", os.path.join(app.instance_path, "taskmanager.sqlite3")),
        SEED_DEMO_DATA=_env_bool("SEED_DEMO_DATA", True),
        SHOW_DEMO_LOGIN_HINT=_env_bool("SHOW_DEMO_LOGIN_HINT", True),
        ALLOW_REGISTRATION=_env_bool("ALLOW_REGISTRATION", True),
        # Oturum
        SECRET_KEY=_secret_key(app.instance_path),
        SESSION_COOKIE_NAME="taskflow_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=_env_bool("SESSION_COOKIE_SECURE", False),  # HTTPS'te true yapın
        PERMANENT_SESSION_LIFETIME=timedelta(hours=int(os.environ.get("SESSION_HOURS", "12"))),
        MAX_CONTENT_LENGTH=3 * 1024 * 1024,  # profil fotoğrafı yüklemesi için üst sınır
        # E-posta (SMTP_HOST boşsa e-postalar gönderilmez, log'a yazılır)
        SMTP_HOST=os.environ.get("SMTP_HOST", ""),
        SMTP_PORT=int(os.environ.get("SMTP_PORT", "587")),
        SMTP_USERNAME=os.environ.get("SMTP_USERNAME", ""),
        SMTP_PASSWORD=os.environ.get("SMTP_PASSWORD", ""),
        SMTP_USE_TLS=_env_bool("SMTP_USE_TLS", True),
        SMTP_USE_SSL=_env_bool("SMTP_USE_SSL", False),
        MAIL_FROM=os.environ.get("MAIL_FROM", "TaskFlow <no-reply@localhost>"),
        MAILER=None,
        MAIL_ASYNC=_env_bool("MAIL_ASYNC", True),
        # Hatırlatma zamanlayıcısı
        REMINDER_INTERVAL_SECONDS=int(os.environ.get("REMINDER_INTERVAL_SECONDS", "300")),
        REMINDER_MAX_ATTEMPTS=int(os.environ.get("REMINDER_MAX_ATTEMPTS", "3")),
    )
    if test_config:
        app.config.update(test_config)
        if app.config.get("TESTING") and "SEED_DEMO_DATA" not in test_config:
            app.config["SEED_DEMO_DATA"] = False
        if app.config.get("TESTING") and "MAIL_ASYNC" not in test_config:
            app.config["MAIL_ASYNC"] = False  # testlerde e-postalar senkron gönderilir (doğrulanabilir)

    app.json.ensure_ascii = False  # Türkçe karakterler JSON'da okunur kalsın
    if not app.config.get("TESTING"):
        _configure_logging(app)

    database.init_app(app)
    notifications.init_app(app)
    app.register_blueprint(api)

    if app.config["SEED_DEMO_DATA"]:
        with app.app_context():
            if demo_data.seed_if_empty():
                logging.getLogger("taskmanager").info("Boş veritabanına örnek veriler yüklendi.")

    @app.context_processor
    def _inject_app_name():
        return {"app_name": app.config["APP_NAME"]}

    @app.after_request
    def _security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        if request.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.get("/")
    def index():
        if auth.current_user() is None:
            return redirect(url_for("login_page"))
        return render_template("index.html")

    @app.get("/login")
    def login_page():
        if auth.current_user() is not None:
            return redirect(url_for("index"))
        return render_template("login.html")

    @app.errorhandler(404)
    def not_found(err):
        if request.path.startswith("/api/"):
            return jsonify(error="Kaynak bulunamadı."), 404
        return err

    @app.errorhandler(405)
    def method_not_allowed(err):
        if request.path.startswith("/api/"):
            return jsonify(error="Bu HTTP yöntemi desteklenmiyor."), 405
        return err

    @app.errorhandler(413)
    def too_large(err):
        return jsonify(error="Yüklenen dosya çok büyük (en fazla 2 MB).", field="avatar"), 413

    return app
