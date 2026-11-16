"""Proje ve Görev Yönetim Sistemi - Flask uygulama fabrikası."""

import os

from flask import Flask, jsonify, render_template, request

from . import database
from .routes import api


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        DATABASE=os.environ.get(
            "TASKMANAGER_DB", os.path.join(app.instance_path, "taskmanager.sqlite3")
        ),
    )
    if test_config:
        app.config.update(test_config)

    os.makedirs(app.instance_path, exist_ok=True)
    app.json.ensure_ascii = False  # Türkçe karakterler JSON'da okunur kalsın

    database.init_app(app)
    app.register_blueprint(api)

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
