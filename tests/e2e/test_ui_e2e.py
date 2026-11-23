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


def logout_two_step(pg, trigger):
    pg.click(trigger)
    pg.click("#twoStepNext")                       # 1. adım: bilgilendirme
    assert pg.locator("#twoStepConfirm").is_disabled()
    pg.check("#logoutConfirmCheck")                # 2. adım: kesin onay
    pg.click("#twoStepConfirm")
    pg.wait_for_url("**/login")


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

    # Hesaptan çık: 2 adımlı onay
    logout_two_step(pg, "#logoutBtn")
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
    page.click("#userChip")  # Hesabım, sidebar'daki profil fotoğrafından açılır
    page.wait_for_selector("#viewAccount:not([hidden]) .account-hero")
    text = page.locator("#viewAccount").inner_text()
    for removed in ["Profil bilgilerinizi, fotoğrafınızı ve şifrenizi yönetin.", "birebir aynı yazımla", "İsteğe bağlı", "10–15 hane"]:
        assert removed not in text
    assert page.locator(".seg-tab").all_inner_texts()[:2] == ["Hesap Bilgisi", "Şifre Değiştir"]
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
    page.click("#accTab-password")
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
        assert not pg.locator("#toggleMemberAdd").is_visible()
        assert pg.locator("#addPersonBtn").count() == 0  # proje içinden sıfırdan kişi oluşturma yok
    finally:
        _teardown(ctx, pg, request)


def test_no_hard_delete_for_projects_or_people(page):
    pid = open_project(page, "Kurumsal Web Sitesi Yenileme")
    content = page.content()
    assert "Projeyi sil" not in content
    assert "Kişileri Göster" not in content
    assert page.locator("#deleteProjectBtn").count() == 0
    page.click("#navPeople")
    page.wait_for_selector(".people-list .person-row")
    assert page.locator('.people-list [aria-label$=" sil"]').count() == 0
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
    assert "Yalnızca bu görev ve alt görevleri silinir" in page.locator(MODAL).inner_text()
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
    assert form.locator(".effort-option").all_inner_texts() == ["0", "1", "2", "3", "5", "8", "13"]

    # yürütücü listesinde yalnızca Yürütücü rolündekiler
    form.locator('[data-field="lead_person_id"] .select-trigger').click()
    options = page.locator(".select-popup:not(.closing) .select-option .select-text").all_inner_texts()
    assert options[0] == "Belirtilmemiş" and set(options[1:]) == set(leads)  # yalnızca Yürütücüler
    page.keyboard.press("Escape")

    # başlık sınırı: yalnızca boşluk ve 151 karakter reddedilir
    form.locator("input[type=text]").first.fill("     ")
    form.locator("button[type=submit]").click()
    assert "boş olamaz" in form.locator('[data-field="title"] .field-error').inner_text()
    form.locator("input[type=text]").first.fill("x" * 151)
    form.locator("button[type=submit]").click()
    assert "150" in form.locator('[data-field="title"] .field-error').inner_text()

    form.locator("input[type=text]").first.fill("  E2E: rapor hazırla  ")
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
    # Kart sade: yalnızca başlık, #numara, etiket ve avatar; diğer ayrıntılar popup'ta
    assert card.locator(".card-lead, .chip").count() == 0
    card.hover()
    page.wait_for_selector(".popover.task-preview.is-visible")
    preview = page.locator(".popover.task-preview").inner_text()
    assert leads[-1] in preview and "Son teslim yarın" in preview and "8 puan" in preview and "Aylık rapor taslağı" in preview
    assert "Fibonacci" not in page.content()


