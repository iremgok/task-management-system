"""Uçtan uca arayüz testleri (gerçek tarayıcı ile).

Varsayılan `pytest` çalıştırmasında atlanır. Çalıştırmak için:
    pip install -r requirements-dev.txt
    $env:RUN_E2E = "1"; pytest tests/e2e -v          (PowerShell)
    RUN_E2E=1 pytest tests/e2e -v                    (bash)

Tarayıcı olarak sistemde kurulu Microsoft Edge kullanılır (E2E_BROWSER_CHANNEL ile değiştirilebilir,
ör. "chrome"). Ekran görüntüleri tests/e2e/screenshots/ klasörüne kaydedilir.
"""

import os
import threading
from datetime import date, timedelta
from pathlib import Path

import pytest

if os.environ.get("RUN_E2E") != "1":
    pytest.skip("E2E testleri için RUN_E2E=1 ayarlayın.", allow_module_level=True)

sync_api = pytest.importorskip("playwright.sync_api")
from werkzeug.serving import make_server  # noqa: E402

from taskmanager import create_app  # noqa: E402

SHOTS = Path(__file__).with_name("screenshots")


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
    app = create_app({"TESTING": True, "DATABASE": str(db), "SEED_DEMO_DATA": True, "MAILER": mailer})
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


@pytest.fixture
def page(browser, server, request):
    ctx = browser.new_context(viewport={"width": 1440, "height": 960}, locale="tr-TR")
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    # Doğrulama testlerindeki bilinçli 4xx yanıtlarını tarayıcı "Failed to load resource" olarak loglar.
    pg.on("console", lambda m: errors.append(m.text)
          if m.type == "error" and not m.text.startswith("Failed to load resource") else None)
    pg.goto(server["url"])
    pg.wait_for_selector(".task-card")
    yield pg
    if getattr(request.node, "rep_call", None) and request.node.rep_call.failed:
        SHOTS.mkdir(exist_ok=True)
        pg.screenshot(path=SHOTS / f"FAILED-{request.node.name}.png")
    ctx.close()
    assert errors == [], f"Tarayıcı hataları: {errors}"


def api(page, path, method="GET", body=None):
    return page.evaluate(
        """async ([path, method, body]) => {
            const r = await fetch(path, {method, headers: {'Content-Type': 'application/json'},
                                         body: body ? JSON.stringify(body) : undefined});
            return r.json();
        }""",
        [path, method, body],
    )


def current_board(page):
    pid = page.evaluate("Number(localStorage.getItem('taskmanager.currentProjectId'))")
    return api(page, f"/api/projects/{pid}/tasks")


def choose(page, trigger, label):
    """Özel dropdown'dan seçim yapar."""
    trigger.click()
    page.locator(".select-popup:not(.closing) .select-option", has_text=label).first.click()


def drag(page, source, target):
    box = source.bounding_box()
    tbox = target.bounding_box()
    page.mouse.move(box["x"] + 30, box["y"] + 20)
    page.mouse.down()
    page.mouse.move(box["x"] + 40, box["y"] + 30, steps=3)
    page.mouse.move(tbox["x"] + tbox["width"] / 2, tbox["y"] + 60, steps=12)
    assert target.evaluate("el => el.classList.contains('is-drop-target')")
    page.mouse.up()


# ------------------------------------------------------------------ testler
def test_dashboard_and_screenshot(page):
    SHOTS.mkdir(exist_ok=True)
    board = current_board(page)
    labels = page.locator(".stat-label").all_inner_texts()
    values = [int(v) for v in page.locator(".stat-value").all_inner_texts()]
    assert labels == ["Toplam Açık İş", "Devam Eden İş", "Tamamlanan İş", "Atanmamış İş"]
    s = board["stats"]
    assert values == [s["open_count"], s["in_progress_count"], s["done_count"], s["unassigned_open_count"]]
    assert "Yapılacak + Devam Ediyor" not in page.content()
    # görev ekleme formu başlangıçta kapalı
    assert not page.locator("#taskFormCollapse").evaluate("el => el.classList.contains('is-open')")
    # görev numaraları #id biçiminde
    first_id = page.locator(".card-id").first.inner_text()
    assert first_id.startswith("#")
    page.screenshot(path=SHOTS / "desktop.png", full_page=True)


