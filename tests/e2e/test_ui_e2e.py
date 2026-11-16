"""Uçtan uca arayüz testleri (gerçek tarayıcı ile) — kabul kriterleri.

Varsayılan `pytest` çalıştırmasında atlanır. Çalıştırmak için:
    pip install -r requirements-dev.txt
    $env:RUN_E2E = "1"; pytest tests/e2e -v          (PowerShell)
    RUN_E2E=1 pytest tests/e2e -v                    (bash)

Tarayıcı olarak sistemde kurulu Microsoft Edge kullanılır (E2E_BROWSER_CHANNEL ile değiştirilebilir,
ör. "chrome"). Ekran görüntüleri tests/e2e/screenshots/ klasörüne kaydedilir.
"""

import os
import sys
import threading
from datetime import date, timedelta
from pathlib import Path

import pytest

if os.environ.get("RUN_E2E") != "1":
    pytest.skip("E2E testleri için RUN_E2E=1 ayarlayın.", allow_module_level=True)

sync_api = pytest.importorskip("playwright.sync_api")
from werkzeug.serving import make_server  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from taskmanager import create_app  # noqa: E402

SHOTS = Path(__file__).with_name("screenshots")
ADMIN = ("ayse.yilmaz@example.com", "TaskFlow2026")      # demo yönetici
MEMBER = ("can.ozturk@example.com", "TaskFlow2026")      # demo kullanıcı (yalnızca 1 projenin üyesi)
MODAL = ".modal-overlay:not(.is-closing) .modal"


class RecordingMailer:
    name = "test"

    def __init__(self):
        self.sent = []

    def send(self, to, subject, body):
        self.sent.append((to, subject))


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    db = tmp_path_factory.mktemp("e2e") / "e2e.sqlite3"
    mailer = RecordingMailer()
    app = create_app({"TESTING": True, "DATABASE": str(db), "SEED_DEMO_DATA": True,
                      "SHOW_DEMO_LOGIN_HINT": True, "MAILER": mailer})
    srv = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield {"url": f"http://127.0.0.1:{srv.server_port}", "mailer": mailer, "app": app}
    srv.shutdown()


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch(channel=os.environ.get("E2E_BROWSER_CHANNEL", "msedge"), headless=True)
        yield b
        b.close()


def _new_page(browser, server, request, **ctx_kwargs):
    ctx = browser.new_context(locale="tr-TR", **ctx_kwargs)
    pg = ctx.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    # Doğrulama testlerinde bilinçli 4xx yanıtlarını tarayıcı "Failed to load resource" olarak loglar.
    pg.on("console", lambda m: pg.errors.append(m.text)
          if m.type == "error" and not m.text.startswith("Failed to load resource") else None)
    return ctx, pg


@pytest.fixture
def anon_page(browser, server, request):
    ctx, pg = _new_page(browser, server, request, viewport={"width": 1440, "height": 960})
    pg.goto(server["url"] + "/login")
    yield pg
    _teardown(ctx, pg, request)


@pytest.fixture
def page(browser, server, request):
    """Demo yönetici (Ayşe) olarak giriş yapılmış sayfa."""
    ctx, pg = _new_page(browser, server, request, viewport={"width": 1440, "height": 960})
    login(pg, server, *ADMIN)
    yield pg
    _teardown(ctx, pg, request)


def _teardown(ctx, pg, request):
    if getattr(request.node, "rep_call", None) and request.node.rep_call.failed:
        SHOTS.mkdir(exist_ok=True)
        pg.screenshot(path=SHOTS / f"FAILED-{request.node.name}.png")
    errors = list(pg.errors)
    ctx.close()
    assert errors == [], f"Tarayıcı hataları: {errors}"


def login(pg, server, email, password):
    pg.goto(server["url"] + "/login")
    pg.fill("#loginEmail", email)
    pg.fill("#loginPassword", password)
    pg.click("#loginSubmit")
    pg.wait_for_selector("#viewProjects:not([hidden]) .project-card, #viewProjects:not([hidden]) .empty-state")