def test_project_name_limits(page):
    page.click("#projectsNewBtn")
    page.fill(f"{MODAL} input[type=text]", "    ")
    page.locator(f"{MODAL} .btn-primary").click()
    assert page.locator(f'{MODAL} [data-field="name"].has-error').count() == 1
    page.fill(f"{MODAL} input[type=text]", "x" * 101)
    page.locator(f"{MODAL} .btn-primary").click()
    assert "100" in page.locator(f'{MODAL} [data-field="name"] .field-error').inner_text()
    page.fill(f"{MODAL} input[type=text]", "  E2E Projesi  ")
    page.locator(f"{MODAL} .btn-primary").click()
    page.wait_for_function("document.querySelector('#projectTitle')?.textContent === 'E2E Projesi'")
    assert page.locator("#projectRole").inner_text() == "Proje Lideri"  # oluşturan Proje Lideri (Yürütücü) olur
    # yeni projenin ilk görevi #1
    page.click("#toggleTaskForm")
    page.wait_for_timeout(300)
    page.locator("#taskCreate input[type=text]").first.fill("İlk görev")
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
    page.click("#toggleMemberAdd")
    page.wait_for_timeout(300)
    page.locator("#memberSelect").click()
    options = set(page.locator(".select-popup:not(.closing) .select-option .select-text").all_inner_texts())
    assert options and not (options & members)
    page.locator(".select-popup:not(.closing) .select-option").first.click()
    page.click("#memberAddBtn")
    page.wait_for_function(f"document.querySelectorAll('.member-trigger').length === {len(members) + 1}")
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
    assert titles == ["Yapılacak", "Devam Ediyor", "Test", "Tamamlandı"]  # "Test": örnek özel sütun
    bgs = page.locator(".board-column").evaluate_all("els => els.map(e => getComputedStyle(e).backgroundColor)")
    assert len(set(bgs)) == 4  # her sütun farklı soft arka plan

    before = board(page, pid)
    card = page.locator(".board-column[data-status='Yapılacak'] .task-card").first
    task_id = int(card.get_attribute("data-id"))
    drag(page, card, page.locator(".board-column.is-default[data-status='Devam Ediyor']"))
    page.wait_for_selector(f".board-column[data-status='Devam Ediyor'] .task-card[data-id='{task_id}']")
    page.wait_for_timeout(400)
    after = board(page, pid)
    assert next(t for t in after["tasks"] if t["id"] == task_id)["status"] == "Devam Ediyor"
    assert after["stats"]["in_progress_count"] == before["stats"]["in_progress_count"] + 1
    page.reload()
    page.wait_for_selector(f".board-column[data-status='Devam Ediyor'] .task-card[data-id='{task_id}']")

    drag(page, page.locator(f".task-card[data-id='{task_id}']"), page.locator(".board-column.is-default[data-status='Tamamlandı']"))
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
    page.locator(f".member-trigger[data-id='{m['id']}']").click()  # yalnızca fotoğraf; tıklayınca ayrıntı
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
    nav = page.locator("#sidebar").inner_text()
    for label in ["Üzerimdeki Projeler", "Notlar", "Takvim", "Kişiler", "Bildirimler", "Mesajlarım"]:
        assert label in nav
    assert "Hesabım" not in nav
    order = page.locator("#primaryNav .nav-label").all_inner_texts()
    assert order == ["Üzerimdeki Projeler", "Notlar", "Takvim"]
    page.click("#collapseBtn")
    page.wait_for_timeout(400)
    assert page.locator("#sidebar").evaluate("el => el.getBoundingClientRect().width") == 72
    assert page.locator("#navPeople .nav-label").evaluate("el => getComputedStyle(el).opacity") == "0"
    page.locator("#navPeople").hover()
    page.wait_for_selector(".tooltip.is-visible >> text=Kişiler")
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
        target = pg.locator(".board-column.is-default[data-status='Devam Ediyor'] .column-head")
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


# ======================================================================
# Sürüm 4 kabul testleri
# ======================================================================
def test_sidebar_resize_and_persist(page):
    handle = page.locator("#sidebarResizer")
    box = handle.bounding_box()
    page.mouse.move(box["x"] + 4, box["y"] + 300)
    page.mouse.down()
    page.mouse.move(340, box["y"] + 300, steps=8)
    page.mouse.up()
    width = page.locator("#sidebar").evaluate("el => el.getBoundingClientRect().width")
    assert 330 <= width <= 350
    page.reload()
    page.wait_for_selector(".project-card")
    assert abs(page.locator("#sidebar").evaluate("el => el.getBoundingClientRect().width") - width) < 2
    # klavye ile de ayarlanabilir; çift tık varsayılana döndürür
    handle.dblclick()
    page.wait_for_timeout(350)
    assert page.locator("#sidebar").evaluate("el => el.getBoundingClientRect().width") == 264


def test_projects_sorted_by_completion_with_popup(page):
    cards = page.locator(".project-card")
    pcts = [int(t.strip("%")) for t in page.locator(".project-card .pc-pct").all_inner_texts()]
    assert pcts == sorted(pcts, reverse=True) and cards.count() >= 3
    cards.first.hover()
    page.wait_for_selector(".popover.project-preview.is-visible")
    text = page.locator(".popover.project-preview").inner_text()
    assert f"Tamamlanma: %{pcts[0]}" in text and "Proje Lideri" in text


