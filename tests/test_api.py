"""Aşama 2 — Flask test client ile API / entegrasyon testleri (Flask + SQLite, tarayıcı yok).

İzole veritabanı: tests/conftest.py içindeki `app` fixture'ı her test için pytest'in geçici klasöründe
(tmp_path) yeni bir SQLite dosyası oluşturur: create_app({"TESTING": True, "DATABASE": <geçici yol>}).
Gerçek veritabanına (instance/taskmanager.sqlite3) yazılmaz; bunu test_real_database_is_untouched doğrular.

`client` fixture'ı (tests/conftest.py): geçici veritabanında bir hesap oluşturup giriş yapmış test
istemcisidir. Uygulamada API'ler oturum ister ve durum değiştiren isteklerde `X-Requested-With: fetch`
başlığı zorunludur (CSRF); tests/helpers.py → make_client() bu başlığı her isteğe ekler.

Çalıştırma:  python -m pytest tests/test_api.py -v
"""

import sqlite3
from pathlib import Path

import pytest

from helpers import PASSWORD, make_client
from taskmanager import create_app

REAL_DB = Path(__file__).resolve().parents[1] / "instance" / "taskmanager.sqlite3"


def project_names(client):
    res = client.get("/api/projects")
    assert res.status_code == 200
    return [p["name"] for p in res.get_json()]


# KK-04: geçerli proje SQLite veritabanına kaydedilir (201 Created)
def test_create_project(client, app):
    response = client.post("/api/projects", json={"name": "Web Sitesi"})
    assert response.status_code == 201
    assert response.get_json()["name"] == "Web Sitesi"
    # Kayıt gerçekten SQLite dosyasında
    conn = sqlite3.connect(app.config["DATABASE"])
    try:
        assert conn.execute("SELECT name FROM projects").fetchall() == [("Web Sitesi",)]
    finally:
        conn.close()


# KK-02: baştaki/sondaki boşluklar temizlenerek kaydedilir
def test_create_project_trims_whitespace(client):
    response = client.post("/api/projects", json={"name": "   Mobil Uygulama   "})
    assert response.status_code == 201
    assert response.get_json()["name"] == "Mobil Uygulama"
    assert project_names(client) == ["Mobil Uygulama"]


# KK-01 + KK-07: boş / yalnızca boşluk / eksik ad -> 400, anlaşılır mesaj, kayıt oluşmaz
@pytest.mark.parametrize("payload", [{"name": ""}, {"name": "   "}, {}, {"name": None}],
                         ids=["bos", "yalnizca-bosluk", "ad-alani-yok", "None"])
def test_reject_empty_name(client, payload):
    response = client.post("/api/projects", json=payload)
    assert response.status_code == 400
    body = response.get_json()
    assert body["field"] == "name"
    assert body["error"] == "Proje adı boş olamaz."
    assert project_names(client) == []


# KK-03 + KK-07: 100 karakter kabul, 101 karakter reddedilir (kayıt oluşmaz)
def test_name_length_limit(client):
    assert client.post("/api/projects", json={"name": "A" * 101}).status_code == 400
    assert client.post("/api/projects", json={"name": "A" * 101}).get_json()["error"] == \
        "Proje adı en fazla 100 karakter olabilir."
    assert project_names(client) == []
    assert client.post("/api/projects", json={"name": "A" * 100}).status_code == 201
    assert project_names(client) == ["A" * 100]


# KK-05: kaydedilen projeler GET /api/projects ile listelenir
def test_list_projects(client):
    for name in ["Alfa", "Beta", "Gama"]:
        assert client.post("/api/projects", json={"name": name}).status_code == 201
    assert sorted(project_names(client)) == ["Alfa", "Beta", "Gama"]


# KK-06: kayıtlar kalıcıdır — uygulama yeniden başlatılsa bile (aynı veritabanı dosyası) listelenir
def test_projects_persist_after_restart(client, app):
    client.post("/api/projects", json={"name": "Kalıcı Proje"})
    restarted = create_app({"TESTING": True, "DATABASE": app.config["DATABASE"]})
    again = make_client(restarted)
    assert again.post("/api/auth/login", json={"email": "ayse@example.com", "password": PASSWORD}).status_code == 200
    assert project_names(again) == ["Kalıcı Proje"]


# Kontrol listesi: test verileri gerçek uygulama veritabanına yazılmadı
def test_real_database_is_untouched(client, app, tmp_path):
    assert Path(app.config["DATABASE"]).parent == tmp_path      # test veritabanı geçici klasörde
    assert Path(app.config["DATABASE"]).resolve() != REAL_DB.resolve()
    before = _real_project_count()
    client.post("/api/projects", json={"name": "Yalnızca test"})
    assert _real_project_count() == before


def _real_project_count():
    if not REAL_DB.exists():
        return None
    conn = sqlite3.connect(f"file:{REAL_DB}?mode=ro", uri=True)  # salt okunur açılır
    try:
        return conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
    finally:
        conn.close()
