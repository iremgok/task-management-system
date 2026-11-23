// TaskFlow uygulama giriş noktası: oturum, yönlendirme (hash), durum yönetimi ve ekran bölümleri.
//
// Görünümler:  #/projects        Üzerimdeki Projeler (giriş sonrası ana ekran)
//              #/project/<id>    Proje Kanban panosu
//              #/notes           Notlar (Kanban + tablo)
//              #/calendar        Takvim (toplantı / etkinlik)
//              #/messages        Mesajlarım (proje grupları + birebir)
//              #/people          Kişiler + performans analizi
//              #/account         Hesabım (sidebar'daki profil fotoğrafından açılır)
import { Api } from "./api.js";
import { createBoard } from "./board.js";
import { mountCalendar } from "./calendar.js";
import { applyLanguage, applyTheme, t } from "./i18n.js";
import { COLUMN_COLORS, DELETE_CONFIRM_TEXT, LEAD, LIMITS, MEMBER, STATUSES, STATUS_META, TAGS } from "./constants.js";
import { avatar, colorFor, debounce, formatDate, formatDateTime, h, hydrateIcons, icon, initials, logoMark, sortByName, storage, todayISO, trLower } from "./dom.js";
import { createFormErrors, createTaskForm, field, openPersonModal, openProjectModal, openTaskModal, passwordInput } from "./forms.js";
import { mountMessages } from "./messages.js";
import { mountNotes } from "./notes.js";
import { mountPeople } from "./people.js";
import { attachPopover, confirmDialog, createSelect, createSwatchPicker, hidePopover, initTooltips, openMenu, openModal, runAction, togglePopover, toast } from "./ui.js";
import { validatePassword, validatePerson } from "./validation.js";

const $ = (id) => document.getElementById(id);

const state = {
  me: null,
  projects: [],
  archived: null,
  people: [],
  view: "projects",
  currentProjectId: null,
  board: null, // { project, today, columns, tasks, members, stats, workload }
  filters: { q: "", assignee: "all", tag: "all" },
  flashTaskId: null,
  unread: 0,
  notePages: [],
};

const isMobile = () => window.matchMedia("(max-width: 960px)").matches;
const isAdmin = () => state.me?.role === "admin";
const currentProject = () => state.projects.find((p) => p.id === state.currentProjectId) || null;
const canManage = () => Boolean(state.board?.project.can_manage);
const today = () => state.board?.today || todayISO();

const VIEWS = {
  projects: { id: "viewProjects", title: "Üzerimdeki Projeler" },
  board: { id: "viewBoard", title: "Proje" },
  notes: { id: "viewNotes", title: "Notlar" },
  calendar: { id: "viewCalendar", title: "Takvim" },
  messages: { id: "viewMessages", title: "Mesajlarım" },
  people: { id: "viewPeople", title: "Kişiler" },
  account: { id: "viewAccount", title: "Hesabım" },
};