def test_create_project_with_type_leader_members_then_archive(page, server):
    server["mailer"].sent.clear()
    page.click("#projectsNewBtn")
    modal = page.locator(MODAL)
    modal.locator("input[type=text]").fill("E2E Kampanya")
    choose(page, modal.locator('[data-field="project_type"] .select-trigger'), "Pazarlama")
    choose(page, modal.locator('[data-field="leader_id"] .select-trigger'), "Selin Koç")
    modal.locator('[data-field="member_ids"] .select-trigger').click()
    for name in ["Can Öztürk", "Ece Yıldız"]:
        page.locator(".multi-popup .multi-option", has_text=name).click()
    page.locator(".multi-popup .btn-primary").click()
    modal.locator("textarea").fill("Yılbaşı kampanyası")
    modal.locator(".modal-foot .btn-primary").click()
    page.wait_for_function("document.querySelector('#projectTitle')?.textContent === 'E2E Kampanya'")
    pid = int(page.evaluate("location.hash.split('/').pop()"))
    data = board(page, pid)
    assert (data["project"]["project_type"], data["project"]["leader_name"], data["project"]["description"]) == ("Pazarlama", "Selin Koç", "Yılbaşı kampanyası")
    assert {m["name"]: m["project_role"] for m in data["members"]} == {
        "Ayşe Yılmaz": "Yürütücü", "Selin Koç": "Yürütücü", "Can Öztürk": "Üye", "Ece Yıldız": "Üye"}
    assert sorted(to for to, _ in server["mailer"].sent) == ["can.ozturk@example.com", "ece.yildiz@example.com", "selin.koc@example.com"]
    assert page.locator("#projectMeta").inner_text().count("Selin Koç") == 1

    # Mor "Düzenle" butonu -> Pasif sil
    btn = page.locator("#editProjectBtn")
    assert btn.inner_text().strip() == "Düzenle"
    assert btn.evaluate("el => getComputedStyle(el).backgroundColor") == "rgb(124, 58, 237)"
    btn.click()
    page.click("#archiveProjectBtn")
    page.locator(f"{MODAL} .btn-danger").last.click()
    page.wait_for_function("location.hash === '#/projects'")
    page.wait_for_selector("#archivedProjects button")
    assert "E2E Kampanya" not in page.locator("#projectCards").inner_text()
    assert api(page, f"/api/projects/{pid}/tasks")["status"] == 404
    page.locator("#archivedProjects > button").click()
    row = page.locator(".archived-row", has_text="E2E Kampanya")
    row.locator("button").click()
    page.wait_for_selector(".project-card:has-text('E2E Kampanya')")


def test_mobile_project_member_add_remove_bugfix(page, server):
    """Ayşe, "Mobil Uygulama v2.0"da yalnızca Üye ama yönetici: kişi ekleyip çıkarabilmeli."""
    pid = open_project(page, "Mobil Uygulama v2.0")
    assert page.locator("#projectRole").inner_text() == "Üye"
    assert page.locator("#addPersonBtn").count() == 0
    server["mailer"].sent.clear()
    page.click("#toggleMemberAdd")
    page.wait_for_timeout(300)
    options = None
    page.locator("#memberSelect").click()
    options = page.locator(".select-popup:not(.closing) .select-option .select-text").all_inner_texts()
    assert options == sorted(options, key=lambda s: s.replace("Ç", "C~").replace("Ö", "O~").replace("Ş", "S~"))
    page.locator(".select-popup:not(.closing) .select-option", has_text="Can Öztürk").click()
    page.click("#memberAddBtn")
    page.wait_for_selector(".member-trigger[aria-label^='Can Öztürk']")
    assert server["mailer"].sent[-1][0] == "can.ozturk@example.com"
    assert "Mobil Uygulama v2.0" in server["mailer"].sent[-1][1]
    # üyeyi çıkar (ad -> popup -> Projeden çıkar)
    page.locator(".member-trigger[aria-label^='Can Öztürk']").click()
    page.locator('.popover [data-member-action="remove"]').click()
    page.locator(f"{MODAL} .btn-danger").click()
    page.wait_for_selector(".member-trigger[aria-label^='Can Öztürk']", state="detached")
    assert "projesinden çıkarıldınız" in server["mailer"].sent[-1][1]
    assert all(m["name"] != "Can Öztürk" for m in board(page, pid)["members"])


