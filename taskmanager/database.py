"""Veri erişimi katmanı: SQLite bağlantı yönetimi ve şema kurulumu."""

import sqlite3
from pathlib import Path

import click
from flask import current_app, g

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def connect(path: str) -> sqlite3.Connection:
    """Yabancı anahtar kontrolü açık, satırları sözlük gibi dönen bir bağlantı açar."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_db() -> sqlite3.Connection:
    """İstek boyunca tek bir bağlantı kullanılır (flask.g içinde saklanır)."""
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(_exc=None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db() -> None:
    """Şemayı uygular. Tablolar zaten varsa dokunmaz."""
    conn = connect(current_app.config["DATABASE"])
    try:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        conn.commit()
    finally:
        conn.close()


@click.command("init-db")
def init_db_command() -> None:
    """flask --app taskmanager init-db"""
    init_db()
    click.echo("Veritabanı hazır.")


def init_app(app) -> None:
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
    with app.app_context():
        init_db()