// ======================================================================
// Yönlendirme
// ======================================================================
function parseRoute() {
  const hash = window.location.hash;
  const m = hash.match(/^#\/project\/(\d+)$/);
  if (m) return { view: "board", id: Number(m[1]) };
  const dm = hash.match(/^#\/messages(?:\/(\d+))?$/);
  if (dm) return { view: "messages", id: dm[1] ? Number(dm[1]) : null };
  const np = hash.match(/^#\/notes\/(\d+)$/);
  if (np) return { view: "notes", page: Number(np[1]) };
  const simple = hash.replace(/^#\//, "");
  if (["account", "notes", "calendar", "people"].includes(simple)) return { view: simple };
  return { view: "projects" };
}

function navigate(hash) {
  if (window.location.hash === hash) route();
  else window.location.hash = hash;
}

const modules = {};

async function route() {
  const r = parseRoute();
  closeDrawer();
  hidePopover();
  if (state.view === "messages" && r.view !== "messages") modules.messages?.stop();
  if (r.view === "board") {
    if (!state.projects.some((p) => p.id === r.id)) {
      toast("Proje bulunamadı veya bu projeyi görüntüleme yetkiniz yok.", "error");
      navigate("#/projects");
      return;
    }
    await openProject(r.id);
  } else {
    state.currentProjectId = null;
    state.board = null;
    showView(r.view);
    if (r.view === "account") renderAccount();
    else if (r.view === "projects") renderProjectCards();
    else if (r.view === "notes") (modules.notes ||= mountNotes($("notesRoot"), notesCtx)).load(r.page ?? null);
    else if (r.view === "calendar") (modules.calendar ||= mountCalendar($("calendarRoot"), calendarCtx)).load();
    else if (r.view === "people") (modules.people ||= mountPeople($("peopleRoot"), peopleCtx)).load();
    else if (r.view === "messages") (modules.messages ||= mountMessages($("messagesRoot"), messagesCtx)).open(r.id);
  }
  renderSidebar();
}

function showView(view) {
  state.view = view;
  for (const [key, v] of Object.entries(VIEWS)) $(v.id).hidden = key !== view;
  const title = view === "board" ? currentProject()?.name || "Proje" : t(VIEWS[view].title);
  $("mobileTitle").textContent = title;
  document.title = `${title} · TaskFlow`;
  window.scrollTo(0, 0);
}

// ======================================================================
// Veri yükleme
// ======================================================================
async function loadMe() {
  state.me = await Api.auth.me();
  renderUserChip();
}

async function loadProjects() {
  state.projects = await Api.projects.list();
  renderSidebar();
  if (state.view === "projects") renderProjectCards();
  if (state.view === "board") renderPageHead();
}

async function loadPeople() {
  state.people = await Api.people.list();
  $("peopleCount").textContent = String(state.people.length);
  renderMemberAdd();
}

async function loadBoard() {
  const id = state.currentProjectId;
  if (!id) return;
  const data = await Api.tasks.board(id);
  if (id !== state.currentProjectId) return; // bu sırada başka projeye geçildiyse
  state.board = data;
  renderProjectView();
}

async function loadNotePages() {
  try {
    state.notePages = await Api.notePages.list();
  } catch { state.notePages = []; }
  renderSidebar();
}

async function newNotePage() {
  const r = await runAction(() => Api.notePages.create({ title: "Yeni not" }), { success: "Yeni not sayfası oluşturuldu." });
  if (!r.ok) return;
  setNavOpen("notes", true);
  await loadNotePages();
  navigate(`#/notes/${r.data.id}`);
}

const navOpen = (key) => storage.get(`nav.${key}`) !== "0";
function setNavOpen(key, open) {
  storage.set(`nav.${key}`, open ? "1" : "0");
  renderSidebar();
}

async function loadUnread() {
  try {
    const data = await Api.messages.conversations();
    setUnread(data.unread_total);
  } catch { /* sessiz */ }
}

function setUnread(n) {
  state.unread = n;
  const badge = $("messagesBadge");
  badge.textContent = n > 99 ? "99+" : String(n);
  badge.hidden = !n;
}

/** Bir değişiklikten sonra ilgili verileri tazeler; hata olursa kullanıcıya bildirir. */
async function refresh({ projects = true, people = false, board = true, me = false } = {}) {
  try {
    await Promise.all([
      projects ? loadProjects() : null,
      people ? loadPeople() : null,
      board && state.currentProjectId ? loadBoard() : null,
      me ? loadMe() : null,
    ]);
  } catch (err) {
    toast(err.message, "error");
  }
}

async function openProject(id) {
  const switching = state.currentProjectId !== id;
  state.currentProjectId = id;
  storage.set("lastProjectId", id);
  showView("board");
  renderPageHead();
  if (switching) {
    state.board = null;
    state.filters.assignee = "all";
    setPanel(null);
    $("board").replaceChildren(h("div", { class: "state-block" }, h("span", { class: "spinner" }), "Yükleniyor…"));
    $("stats").replaceChildren();
    $("memberList").replaceChildren();
  }
  boardView.setLoading(true);
  try {
    await loadBoard();
  } catch (err) {
    toast(err.message, "error");
  } finally {
    boardView.setLoading(false);
  }
}

// ======================================================================
// Sidebar
// ======================================================================
function navItem({ label, iconName, iconEl, href, onClick, active, count, id, badgeId }) {
  const content = [
    iconEl || icon(iconName, 18),
    h("span", { class: "nav-label" }, label),
    count !== undefined ? h("span", { class: "nav-count" }, String(count)) : null,
    badgeId ? h("span", { class: "nav-badge", id: badgeId, hidden: true }) : null,
  ];
  const attrs = {
    class: `nav-item${active ? " is-active" : ""}`, id,
    "aria-current": active ? "page" : null,
    "data-tooltip": label, "data-tooltip-placement": "right", "data-tooltip-collapsed-only": true,
  };
  return href
    ? h("a", { ...attrs, href }, content)
    : h("button", { ...attrs, type: "button", onclick: onClick }, content);
}

function navToggle(key, label) {
  const open = navOpen(key);
  return h("button", {
    type: "button", class: `nav-chevron${open ? " is-open" : ""}`, id: `navToggle-${key}`, "aria-expanded": String(open),
    "aria-label": open ? `${label} listesini gizle` : `${label} listesini göster`,
    onclick: (e) => { e.preventDefault(); e.stopPropagation(); setNavOpen(key, !open); },
  }, icon("chevron-right", 14));
}

function renderSidebar() {
  const route = parseRoute();
  const notesOpen = navOpen("notes");
  const notesRow = h("li", { class: "nav-group" },
    h("div", { class: "nav-row" },
      navToggle("notes", "Not sayfaları"),
      navItem({ label: "Notlar", iconName: "sticky-note", href: "#/notes", active: state.view === "notes" && !route.page, id: "navNotes" }),
      h("button", { type: "button", class: "btn btn-ghost btn-xs nav-add", id: "newNotePageBtn", "aria-label": "Yeni not sayfası",
        "data-tooltip": "Yeni not sayfası", "data-tooltip-placement": "right", onclick: newNotePage }, icon("plus", 15))),
    notesOpen && state.notePages.length ? h("ul", { class: "nav-sublist", id: "notePagesNav" }, state.notePages.map((p) => h("li", {},
      h("a", { class: `nav-subitem${route.page === p.id ? " is-active" : ""}`, href: `#/notes/${p.id}`, "data-id": p.id,
        "data-tooltip": p.title, "data-tooltip-placement": "right", "data-tooltip-collapsed-only": true },
      icon("note", 15), h("span", { class: "nav-label" }, p.title))))) : null,
  );
  $("primaryNav").replaceChildren(
    h("li", {}, navItem({ label: "Üzerimdeki Projeler", iconName: "grid", href: "#/projects", active: state.view === "projects", count: state.projects.length, id: "navProjects" })),
    notesRow,
    h("li", {}, navItem({ label: "Takvim", iconName: "calendar", href: "#/calendar", active: state.view === "calendar", id: "navCalendar" })),
  );
  const projectsOpen = navOpen("projects");
  $("projectsToggleSlot").replaceChildren(navToggle("projects", "Projelerim"));
  const list = $("projectNav");
  list.hidden = !projectsOpen;
  if (!state.projects.length) {
    list.replaceChildren(h("li", { class: "nav-empty" }, "Henüz proje yok"));
  } else {
    list.replaceChildren(...state.projects.map((p) => h("li", {},
      navItem({
        label: p.name,
        iconEl: h("span", { class: "nav-icon-box", style: `--avatar:${colorFor(p.id + 3)}` }, initials(p.name).slice(0, 2)),
        href: `#/project/${p.id}`,
        active: state.view === "board" && p.id === state.currentProjectId,
        count: p.open_task_count,
      }),
    )));
  }
  $("navPeople").classList.toggle("is-active", state.view === "people");
  $("navMessages").classList.toggle("is-active", state.view === "messages");
  $("userChip").classList.toggle("is-active", state.view === "account");
}

function renderUserChip() {
  const me = state.me;
  $("userChip").replaceChildren(
    avatar(me, "sm"),
    h("span", { class: "user-meta nav-label" },
      h("span", { class: "user-name" }, me.name),
      h("span", { class: "user-role" }, me.role === "admin" ? "Yönetici" : "Kullanıcı"),
    ),
  );
  $("userChip").dataset.tooltip = `${me.name} · Hesabım`;
}

function setCollapsed(collapsed) {
  $("app").classList.toggle("sidebar-collapsed", collapsed);
  storage.set("sidebarCollapsed", collapsed ? "1" : "0");
  const btn = $("collapseBtn");
  const label = collapsed ? "Menüyü genişlet" : "Menüyü daralt";
  btn.setAttribute("aria-expanded", String(!collapsed));
  btn.setAttribute("aria-label", label);
  btn.dataset.tooltip = label;
}

// Sidebar genişliği: kenardaki tutamaç sürüklenerek (veya klavye oklarıyla) ayarlanır.
const SIDEBAR_MIN = 208;
const SIDEBAR_MAX = 420;
const SIDEBAR_DEFAULT = 264;

function setSidebarWidth(px, save = true) {
  const w = Math.round(Math.max(SIDEBAR_MIN, Math.min(SIDEBAR_MAX, px)));
  document.documentElement.style.setProperty("--sidebar-w", `${w}px`);
  $("sidebarResizer").setAttribute("aria-valuenow", String(w));
  if (save) storage.set("sidebarWidth", w);
  return w;
}

function wireSidebarResize() {
  const handle = $("sidebarResizer");
  const saved = Number(storage.get("sidebarWidth"));
  document.body.classList.add("is-resizing"); // kayıtlı genişlik açılışta animasyonsuz uygulanır
  setSidebarWidth(saved || SIDEBAR_DEFAULT, false);
  requestAnimationFrame(() => requestAnimationFrame(() => document.body.classList.remove("is-resizing")));
  handle.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    e.preventDefault();
    handle.setPointerCapture(e.pointerId);
    const left = $("sidebar").getBoundingClientRect().left;
    document.body.classList.add("is-resizing");
    const move = (ev) => {
      const x = ev.clientX - left;
      if ($("app").classList.contains("sidebar-collapsed")) {
        if (x > 140) setCollapsed(false);
        else return;
      }
      if (x < 120) { setCollapsed(true); return; }
      setSidebarWidth(x);
    };
    const up = () => {
      document.body.classList.remove("is-resizing");
      handle.removeEventListener("pointermove", move);
      handle.removeEventListener("pointerup", up);
      handle.removeEventListener("pointercancel", up);
    };
    handle.addEventListener("pointermove", move);
    handle.addEventListener("pointerup", up);
    handle.addEventListener("pointercancel", up);
  });
  handle.addEventListener("dblclick", () => { setCollapsed(false); setSidebarWidth(SIDEBAR_DEFAULT); });
  handle.addEventListener("keydown", (e) => {
    const current = Number(handle.getAttribute("aria-valuenow")) || SIDEBAR_DEFAULT;
    if (e.key === "ArrowRight") { e.preventDefault(); setCollapsed(false); setSidebarWidth(current + 16); }
    if (e.key === "ArrowLeft") { e.preventDefault(); setSidebarWidth(current - 16); }
    if (e.key === "Home") { e.preventDefault(); setSidebarWidth(SIDEBAR_DEFAULT); }
  });
}

function openDrawer() { $("app").classList.add("drawer-open"); }
function closeDrawer() { $("app").classList.remove("drawer-open"); }

// ======================================================================
// Üzerimdeki Projeler (tamamlanma yüzdesine göre sıralı)
// ======================================================================
function progressRing(pct, size = 64) {
  const r = (size - 8) / 2;
  const c = 2 * Math.PI * r;
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `0 0 ${size} ${size}`);
  svg.setAttribute("width", size);
  svg.setAttribute("height", size);
  svg.setAttribute("class", "ring");
  svg.setAttribute("aria-hidden", "true");
  svg.innerHTML = `<circle cx="${size / 2}" cy="${size / 2}" r="${r}" class="ring-track"/>`
    + `<circle cx="${size / 2}" cy="${size / 2}" r="${r}" class="ring-value" stroke-dasharray="${c}" stroke-dashoffset="${c * (1 - pct / 100)}"/>`;
  return h("span", { class: "ring-wrap", style: `width:${size}px;height:${size}px` }, svg, h("span", { class: "ring-text" }, `%${pct}`));
}

function projectPopover(p) {
  const stat = (label, value) => h("div", { class: "pop-stat" }, h("span", { class: "pop-stat-label" }, label), h("span", { class: "pop-stat-value" }, String(value)));
  return [
    h("div", { class: "pp-head" },
      progressRing(p.completion),
      h("div", { style: "min-width:0" },
        h("div", { class: "pop-name" }, p.name),
        h("div", { class: "pop-sub" }, `${p.project_type} projesi`),
        h("div", { class: "pp-pct" }, `Tamamlanma: %${p.completion}`),
      ),
    ),
    p.description ? h("p", { class: "pp-desc" }, p.description) : null,
    h("div", { class: "pp-leader" },
      h("span", { class: "muted-text" }, "Proje Lideri"),
      p.leader_id ? h("span", { class: "tp-person" }, avatar({ id: p.leader_id, name: p.leader_name, avatar_version: p.leader_avatar_version }, "xs"), p.leader_name) : h("span", { class: "muted-text" }, "Belirtilmemiş"),
    ),
    h("div", { class: "pop-grid pop-grid-3" },
      stat("Toplam görev", p.task_count),
      stat("Yapılacak", p.todo_count),
      stat("Devam eden", p.in_progress_count),
      stat("Tamamlanan", p.done_count),
      stat("Üye", p.member_count),
      stat("Açık puan", p.open_points),
    ),
  ];
}

function renderProjectCards() {
  const grid = $("projectCards");
  $("projectsSub").textContent = state.projects.length
    ? `Üyesi olduğunuz ${state.projects.length} proje, tamamlanma oranına göre sıralı`
    : "Henüz hiçbir projenin üyesi değilsiniz.";
  if (!state.projects.length) {
    grid.replaceChildren(h("div", { class: "empty-state span-all" },
      h("span", { class: "empty-icon" }, icon("folder", 24)),
      h("h2", {}, "Henüz projeniz yok"),
      h("p", {}, "Yeni bir proje oluşturun veya bir Proje Liderinden sizi projesine eklemesini isteyin."),
      h("button", { type: "button", class: "btn btn-primary", onclick: newProject }, icon("plus", 16), "Proje oluştur"),
    ));
  } else {
    grid.replaceChildren(...state.projects.map((p) => {
      const info = h("button", {
        type: "button", class: "btn btn-ghost btn-xs pc-info", "aria-label": `${p.name} proje detayı`, "data-tooltip": "Proje detayı",
        onclick: (e) => { e.preventDefault(); e.stopPropagation(); togglePopover(card, () => projectPopover(p), "project-preview"); },
      }, icon("info", 16));
      const card = h("a", { class: "project-card", href: `#/project/${p.id}`, "data-id": p.id, "aria-label": `${p.name} projesini aç, %${p.completion} tamamlandı` },
        h("div", { class: "pc-head" },
          h("span", { class: "pc-icon", style: `--avatar:${colorFor(p.id + 3)}` }, initials(p.name).slice(0, 2)),
          h("div", { class: "pc-title-wrap" },
            h("h3", { class: "pc-title" }, p.name),
            h("span", { class: "pc-sub" }, p.project_type),
          ),
          info,
        ),
        h("div", { class: "pc-progress", title: `%${p.completion} tamamlandı` },
          h("div", { class: "bar" }, h("span", { style: `width:${p.completion}%` })),
          h("span", { class: "pc-pct" }, `%${p.completion}`),
        ),
      );
      attachPopover(card, () => projectPopover(p), { click: false, focus: false, className: "project-preview", delay: 300 });
      return card;
    }));
  }
  renderArchived();
}

async function renderArchived() {
  const wrap = $("archivedProjects");
  try {
    state.archived = await Api.projects.list({ archived: true });
  } catch { state.archived = []; }
  if (!state.archived.length) { wrap.replaceChildren(); return; }
  const open = wrap.dataset.open === "1";
  const toggle = h("button", { type: "button", class: "btn btn-ghost btn-sm", "aria-expanded": String(open),
    onclick: () => { wrap.dataset.open = open ? "0" : "1"; renderArchived(); } },
  icon(open ? "chevron-down" : "chevron-right", 15), `Pasif projeler (${state.archived.length})`);
  wrap.replaceChildren(toggle, open ? h("div", { class: "archived-list" }, state.archived.map((p) => h("div", { class: "archived-row" },
    icon("archive", 16),
    h("span", { class: "archived-name" }, p.name),
    h("span", { class: "muted-text" }, p.archived_at ? `Pasife alındı: ${formatDateTime(p.archived_at)}` : ""),
    p.can_manage ? h("button", { type: "button", class: "btn btn-secondary btn-sm", onclick: async (e) => {
      const r = await runAction(() => Api.projects.restore(p.id), { button: e.currentTarget, success: `"${p.name}" yeniden aktif.` });
      if (r.ok) await refresh({ board: false });
    } }, icon("restore", 15), "Geri al") : null,
  ))) : null);
}

function newProject() {
  openProjectModal({
    people: state.people,
    me: state.me,
    onSaved: async (p) => {
      closeDrawer();
      await refresh({ board: false });
      navigate(`#/project/${p.id}`);
    },
  });
}

// ======================================================================
// Proje panosu
// ======================================================================
function renderPageHead() {
  const project = state.board?.project || currentProject();
  if (!project) return;
  const listed = currentProject() || project;
  $("projectTitle").textContent = project.name;
  $("projectMeta").replaceChildren(
    h("span", { class: "meta-type" }, icon("briefcase", 14), project.project_type),
    project.leader_id ? h("span", { class: "meta-leader" }, "Proje Lideri: ", h("strong", {}, project.leader_name)) : null,
    h("span", {}, `${listed.member_count ?? "–"} üye · ${listed.task_count ?? "–"} görev`),
  );
  $("projectDesc").textContent = project.description || "";
  $("projectDesc").hidden = !project.description;
  $("projectRole").textContent = project.is_leader ? "Proje Lideri" : project.my_role;
  $("projectRole").className = `role-pill${project.my_role === LEAD ? " is-lead" : ""}`;
  $("toggleMemberAdd").hidden = !project.can_manage;
  $("editProjectBtn").hidden = !project.can_manage;
  $("mobileTitle").textContent = project.name;
  document.title = `${project.name} · TaskFlow`;
}

function renderProjectView() {
  if (!state.board) return;
  renderPageHead();
  renderStats();
  renderMembers();
  renderMemberAdd();
  renderFilters();
  renderTasks();
  $("toggleMemberAdd").hidden = !canManage();
  const meLead = state.board.members.some((m) => m.id === state.me.id && m.project_role === LEAD);
  taskForm.setMembers(state.board.members, meLead ? state.me.id : null);
  taskForm.setToday(state.board.today);
}

// İstatistik kartları: adet + (ilgili) puan. Açık iş yükü = Yapılacak + Devam Ediyor puanları.
function renderStats() {
  const s = state.board.stats;
  const cards = [
    { label: "Toplam Açık İş", value: s.open_count, sub: `${s.open_points} puan açık iş yükü`, icon: "list-todo", tone: "primary" },
    { label: "Devam Eden İş", value: s.in_progress_count, sub: `${s.in_progress_points} puan`, icon: "clock", tone: "warning" },
    { label: "Tamamlanan İş", value: s.done_count, sub: `${s.done_points} puan`, icon: "check-circle", tone: "success" },
    { label: "Atanmamış İş", value: s.unassigned_open_count, sub: `${s.unassigned_open_points} puan açık iş yükü`, icon: "user-x", tone: "neutral" },
  ];
  $("stats").replaceChildren(...cards.map((c) => h("div", { class: `stat-card tone-${c.tone}` },
    h("span", { class: "stat-icon" }, icon(c.icon, 19)),
    h("div", { class: "stat-text" },
      h("span", { class: "stat-label" }, c.label),
      h("span", { class: "stat-value" }, String(c.value)),
      h("span", { class: "stat-sub" }, c.sub),
    ),
  )));
}

// ---------------------------------------------------------------- üyeler
function memberPopover(m) {
  const project = state.board.project;
  const isLeader = project.leader_id === m.id;
  const stat = (label, value, alert = false) => h("div", { class: `pop-stat${alert ? " is-alert" : ""}` },
    h("span", { class: "pop-stat-label" }, label),
    h("span", { class: "pop-stat-value" }, String(value)),
  );
  const actions = [];
  if (m.id !== state.me.id) {
    actions.push(h("button", { type: "button", class: "btn btn-secondary btn-sm", onclick: () => startDirectMessage(m.id) }, icon("message", 15), "Mesaj"));
  }
  if (canManage() && !isLeader) {
    const toLead = m.project_role !== LEAD;
    actions.push(h("button", { type: "button", class: "btn btn-secondary btn-sm", "data-member-action": "role", onclick: async () => {
      hidePopover();
      const role = toLead ? LEAD : MEMBER;
      const r = await runAction(() => Api.members.setRole(project.id, m.id, role), { success: `${m.name} artık ${role}.` });
      if (r.ok) await refresh();
    } }, icon("star", 15), toLead ? "Yürütücü yap" : "Üye yap"));
    actions.push(h("button", { type: "button", class: "btn btn-ghost btn-sm btn-danger-text", "data-member-action": "remove", onclick: () => { hidePopover(); removeMember(m); } },
      icon("user-x", 15), "Projeden çıkar"));
  }
  return [
    h("div", { class: "pop-head" },
      avatar(m, "lg"),
      h("div", { style: "min-width:0" },
        h("div", { class: "pop-name" }, m.name, " ",
          h("span", { class: `role-pill${m.project_role === LEAD ? " is-lead" : ""}` }, isLeader ? "Proje Lideri" : m.project_role)),
        h("div", { class: "pop-sub", title: m.email }, m.email),
        m.phone ? h("div", { class: "pop-sub" }, m.phone) : null,
      ),
    ),
    h("div", { class: "pop-grid" },
      stat("Toplam görev", m.total_tasks),
      stat("Kazanılan puan", m.earned_points),
      stat("Tamamlanan", m.done_count),
      stat("Devam eden", m.in_progress_count),
      stat("Geciken", m.overdue_count, m.overdue_count > 0),
      stat("Yapılacak", m.todo_count),
    ),
    h("div", { class: "pop-foot" },
      h("span", {}, "Açık iş yükü"),
      h("strong", {}, `${m.open_points} puan`),
    ),
    actions.length ? h("div", { class: "pop-actions" }, actions) : null,
  ];
}

function renderMembers() {
  hidePopover();
  const members = state.board.members;
  $("memberCount").textContent = String(members.length);
  const list = $("memberList");
  if (!members.length) {
    list.replaceChildren(h("p", { class: "muted-text" }, "Bu projenin henüz üyesi yok."));
    return;
  }
  // Yalnızca profil fotoğrafları; ad tooltip'te, ayrıntılar tıklayınca.
  list.replaceChildren(...members.map((m) => {
    const isLeader = state.board.project.leader_id === m.id;
    const trigger = h("button", {
      type: "button", class: `member-avatar member-trigger${m.project_role === LEAD ? " is-lead" : ""}${isLeader ? " is-leader" : ""}`, "data-id": m.id,
      "aria-label": `${m.name}${isLeader ? " (Proje Lideri)" : ""} — ayrıntılar`, "aria-haspopup": "dialog", "data-tooltip": m.name,
    },
      avatar(m, "md", { title: "" }),
      isLeader ? h("span", { class: "member-lead", "aria-hidden": "true" }, icon("star", 10)) : null,
    );
    attachPopover(trigger, () => memberPopover(m), { hover: false });
    return trigger;
  }));
}

let memberSelect;
let memberRoleSelect;
function renderMemberAdd() {
  if (!memberSelect || !state.board) return;
  const memberIds = new Set(state.board.members.map((m) => m.id));
  const candidates = sortByName(state.people.filter((p) => !memberIds.has(p.id)));
  memberSelect.setOptions(candidates.map((p) => ({ value: p.id, label: p.name, avatar: p })));
  memberSelect.setValue("");
  memberSelect.setDisabled(!candidates.length);
  $("memberAddBtn").disabled = !candidates.length;
  $("memberAddHint").textContent = candidates.length
    ? `Sistemde kayıtlı ${candidates.length} kişi eklenebilir. Eklenen kişiye e-posta ile bilgi verilir.`
    : "Sistemdeki tüm aktif kişiler bu projenin üyesi.";
}

async function addMember() {
  const personId = Number(memberSelect.value);
  if (!personId) {
    memberSelect.setInvalid(true);
    toast("Projeye eklemek için bir kişi seçin.", "error");
    return;
  }
  const r = await runAction(() => Api.members.add(state.currentProjectId, personId, memberRoleSelect.value), {
    button: $("memberAddBtn"),
    success: (p) => `${p.name} projeye eklendi.`,
  });
  if (r.ok) await refresh({ people: true });
}

async function removeMember(m) {
  const project = state.board.project;
  const { confirmed } = await confirmDialog({
    title: "Üyeyi projeden çıkar",
    message: `${m.name}, "${project.name}" projesinden çıkarılacak.`,
    details: [
      m.total_tasks ? `Bu projede atandığı ${m.total_tasks} görev atanmamış olarak kalacak.` : "Bu projede kendisine atanmış görev yok.",
      "Kişiye e-posta ile bilgi verilir. Kişi ve proje kayıtları silinmez.",
    ],
    confirmLabel: "Projeden çıkar",
    danger: true,
    onConfirm: () => Api.members.remove(project.id, m.id),
    success: `${m.name} projeden çıkarıldı.`,
  });
  if (confirmed) await refresh({ people: true });
}

// ---------------------------------------------------- üst kontrol panelleri
function setPanel(name) {
  for (const [key, btn, collapse] of [["task", "toggleTaskForm", "taskFormCollapse"], ["member", "toggleMemberAdd", "memberAddCollapse"]]) {
    const open = key === name;
    $(collapse).classList.toggle("is-open", open);
    $(collapse).setAttribute("aria-hidden", String(!open));
    $(btn).setAttribute("aria-expanded", String(open));
  }
  const taskOpen = name === "task";
  $("toggleTaskForm").dataset.tooltip = taskOpen ? "Formu kapat" : "Yeni görev ekle";
  $("toggleTaskForm").querySelector(".btn-label").textContent = taskOpen ? "Kapat" : "Yeni görev";
  if (taskOpen) setTimeout(() => taskForm.focus(), 180);
  else taskForm?.errors.clear();
  if (name === "member") setTimeout(() => memberSelect.focus(), 180);
}

// ---------------------------------------------------------- filtre / pano
let assigneeFilter;
let tagFilter;

function renderFilters() {
  const options = [
    { value: "all", label: "Tüm kişiler", icon: "users" },
    { value: "none", label: "Atanmamış", icon: "user-x" },
    ...state.board.members.map((m) => ({ value: m.id, label: m.name, avatar: m })),
  ];
  assigneeFilter.setOptions(options);
  if (!options.some((o) => String(o.value) === state.filters.assignee)) state.filters.assignee = "all";
  assigneeFilter.setValue(state.filters.assignee);
}

function isFiltered() {
  const f = state.filters;
  return Boolean(f.q) || f.assignee !== "all" || f.tag !== "all";
}

function filteredTasks() {
  const { q, assignee, tag } = state.filters;
  const needle = trLower(q.trim().replace(/^#/, ""));
  return state.board.tasks.filter((t) => {
    if (assignee === "none" && t.assigned_person_id !== null) return false;
    if (assignee !== "all" && assignee !== "none" && String(t.assigned_person_id) !== assignee) return false;
    if (tag !== "all" && t.tag !== tag) return false;
    if (needle) {
      if (/^\d+$/.test(needle)) return String(t.task_number) === needle; // "#12" veya "12" -> görev numarası
      const hay = trLower(`${t.title} ${t.description} ${t.note} ${t.assigned_person_name || ""} ${t.lead_person_name || ""}`);
      if (!hay.includes(needle)) return false;
    }
    return true;
  });
}

function renderTasks() {
  const tasks = filteredTasks();
  const total = state.board.tasks.length;
  $("taskCount").textContent = isFiltered() ? `${tasks.length}/${total}` : String(total);
  $("clearFilters").hidden = !isFiltered();
  boardView.render(state.board.columns, tasks, { today: state.board.today, filtered: isFiltered(), flashId: state.flashTaskId, canManage: canManage() });
  state.flashTaskId = null;
}

const boardView = createBoard($("board"), {
  onOpen: (task) => openTaskEditor(task),
  onMenu: (task, anchor) => openTaskMenu(task, anchor),
  onDrop: (taskId, columnId) => moveTask(taskId, columnId),
  onToggleColumn: (col) => toggleColumn(col),
  onColumnMenu: (col, anchor) => openColumnMenu(col, anchor),
  onAddColumn: () => openColumnModal(null),
});

async function moveTask(taskId, columnId) {
  const task = state.board.tasks.find((t) => t.id === taskId);
  const col = state.board.columns.find((c) => c.id === columnId);
  if (!task || !col || task.column_id === columnId) return;
  const previous = { status: task.status, column_id: task.column_id };
  Object.assign(task, { status: col.status, column_id: col.id }); // iyimser güncelleme
  state.flashTaskId = taskId;
  hidePopover();
  renderTasks();
  const r = await runAction(() => Api.tasks.moveToColumn(taskId, columnId), { success: `#${task.task_number} → ${col.name}` });
  if (!r.ok) {
    Object.assign(task, previous);
    renderTasks();
    return;
  }
  await refresh();
}

async function toggleColumn(col) {
  const collapsed = !col.collapsed;
  col.collapsed = collapsed ? 1 : 0;
  renderTasks();
  const r = await runAction(() => Api.columns.setCollapsed(col.id, collapsed));
  if (!r.ok) { col.collapsed = collapsed ? 0 : 1; renderTasks(); }
}

function openColumnMenu(col, anchor) {
  openMenu(anchor, [
    { heading: col.name },
    { label: "Adı ve Rengi Düzenle", icon: "palette", onSelect: () => openColumnModal(col) },
    state.board.columns.length > 1 ? { divider: true } : null,
    state.board.columns.length > 1 ? { label: "Sütunu Sil", icon: "trash", danger: true, onSelect: () => deleteColumn(col) } : null,
  ]);
}

function openColumnModal(col) {
  const id = "column-form";
  const name = h("input", { id: `${id}-name`, class: "input", type: "text", autocomplete: "off", value: col?.name ?? "", placeholder: "Örn. İnceleme, Test" });
  const status = col ? null : createSelect({ id: `${id}-status`, ariaLabel: "Temel durum", value: "Devam Ediyor",
    options: STATUSES.map((s) => ({ value: s, label: s, dot: `dot-status-${STATUS_META[s].key}` })) });
  const color = createSwatchPicker({ colors: COLUMN_COLORS, value: col?.color ?? "#EDE9FE", allowCustom: true, ariaLabel: "Sütun rengi" });
  const form = h("form", { id, class: "form-stack", novalidate: true },
    field({ label: "Sütun adı", control: name, name: "name", required: true, hint: `En fazla ${LIMITS.columnName} karakter` }),
    status ? field({ label: "Görev durumu", control: status.el, forId: status.trigger.id, name: "status",
      hint: "Bu sütundaki görevler istatistiklerde bu durumda sayılır." }) : null,
    field({ label: "Renk", control: color.el, name: "color" }),
  );
  const errors = createFormErrors(form);
  const submit = h("button", { type: "submit", form: id, class: "btn btn-primary" }, col ? "Kaydet" : "Sütun ekle");
  const modal = openModal({ title: col ? "Sütunu düzenle" : "Yeni sütun", size: "sm", body: form,
    footer: [h("button", { type: "button", class: "btn btn-secondary", onclick: () => modal.close() }, "Vazgeç"), submit] });
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const data = { name: name.value.trim(), color: color.value, ...(status ? { status: status.value } : {}) };
    if (!data.name) return errors.show("name", "Sütun adı boş olamaz.", true);
    if (data.name.length > LIMITS.columnName) return errors.show("name", `Sütun adı en fazla ${LIMITS.columnName} karakter olabilir.`, true);
    const r = await runAction(() => (col ? Api.columns.update(col.id, data) : Api.columns.create(state.currentProjectId, data)), {
      button: submit, errors, success: (c) => (col ? `"${c.name}" güncellendi.` : `"${c.name}" sütunu eklendi.`),
    });
    if (r.ok) { modal.close(); await refresh({ projects: false }); }
  });
}

async function deleteColumn(col) {
  const count = state.board.tasks.filter((t) => t.column_id === col.id).length;
  const others = state.board.columns.filter((c) => c.id !== col.id);
  const preferred = others.find((c) => c.status === col.status) || others[0];
  if (!count) {
    const { confirmed } = await confirmDialog({
      title: "Sütunu Sil", message: `"${col.name}" sütunu silinecek.`, details: ["Sütunda görev yok."],
      confirmLabel: "Sütunu Sil", danger: true, onConfirm: () => Api.columns.remove(col.id), success: `"${col.name}" silindi.`,
    });
    if (confirmed) await refresh({ projects: false });
    return;
  }
  const target = createSelect({ id: "deleteColumnTarget", ariaLabel: "Görevlerin taşınacağı sütun", value: preferred.id,
    options: others.map((c) => ({ value: c.id, label: `${c.name} (${c.status})`, dot: `dot-status-${STATUS_META[c.status].key}` })) });
  const ok = h("button", { type: "button", class: "btn btn-danger", id: "confirmDeleteColumn" }, "Sütunu Sil");
  const modal = openModal({
    title: "Sütunu Sil", size: "sm",
    body: h("div", { class: "form-stack" },
      h("p", { class: "confirm-text" }, `"${col.name}" sütunu silinecek. İçindeki ${count} görev seçtiğiniz sütuna taşınır ve o sütunun durumunu alır.`),
      field({ label: "Görevlerin taşınacağı sütun", control: target.el, forId: target.trigger.id, name: "target" })),
    footer: [h("button", { type: "button", class: "btn btn-secondary", onclick: () => modal.close() }, "Vazgeç"), ok],
  });
  ok.addEventListener("click", async () => {
    const r = await runAction(() => Api.columns.remove(col.id, Number(target.value)), { button: ok, success: `"${col.name}" silindi.` });
    if (r.ok) { modal.close(); await refresh({ projects: false }); }
  });
}

function openTaskMenu(task, anchor) {
  hidePopover();
  openMenu(anchor, [
    { label: "Görüntüle / düzenle", icon: "pencil", onSelect: () => openTaskEditor(task) },
    { divider: true },
    { heading: "Sütuna taşı" },
    ...state.board.columns.filter((c) => c.id !== task.column_id).map((c) => ({
      label: c.name, dot: `dot-status-${STATUS_META[c.status].key}`, onSelect: () => moveTask(task.id, c.id),
    })),
    { divider: true },
    { label: "Görevi sil", icon: "trash", danger: true, onSelect: () => deleteTask(task) },
  ]);
}

function openTaskEditor(task) {
  hidePopover();
  let subtasksChanged = false;
  openTaskModal({
    task,
    members: state.board.members,
    today: today(),
    onSaved: async (saved) => {
      state.flashTaskId = saved.id;
      await refresh();
    },
    onDelete: (t, modal) => deleteTask(t, modal),
    onSubtasksChange: debounce(() => { subtasksChanged = true; refresh({ projects: false }); }, 400),
  });
  return subtasksChanged;
}

async function deleteTask(task, parentModal) {
  const { confirmed } = await confirmDialog({
    title: "Görevi sil",
    message: `#${task.task_number} "${task.title}" görevi kalıcı olarak silinecek.`,
    details: [
      "Yalnızca bu görev ve alt görevleri silinir; proje ve kişiler etkilenmez.",
      `#${task.task_number} numarası bu projede başka bir göreve verilmeyecek.`,
      "Bu işlem geri alınamaz.",
    ],
    confirmLabel: "Görevi sil",
    danger: true,
    onConfirm: () => Api.tasks.remove(task.id),
    success: `#${task.task_number} silindi.`,
  });
  if (!confirmed) return;
  parentModal?.close();
  await refresh();
}

// ------------------------------------------------- yeni görev paneli (+)
let taskForm;

function buildTaskCreatePanel() {
  taskForm = createTaskForm({ members: [], today: todayISO() });
  const submit = h("button", { type: "submit", form: taskForm.form.id, class: "btn btn-primary" }, icon("plus", 16), "Görev oluştur");
  const cancel = h("button", { type: "button", class: "btn btn-secondary", onclick: () => { taskForm.reset(); setPanel(null); } }, "Vazgeç");
  $("taskCreate").append(
    h("div", { class: "panel-head" },
      h("div", { class: "panel-title" }, icon("plus", 17), h("h2", {}, "Yeni görev")),
      h("span", { class: "muted-text" }, "Yeni görevler Yapılacak sütununda ve sıradaki numarayla başlar."),
    ),
    h("div", { class: "panel-body" }, taskForm.form, h("div", { class: "form-actions" }, cancel, submit)),
  );
  taskForm.form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!taskForm.validate(today())) return;
    const r = await runAction(() => Api.tasks.create(state.currentProjectId, taskForm.getData()), {
      button: submit,
      errors: taskForm.errors,
      success: (t) => `#${t.task_number} "${t.title}" oluşturuldu.`,
    });
    if (!r.ok) return;
    state.flashTaskId = r.data.id;
    taskForm.reset();
    setPanel(null);
    await refresh();
  });
}