def test_custom_column_color_eye_and_drag(page):
    pid = open_project(page, "Müşteri Destek Portalı")
    page.click("#addColumnBtn")
    modal = page.locator(MODAL)
    modal.locator("input[type=text]").fill("İnceleme")
    modal.locator('.swatch[aria-label="Gök"]').click()
    modal.locator(".modal-foot .btn-primary").click()
    col = page.locator(".board-column", has_text="İnceleme")
    col.wait_for()
    assert col.evaluate("el => getComputedStyle(el).backgroundColor") == "rgb(224, 242, 254)"
    # sürükle-bırak ile özel sütuna
    card = page.locator(".board-column[data-status='Yapılacak'] .task-card").first
    task_id = int(card.get_attribute("data-id"))
    drag(page, card, col)
    page.wait_for_selector(f".board-column:has-text('İnceleme') .task-card[data-id='{task_id}']")
    page.wait_for_timeout(400)
    t = next(x for x in board(page, pid)["tasks"] if x["id"] == task_id)
    assert t["status"] == "Devam Ediyor"
    # göz ikonu: sütun kapanır, kartlar görünmez; yenilemede korunur
    col.locator(".column-eye").click()
    page.wait_for_selector(".board-column.is-collapsed")
    assert not page.locator(f".task-card[data-id='{task_id}']").is_visible()
    page.reload()
    page.wait_for_selector(".board-column.is-collapsed")
    page.locator(".board-column.is-collapsed .column-eye").click()
    page.wait_for_selector(f".task-card[data-id='{task_id}']")
    # varsayılan sütun yeniden adlandırma
    page.locator(".board-column.is-default[data-status='Yapılacak'] .column-menu").click()
    page.locator(".menu .menu-item", has_text="Adı ve Rengi Düzenle").click()
    page.locator(f"{MODAL} input[type=text]").fill("Bekleyen")
    page.locator(f"{MODAL} .modal-foot .btn-primary").click()
    page.wait_for_selector(".column-title >> text=Bekleyen")
    # özel sütunu sil -> görev varsayılan sütuna döner
    page.locator(".board-column:has-text('İnceleme') .column-menu").click()
    page.locator(".menu .menu-item.is-danger").click()
    page.locator(f"{MODAL} .btn-danger").click()
    page.wait_for_selector(".board-column:has-text('İnceleme')", state="detached")
    page.wait_for_selector(f".board-column.is-default[data-status='Devam Ediyor'] .task-card[data-id='{task_id}']")


def test_subtasks_in_task_modal(page):
    pid = open_project(page, "Kurumsal Web Sitesi Yenileme")
    card = page.locator(".task-card").first
    task_id = int(card.get_attribute("data-id"))
    card.click()
    page.wait_for_selector(".subtasks")
    inp = page.locator(f"#subtask-input-{task_id}")
    for title in ["Tasarım kontrolü", "Yayına al"]:
        inp.fill(title)
        inp.press("Enter")
        page.wait_for_selector(f".subtask:has-text('{title}')")
    page.locator(".subtask", has_text="Tasarım kontrolü").locator("input[type=checkbox]").check()
    page.wait_for_function("document.querySelector('.subtask-count')?.textContent.includes('1/')")
    page.keyboard.press("Escape")
    page.wait_for_timeout(600)
    t = next(x for x in board(page, pid)["tasks"] if x["id"] == task_id)
    assert t["subtask_done"] >= 1 and t["subtask_total"] >= 2
    page.locator(f".task-card[data-id='{task_id}']").hover()
    page.wait_for_selector(".popover.task-preview.is-visible")
    assert "Alt Görevler" in page.locator(".popover.task-preview").inner_text()


def test_notes_kanban_table_color_and_drag(page):
    page.click("#navNotes")
    page.wait_for_selector(".note-card")
    page.click("#newNoteBtn")
    modal = page.locator(MODAL)
    modal.locator("input[type=text]").fill("E2E notu")
    modal.locator("textarea").fill("Sürükle bırak denemesi")
    modal.locator('.swatch[aria-label="Pembe"]').click()
    modal.locator(".modal-foot .btn-primary").click()
    note = page.locator(".note-card", has_text="E2E notu")
    note.wait_for()
    assert "note-pink" in note.get_attribute("class")
    assert note.evaluate("el => el.closest('.note-column').dataset.status") == "Fikirler"
    drag(page, note, page.locator(".note-column[data-status='Tamamlananlar']"))
    page.wait_for_selector(".note-column[data-status='Tamamlananlar'] .note-card:has-text('E2E notu')")
    assert next(n for n in api(page, "/api/notes")["data"] if n["title"] == "E2E notu")["status"] == "Tamamlananlar"
    # Tablo görünümü ve renk değiştirme
    page.click("#notesTableBtn")
    row = page.locator(".notes-table tr", has_text="E2E notu")
    row.wait_for()
    row.locator("td").nth(3).locator("button").click()
    page.locator(".menu .menu-item", has_text="Yeşil").click()
    page.wait_for_selector(".notes-table tr:has-text('E2E notu') .note-green")
    page.click("#notesKanbanBtn")