def test_sidebar_collapse_and_tooltip(page):
    page.click("#collapseBtn")
    page.wait_for_timeout(350)
    assert page.locator("#app").evaluate("el => el.classList.contains('sidebar-collapsed')")
    assert page.locator("#sidebar").evaluate("el => el.getBoundingClientRect().width") == 68
    item = page.locator("#projectNav .nav-item").first
    item.hover()
    page.wait_for_selector(".tooltip.is-visible")
    assert page.locator(".tooltip").inner_text() == item.get_attribute("data-tooltip")
    page.screenshot(path=SHOTS / "sidebar-collapsed.png")
    page.reload()
    page.wait_for_selector(".task-card")
    assert page.locator("#app").evaluate("el => el.classList.contains('sidebar-collapsed')"), "durum korunmalı"
    page.click("#collapseBtn")
    page.wait_for_timeout(350)
    assert page.locator("#sidebar").evaluate("el => el.getBoundingClientRect().width") == 252


def test_project_create_edit_delete(page):
    page.click("#newProjectBtn")
    page.click(".modal-overlay:not(.is-closing) .modal .btn-primary")
    assert page.locator(".modal-overlay:not(.is-closing) .modal .field.has-error").count() == 1  # boş ad
    page.fill(".modal-overlay:not(.is-closing) .modal input", "  E2E Projesi  ")
    page.click(".modal-overlay:not(.is-closing) .modal .btn-primary")
    page.wait_for_function("document.querySelector('#projectTitle').textContent === 'E2E Projesi'")
    page.wait_for_selector(".board-column .column-empty")
    assert page.locator(".board-column").count() == 3
    assert page.locator(".board-column .task-card").count() == 0
    assert page.locator(".stat-value").all_inner_texts() == ["0", "0", "0", "0"]

    page.click("#editProjectBtn")
    page.fill(".modal-overlay:not(.is-closing) .modal input", "E2E Projesi (yeni ad)")
    page.click(".modal-overlay:not(.is-closing) .modal .btn-primary")
    page.wait_for_function("document.querySelector('#projectTitle').textContent === 'E2E Projesi (yeni ad)'")
    assert page.locator("#projectNav .nav-item.is-active .nav-label").inner_text() == "E2E Projesi (yeni ad)"

    page.click("#deleteProjectBtn")
    page.wait_for_selector(".modal-overlay:not(.is-closing) .modal .confirm-details")
    page.click(".modal-overlay:not(.is-closing) .modal .btn-danger")
    page.wait_for_function("!document.querySelector('#projectTitle').textContent.includes('E2E')")
    assert "E2E Projesi" not in page.locator("#projectNav").inner_text()