// ======================================================================
// Hesabım
// ======================================================================
function renderAccount() {
  const me = state.me;
  const root = $("accountContent");

  // --- profil fotoğrafı
  const fileInput = h("input", { type: "file", accept: "image/png,image/jpeg,image/webp,image/gif", hidden: true, id: "avatarInput" });
  const uploadBtn = h("button", { type: "button", class: "btn btn-secondary btn-sm", onclick: () => fileInput.click() }, icon("camera", 15), me.avatar_version ? "Fotoğrafı değiştir" : "Fotoğraf yükle");
  const removeBtn = me.avatar_version
    ? h("button", {
      type: "button", class: "btn btn-ghost btn-sm btn-danger-text",
      onclick: async () => {
        const r = await runAction(() => Api.me.removeAvatar(), { button: removeBtn, success: "Profil fotoğrafı kaldırıldı." });
        if (r.ok) await afterProfileChange();
      },
    }, "Kaldır")
    : null;
  fileInput.addEventListener("change", async () => {
    const file = fileInput.files[0];
    if (!file) return;
    if (file.size > 2 * 1024 * 1024) { toast("Profil fotoğrafı en fazla 2 MB olabilir.", "error"); return; }
    const r = await runAction(() => Api.me.uploadAvatar(file), { button: uploadBtn, success: "Profil fotoğrafı güncellendi." });
    if (r.ok) await afterProfileChange();
  });

  // --- Hesap Bilgisi
  const name = h("input", { id: "accName", class: "input", type: "text", autocomplete: "name", value: me.name });
  const email = h("input", { id: "accEmail", class: "input", type: "email", autocomplete: "email", value: me.email });
  const phone = h("input", { id: "accPhone", class: "input", type: "tel", autocomplete: "tel", value: me.phone ?? "", placeholder: "+90 532 123 45 67" });
  const profileForm = h("form", { class: "form-stack", novalidate: true, id: "accountInfoForm" },
    field({ label: "Ad Soyad", control: name, name: "name", required: true }),
    field({ label: "E-posta", control: email, name: "email", required: true }),
    field({ label: "Telefon numarası", control: phone, name: "phone" }),
  );
  const profileErrors = createFormErrors(profileForm);
  const profileSave = h("button", { type: "submit", class: "btn btn-primary" }, "Bilgileri kaydet");
  profileForm.append(h("div", { class: "form-actions" }, profileSave));
  profileForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const data = { name: name.value.trim(), email: email.value.trim(), phone: phone.value.trim() || null };
    if (!profileErrors.showAll(validatePerson(data))) return;
    const r = await runAction(() => Api.me.update(data), { button: profileSave, errors: profileErrors, success: "Hesap bilgileriniz güncellendi." });
    if (r.ok) await afterProfileChange();
  });

  // --- Şifre Değiştir
  const current = passwordInput({ id: "accCurrent", autocomplete: "current-password" });
  const next = passwordInput({ id: "accNew", autocomplete: "new-password", placeholder: "En az 8 karakter, harf ve rakam" });
  const confirm = passwordInput({ id: "accConfirm", autocomplete: "new-password", placeholder: "Yeni şifreyi tekrar girin" });
  const pwForm = h("form", { class: "form-stack", novalidate: true, id: "accountPasswordForm" },
    field({ label: "Mevcut şifre", control: current.el, forId: "accCurrent", name: "current_password", required: true }),
    field({ label: "Yeni şifre", control: next.el, forId: "accNew", name: "new_password", required: true, hint: "En az 8 karakter; en az bir harf ve bir rakam." }),
    field({ label: "Yeni şifre (tekrar)", control: confirm.el, forId: "accConfirm", name: "confirm_password", required: true }),
  );
  const pwErrors = createFormErrors(pwForm);
  const pwSave = h("button", { type: "submit", class: "btn btn-primary" }, icon("lock", 15), "Şifreyi değiştir");
  pwForm.append(h("div", { class: "form-actions" }, pwSave));
  pwForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const errors = {};
    if (!current.input.value) errors.current_password = "Mevcut şifrenizi girin.";
    const pwError = validatePassword(next.input.value);
    if (pwError) errors.new_password = pwError;
    else if (next.input.value !== confirm.input.value) errors.confirm_password = "Şifreler eşleşmiyor.";
    if (!pwErrors.showAll(errors)) return;
    const r = await runAction(() => Api.me.changePassword({ current_password: current.input.value, new_password: next.input.value }), {
      button: pwSave, errors: pwErrors, success: "Şifreniz değiştirildi. Diğer cihazlardaki oturumlar kapatıldı.",
    });
    if (r.ok) pwForm.reset();
  });

  // --- sekmeler
  const tabs = [
    { key: "info", label: "Hesap Bilgisi", icon: "user", panel: profileForm },
    { key: "password", label: "Şifre Değiştir", icon: "lock", panel: pwForm },
  ];
  let activeTab = storage.get("accountTab") === "password" ? "password" : "info";
  const tabButtons = tabs.map((t) => h("button", {
    type: "button", role: "tab", class: "seg-tab", id: `accTab-${t.key}`, "aria-controls": `accPanel-${t.key}`,
    onclick: () => selectTab(t.key),
  }, icon(t.icon, 15), t.label));
  const panels = tabs.map((t) => h("div", { role: "tabpanel", id: `accPanel-${t.key}`, "aria-labelledby": `accTab-${t.key}`, class: "panel-body" }, t.panel));
  function selectTab(key) {
    activeTab = key;
    storage.set("accountTab", key);
    tabs.forEach((t, i) => {
      tabButtons[i].setAttribute("aria-selected", String(t.key === key));
      tabButtons[i].tabIndex = t.key === key ? 0 : -1;
      panels[i].hidden = t.key !== key;
    });
  }
  selectTab(activeTab);

  root.replaceChildren(
    h("section", { class: "panel account-profile" },
      h("div", { class: "account-hero" },
        h("div", { class: "account-avatar" }, avatar(me, "xl")),
        h("div", { class: "account-id" },
          h("h2", {}, me.name),
          h("p", { class: "muted-text" }, me.email),
          h("div", { class: "account-badges" },
            h("span", { class: `role-pill${me.role === "admin" ? " is-lead" : ""}` }, icon(me.role === "admin" ? "shield" : "user", 12), me.role === "admin" ? "Yönetici" : "Kullanıcı"),
            h("span", { class: "role-pill" }, icon("folder", 12), `${state.projects.length} proje`),
          ),
          h("div", { class: "account-avatar-actions" }, uploadBtn, removeBtn, fileInput),
          h("p", { class: "field-hint" }, "PNG, JPEG, WEBP veya GIF · en fazla 2 MB"),
        ),
      ),
    ),
    h("section", { class: "panel account-tabs-panel" },
      h("div", { class: "seg-tabs", role: "tablist", "aria-label": "Hesap ayarları" }, tabButtons),
      panels,
    ),
    preferencesPanel(),
    h("section", { class: "panel" },
      h("div", { class: "panel-head" }, h("div", { class: "panel-title" }, icon("shield", 17), h("h2", {}, "Oturum ve hesap"))),
      h("div", { class: "panel-body account-actions" },
        h("div", { class: "account-action" },
          h("div", {}, h("strong", {}, "Hesaptan çık"), h("p", { class: "muted-text" }, "Bu cihazdaki oturumunuzu kapatır.")),
          h("button", { type: "button", class: "btn btn-secondary", id: "accountLogoutBtn", onclick: confirmLogout }, icon("logout", 15), "Hesaptan Çık"),
        ),
        h("div", { class: "account-action is-danger" },
          h("div", {}, h("strong", {}, "Hesabı sil"), h("p", { class: "muted-text" }, "Hesabınız kapatılır ve giriş yapamazsınız. Görev ve proje kayıtları korunur.")),
          h("button", { type: "button", class: "btn btn-secondary btn-danger-text", id: "accountDeleteBtn", onclick: confirmDeleteAccount }, icon("trash", 15), "Hesabı Sil"),
        ),
      ),
    ),
  );
}