def test_calendar_meeting_with_project_invite(page, server):
    server["mailer"].sent.clear()
    page.click("#navCalendar")
    page.wait_for_selector(".cal-cell")
    page.click("#newEventBtn")
    modal = page.locator(MODAL)
    modal.locator('[data-field="title"] input').fill("E2E retrospektif")
    day = (date.today() + timedelta(days=2)).isoformat()
    modal.locator("input[type=date]").fill(day)
    modal.locator('[data-field="start_at"] input').fill("13:00")
    modal.locator('[data-field="end_at"] input').fill("14:00")
    choose(page, modal.locator('[data-field="project_id"] .select-trigger'), "Müşteri Destek Portalı")
    page.wait_for_timeout(300)
    modal.locator('[data-field="attendee_ids"] .select-trigger').click()
    names = page.locator(".multi-popup .multi-option .select-text").all_inner_texts()
    assert set(names) == {"Burak Arslan", "Selin Koç", "Zeynep Kaya"}  # yalnızca proje üyeleri
    page.locator(".multi-popup .multi-option", has_text="Zeynep Kaya").click()
    page.locator(".multi-popup .btn-primary").click()
    modal.locator(".modal-foot .btn-primary").click()
    page.wait_for_selector(f".cal-cell[data-date='{day}'] .cal-chip:has-text('E2E retrospektif')")
    page.wait_for_selector(".agenda-item:has-text('E2E retrospektif')")
    assert server["mailer"].sent[-1][0] == "zeynep.kaya@example.com"
    assert "E2E retrospektif" in server["mailer"].sent[-1][1]


def test_messages_project_group_and_direct(page):
    page.click("#navMessages")
    page.wait_for_selector(".conv-item")
    page.locator(".conv-item", has_text="Kurumsal Web Sitesi").click()
    page.wait_for_selector(".msg")
    page.fill("#messageInput", "E2E grup mesajı")
    page.keyboard.press("Enter")
    page.wait_for_selector(".msg.is-mine:has-text('E2E grup mesajı')")
    # Mesaj alanı boyutlandırılabilir; "Yeni mesaj" butonu ve alt başlık yok
    assert page.locator("#newMessageBtn").count() == 0
    assert "Proje grupları ve birebir mesajlar" not in page.locator("#viewMessages").inner_text()
    assert page.locator("#messageInput").evaluate("el => getComputedStyle(el).resize") == "vertical"
    # Birebir: proje üyesinin bilgi kartındaki "Mesaj" butonu
    page.click("#navProjects")
    open_project(page, "Kurumsal Web Sitesi Yenileme")
    page.locator(".member-trigger[aria-label^='Elif Şahin']").click()
    page.locator(".popover .btn", has_text="Mesaj").click()
    page.wait_for_selector(".thread-title >> text=Elif Şahin")
    page.fill("#messageInput", "Merhaba Elif")
    page.click("#sendMessageBtn")
    page.wait_for_selector(".msg.is-mine:has-text('Merhaba Elif')")
    convs = api(page, "/api/conversations")["data"]["conversations"]
    assert any(c["kind"] == "dm" and c["partner_name"] == "Elif Şahin" and c["last_body"] == "Merhaba Elif" for c in convs)
    assert any(c["kind"] == "project" and c["last_body"] == "E2E grup mesajı" for c in convs)


def test_people_page_stats_performance_and_soft_delete(page):
    page.click("#navPeople")
    page.wait_for_selector(".person-row")
    names = [n.split("\n")[0].strip() for n in page.locator(".person-row .person-name").all_inner_texts()]
    base = [n.replace("Yönetici", "").replace("Siz", "").strip() for n in names]
    assert base.index("Can Öztürk") < base.index("Deniz Çelik") < base.index("Ece Yıldız") < base.index("Zeynep Kaya")
    assert "toplam puan" in page.locator(".person-row").first.inner_text()
    # Satırlarda işlem ikonu yok (mesaj / düzenle / sil)
    assert page.locator(".person-row button").count() == 0
    # Performans grafiği ayrı sekmede
    assert not page.locator("#perfPanel").is_visible()
    page.click("#peopleTab-performance")
    assert not page.locator("#peoplePanel").is_visible()
    page.wait_for_selector(".perf-row")
    page.locator('.seg-tab[data-metric="late_rate"]').click()
    page.locator(".perf-row").first.hover()
    page.wait_for_selector(".chart-tip:not([hidden])")
    assert "Gecikme" in page.locator(".chart-tip").inner_text()
    page.click("#perfViewToggle")
    page.wait_for_selector(".perf-table")
    page.click("#peopleTab-people")
    # Düzenle -> kişiye tıkla -> en altta Kişiyi Sil (pasif)
    page.click("#peopleEditBtn")
    page.locator(".person-row", has_text="Deniz Çelik").click()
    page.click("#deletePersonBtn")
    page.locator(f"{MODAL} .btn-danger").last.click()
    page.wait_for_selector(".person-row:has-text('Deniz Çelik')", state="detached")
    # Tümü / Aktif / Pasif filtresi
    choose(page, page.locator("#peopleStatusFilter"), "Pasif")
    page.wait_for_selector(".person-row.is-inactive:has-text('Deniz Çelik')")
    assert page.locator(".person-row:not(.is-inactive)").count() == 0
    page.locator(".person-row", has_text="Deniz Çelik").click()
    page.locator(f"{MODAL} .btn-primary").click()
    page.wait_for_selector(".person-row:has-text('Deniz Çelik')", state="detached")
    choose(page, page.locator("#peopleStatusFilter"), "Tümü")
    page.wait_for_selector(".person-row:not(.is-inactive):has-text('Deniz Çelik')")


