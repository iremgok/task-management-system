"""Proje ve Görev Yönetim Sistemi - Flask uygulama fabrikası."""

import logging
import mimetypes
import os

from flask import Flask, jsonify, render_template, request

from . import database, demo_data, notifications
from .routes import api

# Windows kayıt defteri .js dosyalarını bazen text/plain olarak eşler; ES modülleri
# tarayıcıda yüklenebilsin diye doğru MIME türünü zorunlu kılıyoruz.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")


def _env_bool(name, default):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on", "evet"}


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
    app.config.from_mapping(
        DATABASE=os.environ.get("TASKMANAGER_DB", os.path.join(app.instance_path, "taskmanager.sqlite3")),
        SEED_DEMO_DATA=_env_bool("SEED_DEMO_DATA", True),
        # E-posta (SMTP_HOST boşsa e-postalar gönderilmez, log'a yazılır)
        SMTP_HOST=os.environ.get("SMTP_HOST", ""),
        SMTP_PORT=int(os.environ.get("SMTP_PORT", "587")),
        SMTP_USERNAME=os.environ.get("SMTP_USERNAME", ""),
        SMTP_PASSWORD=os.environ.get("SMTP_PASSWORD", ""),
        SMTP_USE_TLS=_env_bool("SMTP_USE_TLS", True),
        SMTP_USE_SSL=_env_bool("SMTP_USE_SSL", False),
        MAIL_FROM=os.environ.get("MAIL_FROM", "Görev Panosu <no-reply@localhost>"),
        MAILER=None,
        # Hatırlatma zamanlayıcısı
        REMINDER_INTERVAL_SECONDS=int(os.environ.get("REMINDER_INTERVAL_SECONDS", "300")),
        REMINDER_MAX_ATTEMPTS=int(os.environ.get("REMINDER_MAX_ATTEMPTS", "3")),
    )
    if test_config:
        app.config.update(test_config)
        if app.config.get("TESTING") and "SEED_DEMO_DATA" not in test_config:
            app.config["SEED_DEMO_DATA"] = False

    os.makedirs(app.instance_path, exist_ok=True)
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

    @app.get("/")
    def index():
        return render_template("index.html")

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

    return app