/** Hesabım: Tema (Açık / Koyu) ve Dil (Türkçe / İngilizce) anahtarları; tercih hesaba kaydedilir. */
function preferencesPanel() {
  const me = state.me;
  const seg = (name, options, value, onPick) => h("div", { class: "seg-tabs", role: "radiogroup", "aria-label": name, id: `pref-${name}` },
    options.map((o) => h("button", {
      type: "button", role: "radio", class: "seg-tab", "data-value": o.value, "aria-checked": String(o.value === value),
      "aria-pressed": String(o.value === value), onclick: () => onPick(o.value),
    }, icon(o.icon, 15), o.label)));
  const save = async (data) => {
    const r = await runAction(() => Api.me.preferences(data), { success: "Tercihleriniz kaydedildi." });
    if (!r.ok) return;
    state.me = { ...state.me, ...r.data };
    applyTheme(state.me.theme);
    applyLanguage(state.me.language);
    renderAccount();
  };
  return h("section", { class: "panel" },
    h("div", { class: "panel-head" }, h("div", { class: "panel-title" }, icon("palette", 17), h("h2", {}, "Görünüm ve dil"))),
    h("div", { class: "panel-body pref-grid" },
      h("div", { class: "pref-row" }, h("strong", {}, "Tema"),
        seg("theme", [{ value: "light", label: "Açık", icon: "sun" }, { value: "dark", label: "Koyu", icon: "moon" }], me.theme || "light",
          (v) => save({ theme: v }))),
      h("div", { class: "pref-row" }, h("strong", {}, "Dil"),
        seg("language", [{ value: "tr", label: "Türkçe", icon: "globe" }, { value: "en", label: "English", icon: "globe" }], me.language || "tr",
          (v) => save({ language: v }))),
    ));
}