def test_delete_account_two_step(anon_page):
    pg = anon_page
    pg.click("#tabRegister")
    pg.fill("#regName", "Silinecek Kişi")
    pg.fill("#regEmail", "silinecek@x.com")
    pg.fill("#regPassword", "Guclu1234")
    pg.fill("#regPassword2", "Guclu1234")
    pg.click("#registerSubmit")
    pg.wait_for_selector("#viewProjects:not([hidden])")
    pg.click("#userChip")
    pg.click("#accountDeleteBtn")
    pg.click("#twoStepNext")
    assert pg.locator("#twoStepConfirm").is_disabled()
    pg.fill("#deletePassword", "Guclu1234")
    pg.fill("#deleteConfirmText", "HESABIMI SİL")
    pg.click("#twoStepConfirm")
    pg.wait_for_url("**/login?deleted=1")
    pg.fill("#loginEmail", "silinecek@x.com")
    pg.fill("#loginPassword", "Guclu1234")
    pg.click("#loginSubmit")
    pg.wait_for_selector(".auth-notice-error")


# ======================================================================
# Sürüm 5 kabul testleri
# ======================================================================
def test_members_photos_only_plus_button_and_edit_on_right(page):
    pid = open_project(page, "Kurumsal Web Sitesi Yenileme")
    strip = page.locator(".members-strip")
    names = [m["name"] for m in board(page, pid)["members"]]
    text = strip.inner_text()
    assert all(n not in text for n in names)  # adlar görünmez, yalnızca fotoğraf/baş harf
    assert page.locator(".member-trigger .avatar").count() == len(names)
    assert page.locator(".section-actions #toggleMemberAdd").count() == 0  # ayrı "Kişi Ekle" butonu yok
    plus = page.locator(".members-strip #toggleMemberAdd")
    pbox, sbox = plus.bounding_box(), strip.bounding_box()
    assert pbox["x"] + pbox["width"] > sbox["x"] + sbox["width"] - 40  # üyeler alanının en sağında
    plus.click()
    page.wait_for_selector("#memberAddCollapse.is-open")
    ebox = page.locator("#editProjectBtn").bounding_box()
    assert ebox["x"] + ebox["width"] > 1440 - 60  # Düzenle en sağda


def test_effort_zero_other_tag_and_subtasks_on_create(page):
    pid = open_project(page, "Müşteri Destek Portalı")
    member = next(m for m in board(page, pid)["members"] if m["name"] != "Ayşe Yılmaz")
    page.click("#toggleTaskForm")
    page.wait_for_timeout(350)
    form = page.locator("#taskCreate")
    form.locator("input[type=text]").first.fill("E2E sıfır puanlı görev")
    form.locator('.effort-option[data-points="8"]').click()
    form.locator('.tag-option[data-tag="OTHER"]').click()
    form.locator("button[type=submit]").click()
    assert "ad yazın" in form.locator('[data-field="custom_tag"] .field-error').inner_text()
    form.locator(".custom-tag-input").fill("Hukuk")
    sub_input = form.locator(".subtask-builder .subtask-add input")
    sub_input.fill("Sözleşme taslağı")
    sub_input.press("Enter")
    row = form.locator(".subtask-builder-row").first
    choose(page, row.locator(".select-trigger").first, member["name"])
    choose(page, row.locator(".select-trigger").nth(1), "5 puan")
    sub_input.fill("Kontrol")
    sub_input.press("Enter")
    form.locator("button[type=submit]").click()
    page.wait_for_selector(".task-card:has-text('E2E sıfır puanlı görev')")
    task = next(t for t in board(page, pid)["tasks"] if t["title"] == "E2E sıfır puanlı görev")
    assert (task["tag"], task["custom_tag"], task["subtask_total"]) == ("OTHER", "Hukuk", 2)
    card = page.locator(f".task-card[data-id='{task['id']}']")
    assert "HUKUK" in card.locator(".tag").inner_text()
    subs = api(page, f"/api/tasks/{task['id']}/subtasks")["data"]
    assert (subs[0]["assigned_person_name"], subs[0]["effort_points"]) == (member["name"], 5)
    # 0 puanlı görev
    page.click("#toggleTaskForm")
    page.wait_for_timeout(350)
    form.locator("input[type=text]").first.fill("E2E puansız")
    form.locator('.effort-option[data-points="0"]').click()
    form.locator("button[type=submit]").click()
    page.wait_for_selector(".task-card:has-text('E2E puansız')")
    assert next(t for t in board(page, pid)["tasks"] if t["title"] == "E2E puansız")["effort_points"] == 0
    # Alt görev düzenleme penceresinde başka kişiye, daha düşük puanla atanır
    page.locator(f".task-card[data-id='{task['id']}']").click()
    page.wait_for_selector(".subtask")
    sub = page.locator(".subtask", has_text="Kontrol")
    choose(page, sub.locator(".select-trigger").first, member["name"])
    page.wait_for_selector(".toast-success >> text=Alt görev güncellendi")
    points = [t.strip() for t in sub.locator(".select-trigger").nth(1).click() or page.locator(".select-popup:not(.closing) .select-text").all_inner_texts()]
    assert "8 puan" not in points and "13 puan" not in points  # ana görevden (8) düşük
    page.keyboard.press("Escape")