def api(pg, path, method="GET", body=None):
    return pg.evaluate(
        """async ([path, method, body]) => {
            const r = await fetch(path, {method, headers: {'Content-Type': 'application/json', 'X-Requested-With': 'fetch'},
                                         body: body ? JSON.stringify(body) : undefined});
            return {status: r.status, data: await r.json()};
        }""",
        [path, method, body],
    )


def open_project(pg, name):
    pg.locator(".project-card", has_text=name).click()
    pg.wait_for_selector(".board-column .task-card, .board-column .column-empty")
    pid = int(pg.evaluate("location.hash.split('/').pop()"))
    return pid


def board(pg, pid):
    return api(pg, f"/api/projects/{pid}/tasks")["data"]


def choose(pg, trigger, label):
    trigger.click()
    pg.locator(".select-popup:not(.closing) .select-option", has_text=label).first.click()


def drag(pg, source, target):
    source.scroll_into_view_if_needed()
    box = source.bounding_box()
    tbox = target.bounding_box()
    pg.mouse.move(box["x"] + 30, box["y"] + 20)
    pg.mouse.down()
    pg.mouse.move(box["x"] + 40, box["y"] + 30, steps=3)
    pg.mouse.move(tbox["x"] + tbox["width"] / 2, tbox["y"] + 60, steps=12)
    assert target.evaluate("el => el.classList.contains('is-drop-target')")
    pg.mouse.up()


# ======================================================================
# 1. Giriş ve hesap oluşturma
# ======================================================================
def test_login_errors_and_success(anon_page, server):
    pg = anon_page
    SHOTS.mkdir(exist_ok=True)
    assert "TaskFlow" in pg.title()
    pg.wait_for_selector("#demoHint:not([hidden])")
    pg.screenshot(path=SHOTS / "login.png")

    pg.click("#loginSubmit")
    assert pg.locator('#loginForm [data-field="email"].has-error').count() == 1
    pg.fill("#loginEmail", ADMIN[0])
    pg.fill("#loginPassword", "YanlisSifre1")
    pg.click("#loginSubmit")
    pg.wait_for_selector(".auth-notice-error")
    assert "E-posta veya şifre hatalı" in pg.locator("#authNotice").inner_text()

    pg.locator("#demoHint button").click()
    pg.click("#loginSubmit")
    pg.wait_for_selector("#viewProjects:not([hidden]) .project-card")
    assert pg.evaluate("location.hash") == "#/projects"
    assert "Ayşe Yılmaz" in pg.locator("#userChip").inner_text()

    # protected page without session -> login
    pg.click("#logoutBtn")
    pg.wait_for_url("**/login")
    pg.goto(server["url"] + "/")
    assert pg.url.endswith("/login")


def test_register_new_account(anon_page):
    pg = anon_page
    pg.click("#tabRegister")
    pg.fill("#regName", "Yeni Kullanıcı")
    pg.fill("#regEmail", "Yeni@x.com")
    pg.fill("#regPassword", "kisa")
    pg.fill("#regPassword2", "kisa")
    pg.click("#registerSubmit")
    assert pg.locator('#registerForm [data-field="password"].has-error').count() == 1
    pg.fill("#regPassword", "Guclu1234")
    pg.fill("#regPassword2", "Farkli1234")
    pg.click("#registerSubmit")
    assert pg.locator('#registerForm [data-field="password_confirm"].has-error').count() == 1
    pg.fill("#regPassword2", "Guclu1234")
    pg.click("#registerSubmit")
    # 3. Kullanıcı yalnızca kendi projelerini görür: yeni hesabın projesi yok
    pg.wait_for_selector("#viewProjects:not([hidden]) .empty-state")
    assert pg.locator(".project-card").count() == 0
    assert api(pg, "/api/projects")["data"] == []