async function afterProfileChange() {
  await refresh({ me: true, people: true, board: false });
  if (state.view === "account") renderAccount();
}

/** İki adımlı onay penceresi: 1. adım bilgilendirme, 2. adım kesin onay. */
function twoStepDialog({ title, step1, step2, confirmLabel, danger = false, onConfirm, initialStep2Focus }) {
  const body = h("div", { class: "two-step" });
  const stepper = h("ol", { class: "stepper", "aria-label": "Onay adımları" },
    h("li", { class: "is-current", id: "stepOne" }, "1. Bilgilendirme"),
    h("li", { id: "stepTwo" }, "2. Son onay"));
  const cancel = h("button", { type: "button", class: "btn btn-secondary", onclick: () => modal.close() }, "Vazgeç");
  const next = h("button", { type: "button", class: "btn btn-primary", id: "twoStepNext", onclick: () => goStep2() }, "Devam et");
  const ok = h("button", { type: "button", class: `btn ${danger ? "btn-danger" : "btn-primary"}`, id: "twoStepConfirm", hidden: true }, confirmLabel);
  const s2 = step2();
  body.append(stepper, h("div", { class: "step-body" }, step1));
  const modal = openModal({ title, size: "sm", body, footer: [cancel, next, ok], initialFocus: next });
  function goStep2() {
    stepper.children[0].className = "is-done";
    stepper.children[1].className = "is-current";
    body.querySelector(".step-body").replaceChildren(s2.el);
    next.hidden = true;
    ok.hidden = false;
    ok.disabled = !s2.isValid();
    s2.onValidChange?.((valid) => { ok.disabled = !valid; });
    (initialStep2Focus?.(s2) || ok).focus();
  }
  ok.addEventListener("click", async () => {
    const r = await runAction(() => onConfirm(s2), { button: ok, errors: s2.errors });
    if (r.ok) modal.close();
  });
  return modal;
}