def test_default_column_can_be_deleted(page):
    page.click("#projectsNewBtn")
    page.fill(f"{MODAL} input[type=text]", "E2E Sütunlar")
    page.locator(f"{MODAL} .modal-foot .btn-primary").click()
    page.wait_for_function("document.querySelector('#projectTitle')?.textContent === 'E2E Sütunlar'")
    pid = int(page.evaluate("location.hash.split('/').pop()"))
    page.click("#toggleTaskForm")
    page.wait_for_timeout(300)
    page.locator("#taskCreate input[type=text]").first.fill("Taşınacak görev")
    page.locator("#taskCreate button[type=submit]").click()
    page.wait_for_selector(".task-card:has-text('Taşınacak görev')")
    page.locator(".board-column[data-status='Yapılacak'] .column-menu").click()
    page.locator(".menu .menu-item", has_text="Sütunu Sil").click()
    choose(page, page.locator("#deleteColumnTarget"), "Tamamlandı")
    page.click("#confirmDeleteColumn")
    page.wait_for_selector(".board-column[data-status='Yapılacak']", state="detached")
    page.wait_for_selector(".board-column[data-status='Tamamlandı'] .task-card:has-text('Taşınacak görev')")
    data = board(page, pid)
    assert [c["name"] for c in data["columns"]] == ["Devam Ediyor", "Tamamlandı"]
    assert data["tasks"][0]["status"] == "Tamamlandı"


def test_sidebar_note_pages_and_collapse(page):
    page.click("#newNotePageBtn")
    page.wait_for_selector("#notePageTitle")
    page.fill("#notePageTitle", "Toplantı notları")
    page.keyboard.press("Enter")
    page.wait_for_selector("#notePagesNav .nav-subitem:has-text('Toplantı notları')")
    pad = page.locator("#notePagePad")
    pad.click()
    page.click("#notePagePad-bullet")
    page.keyboard.type("Bütçe")
    page.keyboard.press("Enter")
    page.keyboard.type("Takvim")
    page.wait_for_selector(".pad-status >> text=Kaydedildi")
    pid = int(page.evaluate("location.hash.split('/').pop()"))
    assert api(page, f"/api/note-pages/{pid}")["data"]["content"] == "• Bütçe\n• Takvim"
    # Notlar'ın solundaki ok alt sekmeleri gizler; Projelerim de aynı şekilde
    page.click("#navToggle-notes")
    assert page.locator("#notePagesNav").count() == 0
    page.click("#navToggle-notes")
    page.wait_for_selector("#notePagesNav")
    page.click("#navToggle-projects")
    assert not page.locator("#projectNav").is_visible()
    page.reload()
    page.wait_for_selector("#notePagesNav")
    assert not page.locator("#projectNav").is_visible()  # tercih hatırlanır
    page.click("#navToggle-projects")
    assert page.locator("#projectNav").is_visible()
    # Sidebar'ın altında boşluk var (Mesajlarım'dan sonra liste hemen bitmiyor)
    assert page.locator(".sidebar-nav").evaluate("el => parseFloat(getComputedStyle(el).paddingBottom)") >= 24
    # sayfayı sil
    page.click("#deleteNotePageBtn")
    page.locator(f"{MODAL} .btn-danger").click()
    page.wait_for_function("location.hash === '#/notes'")