def test_people_crud_and_case_sensitive_email(page):
    page.click("#showPeopleBtn")
    page.wait_for_selector(".people-list .person-row")
    count = page.locator(".person-row").count()
    assert count == len(api(page, "/api/people"))
    page.screenshot(path=SHOTS / "people-modal.png")

    page.click(".people-toolbar .btn-primary")  # Yeni kişi (üst üste modal)
    modal = page.locator(".modal-overlay:not(.is-closing) .modal").last
    modal.locator("input[type=text]").fill("Ali Veli")
    modal.locator("input[type=email]").fill("Ali@x.com")
    modal.locator("input[type=tel]").fill("123")
    modal.locator(".btn-primary").click()
    assert modal.locator('[data-field="phone"].has-error').count() == 1
    modal.locator("input[type=tel]").fill("+90 532 111 22 33")
    modal.locator(".btn-primary").click()
    page.wait_for_function(f"document.querySelectorAll('.person-row').length === {count + 1}")

    # aynı e-posta farklı harf büyüklüğüyle -> ayrı kayıt
    page.click(".people-toolbar .btn-primary")
    modal = page.locator(".modal-overlay:not(.is-closing) .modal").last
    modal.locator("input[type=text]").fill("Ali Küçük")
    modal.locator("input[type=email]").fill("ali@x.com")
    modal.locator(".btn-primary").click()
    page.wait_for_function(f"document.querySelectorAll('.person-row').length === {count + 2}")

    # birebir aynı e-posta -> alan hatası
    page.click(".people-toolbar .btn-primary")
    modal = page.locator(".modal-overlay:not(.is-closing) .modal").last
    modal.locator("input[type=text]").fill("Kopya")
    modal.locator("input[type=email]").fill("ali@x.com")
    modal.locator(".btn-primary").click()
    modal.locator('[data-field="email"].has-error').wait_for()
    assert "zaten kayıtlı" in modal.locator('[data-field="email"] .field-error').inner_text()
    page.keyboard.press("Escape")

    # düzenle
    page.fill(".people-toolbar input", "Ali Veli")
    page.locator(".person-row", has_text="Ali Veli").locator('[aria-label="Ali Veli düzenle"]').click()
    modal = page.locator(".modal-overlay:not(.is-closing) .modal").last
    modal.locator("input[type=text]").fill("Ali Veli Yılmaz")
    modal.locator(".btn-primary").click()
    page.fill(".people-toolbar input", "Yılmaz")
    page.locator(".person-row", has_text="Ali Veli Yılmaz").wait_for()

    # sil
    page.locator('[aria-label="Ali Veli Yılmaz sil"]').click()
    page.locator(".modal-overlay:not(.is-closing) .modal .btn-danger").click()
    page.wait_for_function("!document.querySelector('.people-list').textContent.includes('Ali Veli Yılmaz')")
    emails = [p["email"] for p in api(page, "/api/people")]
    assert "Ali@x.com" not in emails and "ali@x.com" in emails


def test_create_task_with_all_fields(page):
    members = current_board(page)["members"]
    member = members[0]["name"]
    due = (date.today() + timedelta(days=1)).isoformat()

    page.click("#toggleTaskForm")
    page.wait_for_timeout(350)
    assert page.locator("#taskFormCollapse").evaluate("el => el.classList.contains('is-open')")
    page.screenshot(path=SHOTS / "task-form.png")
    form = page.locator("#taskCreate")
    form.locator("button[type=submit]").click()
    assert form.locator('[data-field="title"].has-error').count() == 1

    form.locator("input[type=text]").fill("E2E görevi: rapor hazırla")
    form.locator("textarea").nth(0).fill("Aylık rapor taslağı")
    form.locator("textarea").nth(1).fill("Finans ekibinden veri bekleniyor")
    choose(page, form.locator('[data-field="assigned_person_id"] .select-trigger'), member)
    form.locator("input[type=date]").fill(due)
    choose(page, form.locator('[data-field="effort_points"] .select-trigger'), "8 puan")
    form.locator('.tag-option[data-tag="RESEARCH"]').click()
    form.locator("button[type=submit]").click()

    page.wait_for_selector(".task-card:has-text('E2E görevi: rapor hazırla')")
    page.wait_for_timeout(350)
    assert not page.locator("#taskFormCollapse").evaluate("el => el.classList.contains('is-open')")
    task = next(t for t in current_board(page)["tasks"] if t["title"] == "E2E görevi: rapor hazırla")
    assert (task["status"], task["tag"], task["effort_points"], task["due_date"]) == ("Yapılacak", "RESEARCH", 8, due)
    assert task["note"] == "Finans ekibinden veri bekleniyor" and task["assigned_person_name"] == member
    card = page.locator(f".task-card[data-id='{task['id']}']")
    assert card.locator(".card-id").inner_text() == f"#{task['id']}"
    assert "Yarın" in card.inner_text()