function confirmLogout() {
  twoStepDialog({
    title: "Hesaptan çık",
    step1: h("div", { class: "confirm" },
      h("div", { class: "confirm-icon is-info" }, icon("logout", 19)),
      h("div", {}, h("p", { class: "confirm-text" }, `${state.me.name}, bu cihazdaki oturumunuz kapatılacak.`),
        h("ul", { class: "confirm-details" }, h("li", {}, "Kaydedilmemiş form değişiklikleri kaybolur."), h("li", {}, "Tekrar giriş yapmak için e-posta ve şifreniz gerekir.")))),
    step2: () => {
      const check = h("input", { type: "checkbox", id: "logoutConfirmCheck" });
      let cb;
      check.addEventListener("change", () => cb?.(check.checked));
      return {
        el: h("div", { class: "form-stack" },
          h("p", { class: "confirm-text" }, "Çıkmak istediğinizi onaylayın."),
          h("label", { class: "checkbox" }, check, h("span", {}, "Evet, hesabımdan çıkmak istiyorum"))),
        isValid: () => check.checked,
        onValidChange: (fn) => { cb = fn; },
        check,
      };
    },
    initialStep2Focus: (s2) => s2.check,
    confirmLabel: "Hesaptan Çık",
    onConfirm: async () => {
      await Api.auth.logout();
      window.location.href = "/login";
    },
  });
}