def test_notes_free_text_area_above_kanban(page):
    page.click("#navNotes")
    page.wait_for_selector("#notePad")
    pad_box = page.locator("#notePad").bounding_box()
    board_box = page.locator(".notes-board").bounding_box()
    assert pad_box["y"] < board_box["y"]
    assert "Özel" in page.locator("#notesSub").inner_text()
    assert "yalnızca siz" not in page.content()
    page.locator("#notePad").click()
    page.click("#notePad-number")
    page.keyboard.type("Birinci")
    page.keyboard.press("Enter")
    page.keyboard.type("İkinci")
    page.wait_for_selector(".pad-status >> text=Kaydedildi")
    assert api(page, "/api/note-pages/default")["data"]["content"].endswith("1. Birinci\n2. İkinci")
    assert page.locator("#notePad").evaluate("el => getComputedStyle(el).resize") == "vertical"


def test_calendar_zoom_notes_and_holidays(page):
    page.click("#navCalendar")
    page.wait_for_selector(".cal-cell")
    h0 = page.locator(".cal-cell").first.bounding_box()["height"]
    page.click("#calZoomIn")
    h1 = page.locator(".cal-cell").first.bounding_box()["height"]
    assert h1 > h0
    page.click("#calZoomOut")
    page.click("#calZoomOut")
    assert page.locator(".cal-cell").first.bounding_box()["height"] < h0
    page.click("#calZoomIn")
    # Takvime not
    day = (date.today() + timedelta(days=3)).isoformat()
    page.click("#newCalendarNoteBtn")
    modal = page.locator(MODAL)
    modal.locator("input[type=text]").fill("E2E takvim notu")
    modal.locator("input[type=date]").fill(day)
    modal.locator(".modal-foot .btn-primary").click()
    page.wait_for_selector(f".cal-cell[data-date='{day}'] .kind-note:has-text('E2E takvim notu')")
    assert any(n["title"] == "E2E takvim notu" and n["note_date"] == day for n in api(page, "/api/notes")["data"])
    # Özel günler: Cumhuriyet Bayramı (29 Ekim) ikonla gösterilir
    year = date.today().year
    while page.locator(f".cal-cell[data-date='{year}-10-29']").count() == 0:
        page.click("#calPrev" if date.today().month > 10 else "#calNext")
        page.wait_for_timeout(150)
    cell = page.locator(f".cal-cell[data-date='{year}-10-29']")
    assert cell.locator(".special-national").count() == 1
    cell.click()
    assert "Cumhuriyet Bayramı" in page.locator(".cal-agenda").inner_text()


def test_theme_and_language_switch(page):
    page.click("#userChip")
    page.wait_for_selector("#pref-theme")
    page.locator('#pref-theme [data-value="dark"]').click()
    page.wait_for_function("document.documentElement.dataset.theme === 'dark'")
    bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
    assert bg != "rgb(248, 250, 252)"
    page.locator('#pref-language [data-value="en"]').click()
    page.wait_for_function("document.documentElement.lang === 'en'")
    page.wait_for_selector("#navProjects >> text=My Projects")
    assert "Change Password" in page.locator("#viewAccount").inner_text()
    me = api(page, "/api/auth/me")["data"]
    assert (me["theme"], me["language"]) == ("dark", "en")
    page.reload()
    page.wait_for_selector("#navProjects >> text=My Projects")
    # geri al (diğer testler Türkçe metinleri kullanır)
    page.click("#userChip")
    page.locator('#pref-language [data-value="tr"]').click()
    page.wait_for_selector("#navProjects >> text=Üzerimdeki Projeler")
    page.locator('#pref-theme [data-value="light"]').click()
    page.wait_for_function("document.documentElement.dataset.theme === 'light'")


def test_people_bulk_delete(page):
    page.click("#navPeople")
    page.wait_for_selector(".person-row")
    page.click("#peopleEditBtn")
    for name in ["Ece Yıldız", "Emre Aydın"]:
        page.locator(".person-row", has_text=name).locator(".person-check").check()
    assert page.locator("#bulkDeleteBtn").inner_text().strip().endswith("(2)")
    page.click("#bulkDeleteBtn")
    page.locator(f"{MODAL} .btn-danger").click()
    page.wait_for_selector(".person-row:has-text('Ece Yıldız')", state="detached")
    assert page.locator(".person-row", has_text="Emre Aydın").count() == 0
    # geri al
    for name in ["Ece Yıldız", "Emre Aydın"]:
        pid = next(p["id"] for p in api(page, "/api/people?include_inactive=1")["data"] if p["name"] == name)
        assert api(page, f"/api/people/{pid}/activate", "POST", {})["status"] == 200


def test_login_page_is_playful(anon_page):
    pg = anon_page
    assert pg.locator(".mini-board .mini-flyer").count() == 1
    anim = pg.locator(".mini-flyer").evaluate("el => getComputedStyle(el).animationName")
    assert anim == "fly"
    pg.click("#tabRegister")
    pg.fill("#regPassword", "Guclu1234!")
    assert pg.locator("#pwMeter").get_attribute("data-score") in ("3", "4")