def test_assign_and_unassign_via_editor(page):
    task = next(t for t in current_board(page)["tasks"] if t["assigned_person_id"] and t["status"] != "Tamamlandı")
    page.locator(f".task-card[data-id='{task['id']}'] .card-title").click()
    modal = page.locator(".modal-overlay:not(.is-closing) .modal")
    choose(page, modal.locator('[data-field="assigned_person_id"] .select-trigger'), "Atanmamış")
    modal.locator("button[type=submit]").click()
    page.wait_for_selector(".modal-overlay:not(.is-closing) .modal", state="detached")
    assert next(t for t in current_board(page)["tasks"] if t["id"] == task["id"])["assigned_person_id"] is None

    page.locator(f".task-card[data-id='{task['id']}'] .card-title").click()
    modal = page.locator(".modal-overlay:not(.is-closing) .modal")
    choose(page, modal.locator('[data-field="assigned_person_id"] .select-trigger'), task["assigned_person_name"])
    modal.locator("button[type=submit]").click()
    page.wait_for_selector(".modal-overlay:not(.is-closing) .modal", state="detached")
    assert next(t for t in current_board(page)["tasks"] if t["id"] == task["id"])["assigned_person_id"] == task["assigned_person_id"]


def test_drag_and_drop_updates_db_and_stats(page):
    before = current_board(page)
    card = page.locator(".board-column[data-status='Yapılacak'] .task-card").first
    task_id = int(card.get_attribute("data-id"))
    target = page.locator(".board-column[data-status='Devam Ediyor']")
    drag(page, card, target)
    page.wait_for_function(
        f"document.querySelector(\".board-column[data-status='Devam Ediyor'] .task-card[data-id='{task_id}']\") !== null")
    page.wait_for_timeout(400)
    after = current_board(page)
    assert next(t for t in after["tasks"] if t["id"] == task_id)["status"] == "Devam Ediyor"
    assert after["stats"]["in_progress_count"] == before["stats"]["in_progress_count"] + 1
    assert page.locator(".stat-value").nth(1).inner_text() == str(after["stats"]["in_progress_count"])

    # sayfa yenilendiğinde son durum korunur
    page.reload()
    page.wait_for_selector(f".board-column[data-status='Devam Ediyor'] .task-card[data-id='{task_id}']")

    # Tamamlandı'ya taşı -> tamamlanan sayısı artar
    card = page.locator(f".task-card[data-id='{task_id}']")
    drag(page, card, page.locator(".board-column[data-status='Tamamlandı']"))
    page.wait_for_selector(f".board-column[data-status='Tamamlandı'] .task-card[data-id='{task_id}']")
    page.wait_for_timeout(400)
    assert page.locator(".stat-value").nth(2).inner_text() == str(current_board(page)["stats"]["done_count"])


def test_card_menu_move_and_delete(page):
    card = page.locator(".board-column[data-status='Yapılacak'] .task-card").first
    task_id = int(card.get_attribute("data-id"))
    card.hover()
    card.locator(".card-menu").click()
    page.locator(".menu:not(.closing) .menu-item", has_text="Tamamlandı").click()
    page.wait_for_selector(f".board-column[data-status='Tamamlandı'] .task-card[data-id='{task_id}']")

    card = page.locator(f".task-card[data-id='{task_id}']")
    card.hover()
    card.locator(".card-menu").click()
    page.locator(".menu:not(.closing) .menu-item.is-danger").click()
    page.locator(".modal-overlay:not(.is-closing) .modal .btn-danger").click()
    page.wait_for_selector(f".task-card[data-id='{task_id}']", state="detached")


def test_member_popover_matches_data(page):
    members = current_board(page)["members"]
    m = max(members, key=lambda x: x["total_tasks"])
    chip = page.locator(".member-trigger", has_text=m["name"])
    chip.hover()
    page.wait_for_selector(".popover.is-visible")
    values = page.locator(".popover .pop-stat-value").all_inner_texts()
    assert values[:5] == [str(m["total_tasks"]), str(m["earned_points"]), str(m["done_count"]),
                          str(m["in_progress_count"]), str(m["overdue_count"])]
    page.screenshot(path=SHOTS / "member-popover.png")