function confirmDeleteAccount() {
  twoStepDialog({
    title: "Hesabı sil",
    danger: true,
    step1: h("div", { class: "confirm" },
      h("div", { class: "confirm-icon" }, icon("alert", 19)),
      h("div", {}, h("p", { class: "confirm-text" }, "Hesabınız pasife alınacak ve bir daha giriş yapamayacaksınız."),
        h("ul", { class: "confirm-details" },
          h("li", {}, "Kişi kaydınız ve geçmiş görevleriniz silinmez; listelerde gizlenir."),
          h("li", {}, "Hesabı yeniden açmak için bir yöneticiye başvurmanız gerekir."),
          h("li", {}, "Proje Lideri olduğunuz projelerin liderliği başka bir Yürütücüye geçer.")))),
    step2: () => {
      const pw = passwordInput({ id: "deletePassword", autocomplete: "current-password" });
      const text = h("input", { id: "deleteConfirmText", class: "input", type: "text", autocomplete: "off", placeholder: DELETE_CONFIRM_TEXT });
      const form = h("form", { class: "form-stack", novalidate: true, onsubmit: (e) => e.preventDefault() },
        field({ label: "Şifreniz", control: pw.el, forId: "deletePassword", name: "password", required: true }),
        field({ label: `Onay için "${DELETE_CONFIRM_TEXT}" yazın`, control: text, name: "confirm", required: true }));
      const errors = createFormErrors(form);
      let cb;
      const valid = () => Boolean(pw.input.value) && text.value.trim() === DELETE_CONFIRM_TEXT;
      form.addEventListener("input", () => cb?.(valid()));
      return { el: form, errors, isValid: valid, onValidChange: (fn) => { cb = fn; }, pw, text };
    },
    initialStep2Focus: (s2) => s2.pw.input,
    confirmLabel: "Hesabımı sil",
    onConfirm: async (s2) => {
      await Api.me.remove({ password: s2.pw.input.value, confirm: s2.text.value.trim() });
      window.location.href = "/login?deleted=1";
    },
  });
}

// ======================================================================
// Bildirimler modalı
// ======================================================================
const NOTIF_STATUS = {
  sent: { label: "Gönderildi", icon: "check-circle" },
  failed: { label: "Başarısız", icon: "alert" },
  pending: { label: "Gönderiliyor", icon: "clock" },
};
const MAIL_KIND = { member_added: "Projeye eklenme", member_removed: "Projeden çıkarılma", event_invite: "Toplantı daveti" };

