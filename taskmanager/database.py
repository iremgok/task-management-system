"""Veri erişimi katmanı: SQLite bağlantı yönetimi, şema kurulumu ve sürüm geçişleri."""

import logging
import sqlite3
from pathlib import Path

import click
from flask import current_app, g

SCHEMA_PATH = Path(__file__).with_name("schema.sql")
SCHEMA_VERSION = 2

logger = logging.getLogger("taskmanager.database")

# Sürüm 1 -> 2:
#  * tasks: description, note, tag, due_date sütunları
#  * people: phone sütunu; e-posta benzersizliği büyük/küçük harfe duyarlı hale gelir
#    (COLLATE NOCASE kaldırılır; SQLite'ta bu yalnızca tablo yeniden kurularak yapılabilir)
#  * task_notifications ve app_meta tabloları (schema.sql ile oluşturulur)
_MIGRATION_V2 = """
PRAGMA foreign_keys = OFF;
BEGIN;
ALTER TABLE tasks ADD COLUMN description TEXT NOT NULL DEFAULT '';
ALTER TABLE tasks ADD COLUMN note TEXT NOT NULL DEFAULT '';
ALTER TABLE tasks ADD COLUMN tag TEXT NOT NULL DEFAULT 'FEATURE'
    CHECK (tag IN ('FEATURE', 'FIX', 'BUG', 'IMPROVEMENT', 'RESEARCH', 'DOCUMENTATION'));
ALTER TABLE tasks ADD COLUMN due_date TEXT NULL
    CHECK (due_date IS NULL OR date(due_date) IS due_date);

CREATE TABLE people_v2 (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    name  TEXT    NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 100),
    email TEXT    NOT NULL UNIQUE CHECK (length(trim(email)) >= 1),
    phone TEXT    NULL
);
INSERT INTO people_v2 (id, name, email) SELECT id, substr(trim(name), 1, 100), email FROM people;
DROP TABLE people;
ALTER TABLE people_v2 RENAME TO people;
COMMIT;
PRAGMA foreign_keys = ON;
"""


def connect(path: str) -> sqlite3.Connection:
    """Yabancı anahtar kontrolü açık, satırları sözlük gibi dönen bir bağlantı açar."""
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_db() -> sqlite3.Connection:
    """İstek (veya uygulama bağlamı) boyunca tek bir bağlantı kullanılır."""
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(_exc=None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def _table_exists(conn, name):
    row = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone()
    return row is not None


def migrate(conn: sqlite3.Connection) -> None:
    """Veritabanını en güncel şema sürümüne getirir. Mevcut veriler korunur."""
    version = conn.execute("PRAGMA user_version").fetchone()[0]

    if version == 0 and _table_exists(conn, "projects"):
        version = 1  # user_version kullanılmadan önce oluşturulmuş ilk sürüm

    if version == 1:
        logger.info("Veritabanı sürüm 1'den 2'ye yükseltiliyor...")
        try:
            conn.executescript(_MIGRATION_V2)
        except Exception:
            conn.rollback()
            conn.execute("PRAGMA foreign_keys = ON")
            raise
        version = 2

    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    conn.commit()


def init_db() -> None:
    conn = connect(current_app.config["DATABASE"])
    try:
        migrate(conn)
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