# ======================================================================
# 2. Hesabım
# ======================================================================
def test_account_view_and_edit(page, server):
    page.click("#navAccount")
    page.wait_for_selector("#viewAccount:not([hidden]) .account-hero")
    assert page.locator("#accEmail").input_value() == ADMIN[0]
    page.fill("#accPhone", "+90 532 999 88 77")
    page.locator("#viewAccount form").first.locator("button[type=submit]").click()
    page.wait_for_selector(".toast-success")
    assert api(page, "/api/auth/me")["data"]["phone"] == "+90 532 999 88 77"

    # profil fotoğrafı
    png = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                        "1f15c4890000000d49444154789c6360f8cfc0f01f0005000201e2b1f4e40000000049454e44ae426082")
    page.set_input_files("#avatarInput", files=[{"name": "foto.png", "mimeType": "image/png", "buffer": png}])
    page.wait_for_selector(".account-avatar .avatar img")
    assert page.locator("#userChip .avatar img").count() == 1
    SHOTS.mkdir(exist_ok=True)
    page.screenshot(path=SHOTS / "account.png", full_page=True)

    # şifre değiştirme: hatalı mevcut şifre
    page.fill("#accCurrent", "Yanlis1234")
    page.fill("#accNew", "YeniSifre42")
    page.fill("#accConfirm", "YeniSifre42")
    page.locator("#viewAccount form").nth(1).locator("button[type=submit]").click()
    page.wait_for_selector('[data-field="current_password"].has-error')
    # doğru şifreyle değiştir, sonra geri al (diğer testler demo şifresini kullanıyor)
    page.fill("#accCurrent", ADMIN[1])
    page.locator("#viewAccount form").nth(1).locator("button[type=submit]").click()
    page.wait_for_selector(".toast-success >> text=Şifreniz değiştirildi")
    assert api(page, "/api/me/password", "PUT", {"current_password": "YeniSifre42", "new_password": ADMIN[1]})["status"] == 200


# ======================================================================
# 3. Yalnızca üye olunan projeler / 4. Silme seçenekleri yok
# ======================================================================
def test_member_sees_only_own_projects(browser, server, request):
    ctx, pg = _new_page(browser, server, request, viewport={"width": 1440, "height": 960})
    try:
        login(pg, server, *MEMBER)
        names = pg.locator(".project-card .pc-title").all_inner_texts()
        assert names == ["Kurumsal Web Sitesi Yenileme"]
        assert pg.locator("#projectNav .nav-item").count() == 1
        # Üye olmadığı projeye URL ile gitmeye çalışmak
        others = [2, 3]
        pg.goto(server["url"] + f"/#/project/{others[0]}")
        pg.wait_for_selector(".toast-error")
        assert pg.evaluate("location.hash") == "#/projects"
        assert api(pg, f"/api/projects/{others[0]}/tasks")["status"] == 404
        # Yürütücü olmayan üye: proje düzenleme ve üye ekleme gizli, yönetici olmayan: kullanıcı ekleme gizli
        open_project(pg, "Kurumsal Web Sitesi Yenileme")
        assert not pg.locator("#editProjectBtn").is_visible()
        assert not pg.locator("#memberAdd").is_visible()
        assert not pg.locator("#addPersonBtn").is_visible()
    finally:
        _teardown(ctx, pg, request)


def test_no_project_or_person_delete_anywhere(page):
    pid = open_project(page, "Kurumsal Web Sitesi Yenileme")
    content = page.content()
    assert "Projeyi sil" not in content
    assert "Kişileri Göster" not in content
    assert page.locator("#deleteProjectBtn").count() == 0
    page.click("#navPeople")
    page.wait_for_selector(".people-list .person-row")
    assert page.locator('.people-list [aria-label$=" sil"]').count() == 0
    assert "Sil" not in page.locator(".people-list").inner_text()
    page.keyboard.press("Escape")
    assert api(page, f"/api/projects/{pid}", "DELETE")["status"] == 405
    assert api(page, "/api/people/2", "DELETE")["status"] == 405