function openNotificationsModal() {
  const body = h("div", {}, h("div", { class: "state-block" }, h("span", { class: "spinner" }), "Yükleniyor…"));
  const runBtn = h("button", {
    type: "button", class: "btn btn-secondary",
    onclick: async () => {
      const r = await runAction(() => Api.notifications.run(), {
        button: runBtn,
        success: (s) => (s.checked
          ? `Tarama tamamlandı: ${s.sent} gönderildi, ${s.failed} başarısız, ${s.skipped} zaten gönderilmiş.`
          : `Yarın (${formatDate(s.due_date)}) teslim edilecek, hatırlatma bekleyen görev yok.`),
      });
      if (r.ok) load();
    },
  }, icon("refresh", 16), "Şimdi kontrol et");

  openModal({
    title: "E-posta bildirimleri",
    description: "Teslim tarihine 1 gün kala hatırlatma; projeye eklenme/çıkarılma ve toplantı davetleri e-posta ile bildirilir.",
    size: "lg",
    body,
    footer: [runBtn],
  });

  async function load() {
    try {
      render(await Api.notifications.list());
    } catch (err) {
      body.replaceChildren(h("div", { class: "list-empty" }, err.message));
    }
  }

  function render(data) {
    const minutes = Math.round(data.interval_seconds / 60);
    const info = h("div", { class: "notif-info" },
      h("div", {}, icon("mail", 16), data.mailer === "smtp"
        ? "E-postalar SMTP sunucusu üzerinden gönderiliyor."
        : "Konsol modu: SMTP ayarlanmadığı için e-postalar gönderilmez, instance/taskmanager.log dosyasına yazılır."),
      h("div", {}, icon("clock", 16), data.scheduler_running
        ? `Otomatik tarama açık: her ${minutes} dakikada bir kontrol edilir.`
        : "Otomatik tarama bu süreçte çalışmıyor (python run.py ile başlatın)."),
    );
    const items = data.items.map((n) => {
      const st = NOTIF_STATUS[n.status] || NOTIF_STATUS.pending;
      return h("div", { class: "notif-row" },
        h("span", { class: `status-badge status-${n.status}` }, icon(st.icon, 13), st.label),
        h("div", { style: "min-width:0" },
          h("div", { class: "notif-title" }, `#${n.task_number} ${n.task_title}`),
          h("div", { class: "notif-meta" }, `${n.project_name} · ${n.recipient_email} · Teslim: ${formatDate(n.due_date)} · ${n.attempts} deneme`),
          n.status === "failed" && n.last_error ? h("div", { class: "notif-error" }, n.last_error) : null,
        ),
        h("span", { class: "notif-time" }, formatDateTime(n.sent_at || n.updated_at)),
      );
    });
    const mails = (data.mails || []).map((m) => {
      const st = NOTIF_STATUS[m.status] || NOTIF_STATUS.pending;
      return h("div", { class: "notif-row" },
        h("span", { class: `status-badge status-${m.status}` }, icon(st.icon, 13), st.label),
        h("div", { style: "min-width:0" },
          h("div", { class: "notif-title" }, m.subject),
          h("div", { class: "notif-meta" }, `${MAIL_KIND[m.kind] || m.kind} · ${m.recipient}`),
          m.error ? h("div", { class: "notif-error" }, m.error) : null),
        h("span", { class: "notif-time" }, formatDateTime(m.created_at)));
    });
    body.replaceChildren(info,
      h("h3", { class: "notif-section" }, "Teslim tarihi hatırlatmaları"),
      items.length ? h("div", { class: "notif-list" }, items) : h("div", { class: "list-empty" }, "Projelerinizde henüz gönderilmiş bir hatırlatma yok."),
      h("h3", { class: "notif-section" }, "Size gönderilen diğer e-postalar"),
      mails.length ? h("div", { class: "notif-list" }, mails) : h("div", { class: "list-empty" }, "Henüz e-posta yok."));
  }

  load();
}

// ======================================================================
// Modül bağlamları (Takvim, Mesajlar, Kişiler)
// ======================================================================
async function startDirectMessage(personId) {
  hidePopover();
  const r = await runAction(() => Api.messages.direct(personId));
  if (r.ok) navigate(`#/messages/${r.data.id}`);
}

const calendarCtx = {
  me: () => state.me,
  projects: () => state.projects,
  people: () => state.people,
  membersOf: async (projectId) => Api.members.list(projectId),
};
const messagesCtx = {
  me: () => state.me,
  people: () => state.people,
  setUnread,
  navigate,
};
const peopleCtx = {
  me: () => state.me,
  isAdmin,
  people: () => state.people,
  reloadPeople: () => refresh({ people: true, board: false }),
  editPerson: (p, opts) => openPersonEditor(p, opts),
  message: startDirectMessage,
};
const notesCtx = {
  pages: () => state.notePages,
  reloadPages: loadNotePages,
  navigate,
};

function openPersonEditor(person, { onDelete } = {}) {
  openPersonModal({
    person,
    currentUserId: state.me.id,
    onDelete,
    onSaved: async () => {
      await refresh({ people: true, me: person?.id === state.me.id, board: false });
      modules.people?.load();
    },
  });
}

// ======================================================================
// Başlangıç
// ======================================================================
function wire() {
  hydrateIcons();
  initTooltips();
  $("brandMark").replaceChildren(logoMark(32));

  // Sidebar
  setCollapsed(storage.get("sidebarCollapsed") === "1");
  wireSidebarResize();
  $("collapseBtn").addEventListener("click", () => setCollapsed(!$("app").classList.contains("sidebar-collapsed")));
  $("menuBtn").addEventListener("click", openDrawer);
  $("sidebarBackdrop").addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && $("app").classList.contains("drawer-open")) closeDrawer(); });
  window.addEventListener("resize", debounce(() => { if (!isMobile()) closeDrawer(); }, 150));
  $("newProjectBtn").addEventListener("click", newProject);
  $("projectsNewBtn").addEventListener("click", newProject);
  $("navNotifications").addEventListener("click", () => { closeDrawer(); openNotificationsModal(); });
  $("userChip").addEventListener("click", () => navigate("#/account"));
  $("logoutBtn").addEventListener("click", confirmLogout);

  // Proje düzenleme (Proje Lideri / Yürütücü / yönetici)
  $("editProjectBtn").addEventListener("click", () => openProjectModal({
    project: state.board?.project || currentProject(),
    people: state.people,
    me: state.me,
    onSaved: () => refresh(),
    onArchive: archiveProject,
  }));

  // Kişi ekleme (üst kontrol alanında)
  memberSelect = createSelect({ placeholder: "Sistemde kayıtlı bir kişi seçin", ariaLabel: "Projeye eklenecek kişi", id: "memberSelect" });
  memberRoleSelect = createSelect({ ariaLabel: "Proje rolü", id: "memberRole", value: MEMBER,
    options: [{ value: MEMBER, label: "Üye", icon: "user" }, { value: LEAD, label: "Yürütücü", icon: "star" }] });
  $("memberAddFields").prepend(memberSelect.el, memberRoleSelect.el);
  $("memberAddBtn").addEventListener("click", addMember);
  $("memberAddCancel").addEventListener("click", () => setPanel(null));
  $("toggleMemberAdd").addEventListener("click", () => setPanel($("memberAddCollapse").classList.contains("is-open") ? null : "member"));

  // Görevler
  buildTaskCreatePanel();
  $("toggleTaskForm").addEventListener("click", () => setPanel($("taskFormCollapse").classList.contains("is-open") ? null : "task"));

  // Filtreler
  assigneeFilter = createSelect({ size: "sm", ariaLabel: "Kişiye göre filtrele", value: "all", onChange: (v) => { state.filters.assignee = v; renderTasks(); } });
  tagFilter = createSelect({
    size: "sm", ariaLabel: "Etikete göre filtrele", value: "all",
    options: [{ value: "all", label: "Tüm etiketler", icon: "tag" }, ...TAGS.map((t) => ({ value: t, label: t, dot: `tag-${t.toLowerCase()}` }))],
    onChange: (v) => { state.filters.tag = v; renderTasks(); },
  });
  $("filterSlots").append(assigneeFilter.el, tagFilter.el);
  $("taskSearch").addEventListener("input", debounce((e) => { state.filters.q = e.target.value; renderTasks(); }, 150));
  $("clearFilters").addEventListener("click", () => {
    state.filters = { q: "", assignee: "all", tag: "all" };
    $("taskSearch").value = "";
    assigneeFilter.setValue("all");
    tagFilter.setValue("all");
    renderTasks();
  });

  window.addEventListener("hashchange", route);
}

async function archiveProject(project, modal) {
  const { confirmed } = await confirmDialog({
    title: "Projeyi pasife al",
    message: `"${project.name}" projesi pasife alınacak.`,
    details: [
      "Proje tüm üyeler için listelerden kaldırılır.",
      "Görevler, üyeler, sütunlar ve mesajlar veritabanında korunur; kalıcı silme yapılmaz.",
      "Üzerimdeki Projeler > Pasif projeler bölümünden geri alınabilir.",
    ],
    confirmLabel: "Pasife al",
    danger: true,
    onConfirm: () => Api.projects.archive(project.id),
    success: `"${project.name}" pasife alındı.`,
  });
  if (!confirmed) return;
  modal?.close();
  await refresh({ board: false });
  navigate("#/projects");
}

async function init() {
  wire();
  try {
    await Promise.all([loadMe(), loadProjects(), loadPeople(), loadNotePages()]);
    applyTheme(state.me.theme);
    applyLanguage(state.me.language);
    $("loadingState").hidden = true;
    if (!window.location.hash) window.history.replaceState(null, "", "#/projects");
    await route();
    loadUnread();
    setInterval(() => { if (!document.hidden && state.view !== "messages") loadUnread(); }, 20000);
  } catch (err) {
    $("loadingState").replaceChildren(icon("alert", 18), `Veriler yüklenemedi: ${err.message}`);
    toast(err.message, "error");
  }
}

init();