def test_add_and_remove_member(page):
    board = current_board(page)
    before = len(board["members"])
    page.locator("#memberSelect").click()
    page.locator(".select-popup:not(.closing) .select-option").first.click()
    page.click("#memberAddBtn")
    page.wait_for_function(f"document.querySelectorAll('.member-chip').length === {before + 1}")
    page.locator(".member-remove").last.click()
    page.locator(".modal-overlay:not(.is-closing) .modal .btn-danger").click()
    page.wait_for_function(f"document.querySelectorAll('.member-chip').length === {before}")


def test_filters(page):
    total = len(current_board(page)["tasks"])
    choose(page, page.locator("#filterSlots .select-trigger").nth(1), "BUG")
    bug_count = sum(1 for t in current_board(page)["tasks"] if t["tag"] == "BUG")
    assert page.locator(".task-card").count() == bug_count
    page.click("#clearFilters")
    assert page.locator(".task-card").count() == total
    page.fill("#taskSearch", "#1")
    page.wait_for_timeout(300)
    assert page.locator(".task-card").count() >= 1


def test_notifications_run(page, server):
    server["mailer"].sent.clear()
    page.click("#navNotifications")
    page.wait_for_selector(".notif-info")
    page.locator(".modal-overlay:not(.is-closing) .modal-foot .btn").click()
    page.wait_for_selector(".toast-success")
    page.wait_for_selector(".notif-row")
    page.screenshot(path=SHOTS / "notifications.png")
    assert len(server["mailer"].sent) >= 1
    # ikinci tarama aynı hatırlatmaları tekrar göndermez
    sent = len(server["mailer"].sent)
    page.locator(".modal-overlay:not(.is-closing) .modal-foot .btn").click()
    page.wait_for_timeout(500)
    assert len(server["mailer"].sent) == sent


def test_mobile_layout_and_touch_drag(browser, server):
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, locale="tr-TR")
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(server["url"])
    page.wait_for_selector(".task-card")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "yatay taşma olmamalı"
    page.screenshot(path=SHOTS / "mobile.png", full_page=True)

    page.tap("#menuBtn")
    page.wait_for_timeout(300)
    assert page.locator("#app").evaluate("el => el.classList.contains('drawer-open')")
    page.screenshot(path=SHOTS / "mobile-drawer.png")
    page.tap("#sidebarBackdrop", position={"x": 370, "y": 400})
    page.wait_for_timeout(300)
    assert not page.locator("#app").evaluate("el => el.classList.contains('drawer-open')")

    # Dokunmatik: basılı tut + sürükle (CDP ile gerçek dokunma olayları)
    card = page.locator(".board-column[data-status='Yapılacak'] .task-card").first
    card.scroll_into_view_if_needed()
    task_id = int(card.get_attribute("data-id"))
    target = page.locator(".board-column[data-status='Devam Ediyor'] .column-head")
    cdp = ctx.new_cdp_session(page)
    box = card.bounding_box()
    x, y = box["x"] + 40, box["y"] + 20

    def touch(kind, px, py):
        points = [] if kind == "touchEnd" else [{"x": px, "y": py}]
        cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})

    touch("touchStart", x, y)
    page.wait_for_timeout(450)  # uzun basma -> kart "kalkar"
    # Parmağı ekranın alt kenarına götür; sayfa hedef sütun görünene kadar otomatik kayar.
    edge_y = 844 - 20
    for i in range(1, 11):
        touch("touchMove", x, y + (edge_y - y) * i / 10)
        page.wait_for_timeout(16)
    for _ in range(200):
        if target.bounding_box()["y"] < 600:
            break
        page.wait_for_timeout(20)
    assert target.bounding_box()["y"] < 600, "otomatik kaydırma çalışmalı"
    tbox = target.bounding_box()
    for i in range(1, 6):
        touch("touchMove", x, edge_y + (tbox["y"] + 18 - edge_y) * i / 5)
        page.wait_for_timeout(16)
    touch("touchEnd", 0, 0)
    page.wait_for_selector(f".board-column[data-status='Devam Ediyor'] .task-card[data-id='{task_id}']", timeout=5000)
    assert errors == []
    ctx.close()