# ======================================================================
# 5. Görev silme
# ======================================================================
def test_task_delete_with_confirmation(page):
    pid = open_project(page, "Müşteri Destek Portalı")
    before = board(page, pid)["tasks"]
    card = page.locator(".board-column[data-status='Yapılacak'] .task-card").first
    task_id = int(card.get_attribute("data-id"))
    card.hover()
    card.locator(".card-menu").click()
    page.locator(".menu:not(.closing) .menu-item.is-danger").click()
    page.wait_for_selector(f"{MODAL} .confirm-details")
    assert "Yalnızca bu görev silinir" in page.locator(MODAL).inner_text()
    page.locator(f"{MODAL} .btn-danger").click()
    page.wait_for_selector(f".task-card[data-id='{task_id}']", state="detached")
    after = board(page, pid)["tasks"]
    assert len(after) == len(before) - 1 and all(t["id"] != task_id for t in after)


# ======================================================================
# 6. Yürütücü seçimi / 7. Puanlar / 8. Karakter sınırları
# ======================================================================
def test_create_task_with_lead_and_effort_points(page):
    pid = open_project(page, "Kurumsal Web Sitesi Yenileme")
    data = board(page, pid)
    next_number = max(t["task_number"] for t in data["tasks"]) + 1
    leads = [m["name"] for m in data["members"] if m["project_role"] == "Yürütücü"]
    other = next(m["name"] for m in data["members"] if m["project_role"] == "Üye")
    due = (date.today() + timedelta(days=1)).isoformat()

    page.click("#toggleTaskForm")
    page.wait_for_timeout(350)
    form = page.locator("#taskCreate")
    SHOTS.mkdir(exist_ok=True)
    page.screenshot(path=SHOTS / "task-form.png")

    # puan seçenekleri yalnızca 1,2,3,5,8,13
    assert form.locator(".effort-option").all_inner_texts() == ["1", "2", "3", "5", "8", "13"]

    # yürütücü listesinde yalnızca Yürütücü rolündekiler
    form.locator('[data-field="lead_person_id"] .select-trigger').click()
    options = page.locator(".select-popup:not(.closing) .select-option .select-text").all_inner_texts()
    assert options[0] == "Belirtilmemiş" and set(options[1:]) == set(leads)  # yalnızca Yürütücüler
    page.keyboard.press("Escape")

    # başlık sınırı: yalnızca boşluk ve 151 karakter reddedilir
    form.locator("input[type=text]").fill("     ")
    form.locator("button[type=submit]").click()
    assert "boş olamaz" in form.locator('[data-field="title"] .field-error').inner_text()
    form.locator("input[type=text]").fill("x" * 151)
    form.locator("button[type=submit]").click()
    assert "150" in form.locator('[data-field="title"] .field-error').inner_text()

    form.locator("input[type=text]").fill("  E2E: rapor hazırla  ")
    form.locator("textarea").nth(0).fill("Aylık rapor taslağı")
    form.locator("textarea").nth(1).fill("Finans ekibinden veri bekleniyor")
    choose(page, form.locator('[data-field="lead_person_id"] .select-trigger'), leads[-1])
    choose(page, form.locator('[data-field="assigned_person_id"] .select-trigger'), other)
    form.locator("input[type=date]").fill(due)
    form.locator('.effort-option[data-points="8"]').click()
    form.locator('.tag-option[data-tag="RESEARCH"]').click()
    form.locator("button[type=submit]").click()

    page.wait_for_selector(".task-card:has-text('E2E: rapor hazırla')")
    task = next(t for t in board(page, pid)["tasks"] if t["title"] == "E2E: rapor hazırla")
    assert task["task_number"] == next_number
    assert (task["lead_person_name"], task["assigned_person_name"]) == (leads[-1], other)
    assert (task["effort_points"], task["tag"], task["due_date"], task["status"]) == (8, "RESEARCH", due, "Yapılacak")
    card = page.locator(f".task-card[data-id='{task['id']}']")
    assert card.locator(".card-id").inner_text() == f"#{next_number}"
    assert leads[-1] in card.locator(".card-lead").inner_text()
    assert "Yarın" in card.inner_text()


