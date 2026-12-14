"""Aşama 3 — Playwright ile gerçek tarayıcı (Chromium) testleri.

Kullanıcının gördüğü arayüz sınanır: form, uyarı mesajı, proje listesi ve sayfa yenileme.
Seçiciler erişilebilir adlarla yazılmıştır (get_by_label / get_by_role).

İki çalışma biçimi vardır; ikisinde de gerçek veritabanına yazılmaz:

1) Varsayılan (önerilen): test, uygulamayı GEÇİCİ bir SQLite veritabanıyla kendisi başlatır.
       python -m pytest tests/test_ui.py --headed -v

2) Laboratuvardaki gibi ayrı terminalde açık sunucuya karşı:
       (Terminal 1)  $env:TASKMANAGER_DB = "instance\\lab_test.sqlite3"; python run.py
       (Terminal 2)  python -m pytest tests/test_ui.py --headed -v --base-url http://127.0.0.1:5000

Giriş bilgileri (2. biçimde): varsayılan demo hesabı; LAB_EMAIL / LAB_PASSWORD ile değiştirilebilir.
Kanıt için:  --slowmo 600 (yavaş oynatma), --screenshot on, --video on  (çıktılar: test-results/)
"""

import os
import socket
import tempfile
import threading
import urllib.request
import uuid
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from taskmanager import create_app

EMAIL = os.environ.get("LAB_EMAIL", "ayse.yilmaz@example.com")
PASSWORD = os.environ.get("LAB_PASSWORD", "TaskFlow2026")


@pytest.fixture(scope="session")
def base_url(pytestconfig):
    """--base-url verilirse o sunucu kullanılır; verilmezse geçici veritabanlı bir sunucu başlatılır."""
    external = pytestconfig.getoption("base_url", default=None)
    if external:
        try:
            urllib.request.urlopen(external.rstrip("/") + "/login", timeout=5)
        except OSError as exc:
            pytest.fail(f"{external} adresinde çalışan bir sunucu yok ({exc}). Önce uygulamayı başlatın.")
        yield external.rstrip("/")
        return

    from werkzeug.serving import make_server

    db = Path(tempfile.mkdtemp(prefix="taskflow-ui-")) / "ui_test.sqlite3"
    app = create_app({"TESTING": True, "DATABASE": str(db), "SEED_DEMO_DATA": True})
    server = make_server("127.0.0.1", _free_port(), app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def unique_name(prefix="Lab Projesi"):
    """Her test kendi benzersiz verisini kullanır -> testler birbirinden bağımsızdır."""
    return f"{prefix} {uuid.uuid4().hex[:6]}"


def login(page: Page):
    page.goto("/login")
    form = page.locator("#loginForm")
    form.get_by_label("E-posta").fill(EMAIL)
    form.get_by_label("Şifre", exact=True).fill(PASSWORD)
    form.get_by_role("button", name="Giriş Yap").click()
    page.wait_for_url("**/#/projects")


def open_new_project_form(page: Page):
    page.get_by_role("main").get_by_role("button", name="Yeni Proje").click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible()
    return dialog


def api_project_names(page: Page):
    """Tarayıcının oturumuyla API'den proje adlarını okur (kaydın oluşup oluşmadığını doğrulamak için)."""
    return [p["name"] for p in page.request.get("/api/projects").json()]


def project_in_list(page: Page, name: str):
    """Üzerimdeki Projeler listesindeki proje kartı başlığı."""
    return page.locator("#projectCards").get_by_role("heading", name=name, exact=True)


# UI-01 — KK-04, KK-05: geçerli ad girilip "Proje Oluştur"a basılınca proje listede görünür
def test_create_project_from_ui(page: Page):
    login(page)
    name = unique_name()
    dialog = open_new_project_form(page)
    dialog.get_by_label("Proje Adı").fill(name)
    dialog.get_by_role("button", name="Proje Oluştur").click()
    expect(dialog).to_be_hidden()
    page.get_by_role("link", name="Üzerimdeki Projeler").first.click()
    expect(project_in_list(page, name)).to_be_visible()
    assert name in api_project_names(page)


# UI-02 — KK-01, KK-07: form boş gönderilirse uyarı görünür ve kayıt oluşmaz
def test_empty_form_shows_warning_and_creates_nothing(page: Page):
    login(page)
    before = api_project_names(page)
    dialog = open_new_project_form(page)
    dialog.get_by_role("button", name="Proje Oluştur").click()
    expect(dialog.get_by_text("Proje adı boş olamaz.")).to_be_visible()
    # yalnızca boşluk da aynı uyarıyı verir (KK-02)
    dialog.get_by_label("Proje Adı").fill("     ")
    dialog.get_by_role("button", name="Proje Oluştur").click()
    expect(dialog.get_by_text("Proje adı boş olamaz.")).to_be_visible()
    expect(dialog).to_be_visible()                 # form kapanmadı
    assert api_project_names(page) == before       # yeni kayıt yok


# UI-03 — KK-06: proje oluşturulduktan sonra sayfa yenilense de listede kalır
def test_project_persists_after_reload(page: Page):
    login(page)
    name = unique_name("Kalıcı Proje")
    dialog = open_new_project_form(page)
    dialog.get_by_label("Proje Adı").fill(name)
    dialog.get_by_role("button", name="Proje Oluştur").click()
    expect(dialog).to_be_hidden()
    page.goto("/#/projects")
    expect(project_in_list(page, name)).to_be_visible()
    page.reload()
    expect(project_in_list(page, name)).to_be_visible()


# UI-04 — KK-02, KK-03, KK-07: kenar boşlukları temizlenir; 101 karakter reddedilir
def test_trimming_and_length_limit_in_ui(page: Page):
    login(page)
    name = unique_name("Boşluklu")
    dialog = open_new_project_form(page)
    dialog.get_by_label("Proje Adı").fill("x" * 101)
    dialog.get_by_role("button", name="Proje Oluştur").click()
    expect(dialog.get_by_text("Proje adı en fazla 100 karakter olabilir.")).to_be_visible()
    assert "x" * 101 not in api_project_names(page)
    dialog.get_by_label("Proje Adı").fill(f"   {name}   ")
    dialog.get_by_role("button", name="Proje Oluştur").click()
    expect(dialog).to_be_hidden()
    page.goto("/#/projects")
    expect(project_in_list(page, name)).to_be_visible()   # boşluksuz adla listelenir
    assert name in api_project_names(page)