def test_project_name_limits(page):
    page.click("#projectsNewBtn")
    page.fill(f"{MODAL} input", "    ")
    page.locator(f"{MODAL} .btn-primary").click()
    assert page.locator(f'{MODAL} [data-field="name"].has-error').count() == 1
    page.fill(f"{MODAL} input", "x" * 101)
    page.locator(f"{MODAL} .btn-primary").click()
    assert "100" in page.locator(f'{MODAL} [data-field="name"] .field-error').inner_text()
    page.fill(f"{MODAL} input", "  E2E Projesi  ")
    page.locator(f"{MODAL} .btn-primary").click()
    page.wait_for_function("document.querySelector('#projectTitle')?.textContent === 'E2E Projesi'")
    assert page.locator("#projectRole").inner_text() == "Yürütücü"  # oluşturan Yürütücü olur
    # yeni projenin ilk görevi #1
    page.click("#toggleTaskForm")
    page.wait_for_timeout(300)
    page.locator("#taskCreate input[type=text]").fill("İlk görev")
    page.locator("#taskCreate button[type=submit]").click()
    page.wait_for_selector(".task-card .card-id >> text=#1")


# ======================================================================
# 9. E-posta (harfe duyarlı) / 10. Mükerrer üyelik
# ======================================================================
def test_case_sensitive_email_in_user_admin(page):
    page.click("#navPeople")
    page.wait_for_selector(".people-list .person-row")
    for name, email in [("Ali Büyük", "Ali@x.com"), ("Ali Küçük", "ali@x.com")]:
        page.locator(".people-toolbar .btn-primary").click()
        modal = page.locator(MODAL).last
        modal.locator("input[type=text]").fill(name)
        modal.locator("input[type=email]").fill(email)
        modal.locator("input[type=password]").fill("Parola1234")
        modal.locator(".btn-primary").click()
        page.wait_for_selector(f".people-list >> text={email}")
    page.locator(".people-toolbar .btn-primary").click()
    modal = page.locator(MODAL).last
    modal.locator("input[type=text]").fill("Kopya")
    modal.locator("input[type=email]").fill("ali@x.com")
    modal.locator("input[type=password]").fill("Parola1234")
    modal.locator(".btn-primary").click()
    modal.locator('[data-field="email"].has-error').wait_for()
    assert "zaten kayıtlı" in modal.locator('[data-field="email"] .field-error').inner_text()


def test_member_add_list_excludes_existing_members(page):
    pid = open_project(page, "Kurumsal Web Sitesi Yenileme")
    members = {m["name"] for m in board(page, pid)["members"]}
    page.locator("#memberSelect").click()
    options = set(page.locator(".select-popup:not(.closing) .select-option .select-text").all_inner_texts())
    assert options and not (options & members)
    page.locator(".select-popup:not(.closing) .select-option").first.click()
    page.click("#memberAddBtn")
    page.wait_for_function(f"document.querySelectorAll('.member-chip').length === {len(members) + 1}")
    assert api(page, f"/api/projects/{pid}/members", "POST", {"person_id": board(page, pid)["members"][0]["id"]})["status"] == 409


# ======================================================================
# 12-13. Açık iş yükü / 14-15. Kanban + sürükle-bırak / 17. #1
# ======================================================================
def test_stats_show_open_and_unassigned_points(page):
    pid = open_project(page, "Kurumsal Web Sitesi Yenileme")
    s = board(page, pid)["stats"]
    values = page.locator(".stat-value").all_inner_texts()
    subs = page.locator(".stat-sub").all_inner_texts()
    assert values == [str(s["open_count"]), str(s["in_progress_count"]), str(s["done_count"]), str(s["unassigned_open_count"])]
    assert subs[0] == f"{s['open_points']} puan açık iş yükü"
    assert subs[3] == f"{s['unassigned_open_points']} puan açık iş yükü"
    SHOTS.mkdir(exist_ok=True)
    page.screenshot(path=SHOTS / "desktop.png", full_page=True)


def test_kanban_columns_and_drag_drop(page):
    pid = open_project(page, "Mobil Uygulama v2.0")
    titles = page.locator(".column-title").all_inner_texts()
    assert [t.upper() for t in titles] == ["YAPILACAK", "DEVAM EDİYOR", "TAMAMLANDI"]
    bgs = page.locator(".board-column").evaluate_all("els => els.map(e => getComputedStyle(e).backgroundColor)")
    assert len(set(bgs)) == 3  # her sütun farklı soft arka plan

    before = board(page, pid)
    card = page.locator(".board-column[data-status='Yapılacak'] .task-card").first
    task_id = int(card.get_attribute("data-id"))
    drag(page, card, page.locator(".board-column[data-status='Devam Ediyor']"))
    page.wait_for_selector(f".board-column[data-status='Devam Ediyor'] .task-card[data-id='{task_id}']")
    page.wait_for_timeout(400)
    after = board(page, pid)
    assert next(t for t in after["tasks"] if t["id"] == task_id)["status"] == "Devam Ediyor"
    assert after["stats"]["in_progress_count"] == before["stats"]["in_progress_count"] + 1
    page.reload()
    page.wait_for_selector(f".board-column[data-status='Devam Ediyor'] .task-card[data-id='{task_id}']")

    drag(page, page.locator(f".task-card[data-id='{task_id}']"), page.locator(".board-column[data-status='Tamamlandı']"))
    page.wait_for_selector(f".board-column[data-status='Tamamlandı'] .task-card[data-id='{task_id}']")
    page.wait_for_timeout(400)
    assert page.locator(".stat-value").nth(2).inner_text() == str(board(page, pid)["stats"]["done_count"])


def test_demo_tasks_numbered_from_one(page):
    for name in ["Kurumsal Web Sitesi Yenileme", "Mobil Uygulama v2.0", "Müşteri Destek Portalı"]:
        page.goto(page.url.split("#")[0] + "#/projects")
        pid = open_project(page, name)
        numbers = sorted(t["task_number"] for t in board(page, pid)["tasks"])
        assert numbers[0] == 1
        assert page.locator(".card-id", has_text="#1").filter(has_text="#1").count() >= 1


def test_member_popover(page):
    pid = open_project(page, "Kurumsal Web Sitesi Yenileme")
    m = max(board(page, pid)["members"], key=lambda x: x["total_tasks"])
    page.locator(".member-trigger", has_text=m["name"]).hover()
    page.wait_for_selector(".popover.is-visible")
    page.wait_for_timeout(200)
    values = page.locator(".popover .pop-stat-value").all_inner_texts()
    assert values[:5] == [str(m["total_tasks"]), str(m["earned_points"]), str(m["done_count"]),
                          str(m["in_progress_count"]), str(m["overdue_count"])]


# ======================================================================
# 16. Sidebar
# ======================================================================
def test_sidebar_collapse_expand(page):
    assert "Menüyü daralt" not in page.locator("#sidebar").inner_text()
    assert page.locator("#sidebar").evaluate("el => el.getBoundingClientRect().width") == 264
    for label in ["Üzerimdeki Projeler", "Kişiler", "Bildirimler", "Hesabım"]:
        assert label in page.locator("#sidebar").inner_text()
    page.click("#collapseBtn")
    page.wait_for_timeout(400)
    assert page.locator("#sidebar").evaluate("el => el.getBoundingClientRect().width") == 72
    assert page.locator("#navAccount .nav-label").evaluate("el => getComputedStyle(el).opacity") == "0"
    page.locator("#navAccount").hover()
    page.wait_for_selector(".tooltip.is-visible >> text=Hesabım")
    SHOTS.mkdir(exist_ok=True)
    page.screenshot(path=SHOTS / "sidebar-collapsed.png")
    page.reload()
    page.wait_for_selector(".project-card")
    assert page.locator("#app").evaluate("el => el.classList.contains('sidebar-collapsed')"), "durum korunmalı"
    page.click("#collapseBtn")
    page.wait_for_timeout(400)
    assert page.locator("#sidebar").evaluate("el => el.getBoundingClientRect().width") == 264


# ======================================================================
# Bildirimler
# ======================================================================
def test_notifications_run(page, server):
    server["mailer"].sent.clear()
    page.click("#navNotifications")
    page.wait_for_selector(".notif-info")
    page.locator(f"{MODAL} .modal-foot .btn").click()
    page.wait_for_selector(".toast-success")
    page.wait_for_selector(".notif-row")
    assert len(server["mailer"].sent) >= 1
    sent = len(server["mailer"].sent)
    page.locator(f"{MODAL} .modal-foot .btn").click()
    page.wait_for_timeout(500)
    assert len(server["mailer"].sent) == sent


# ======================================================================
# 18. Mobil
# ======================================================================
def test_mobile_layout_and_touch_drag(browser, server, request):
    ctx, pg = _new_page(browser, server, request, viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    try:
        pg.goto(server["url"] + "/login")
        assert pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        SHOTS.mkdir(exist_ok=True)
        pg.screenshot(path=SHOTS / "mobile-login.png", full_page=True)
        login(pg, server, *ADMIN)
        assert pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        pg.screenshot(path=SHOTS / "mobile-projects.png", full_page=True)
        pid = open_project(pg, "Mobil Uygulama v2.0")
        assert pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "yatay taşma olmamalı"
        pg.screenshot(path=SHOTS / "mobile.png", full_page=True)

        pg.tap("#menuBtn")
        pg.wait_for_timeout(300)
        assert pg.locator("#app").evaluate("el => el.classList.contains('drawer-open')")
        pg.screenshot(path=SHOTS / "mobile-drawer.png")
        pg.tap("#sidebarBackdrop", position={"x": 370, "y": 400})
        pg.wait_for_timeout(300)

        card = pg.locator(".board-column[data-status='Yapılacak'] .task-card").first
        card.scroll_into_view_if_needed()
        task_id = int(card.get_attribute("data-id"))
        target = pg.locator(".board-column[data-status='Devam Ediyor'] .column-head")
        cdp = ctx.new_cdp_session(pg)
        box = card.bounding_box()
        x, y = box["x"] + 40, box["y"] + 20

        def touch(kind, px, py):
            cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [] if kind == "touchEnd" else [{"x": px, "y": py}]})

        touch("touchStart", x, y)
        pg.wait_for_timeout(450)
        edge_y = 844 - 20
        for i in range(1, 11):
            touch("touchMove", x, y + (edge_y - y) * i / 10)
            pg.wait_for_timeout(16)
        for _ in range(200):
            if target.bounding_box()["y"] < 600:
                break
            pg.wait_for_timeout(20)
        tbox = target.bounding_box()
        for i in range(1, 6):
            touch("touchMove", x, edge_y + (tbox["y"] + 18 - edge_y) * i / 5)
            pg.wait_for_timeout(16)
        touch("touchEnd", 0, 0)
        pg.wait_for_selector(f".board-column[data-status='Devam Ediyor'] .task-card[data-id='{task_id}']", timeout=5000)
        assert next(t for t in board(pg, pid)["tasks"] if t["id"] == task_id)["status"] == "Devam Ediyor"
    finally:
        _teardown(ctx, pg, request)
