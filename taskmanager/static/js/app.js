// TaskFlow uygulama giriş noktası: oturum, yönlendirme (hash), durum yönetimi ve ekran bölümleri.
//
// Görünümler:  #/projects        Üzerimdeki Projeler (giriş sonrası ana ekran)
//              #/project/<id>    Proje Kanban panosu
//              #/account         Hesabım
// Kişiler ve Bildirimler sidebar'dan modal olarak açılır.
import { Api } from "./api.js";
import { createBoard } from "./board.js";
import { LEAD, MEMBER, STATUSES, STATUS_META, TAGS } from "./constants.js";
import { avatar, colorFor, debounce, formatDate, formatDateTime, h, hydrateIcons, icon, initials, logoMark, storage, todayISO, trLower } from "./dom.js";
import { createFormErrors, createTaskForm, field, openPersonModal, openProjectModal, openTaskModal, passwordInput } from "./forms.js";
import { attachPopover, confirmDialog, createSelect, hidePopover, initTooltips, openMenu, openModal, runAction, toast } from "./ui.js";
import { validatePassword, validatePerson } from "./validation.js";

const $ = (id) => document.getElementById(id);

const state = {
  me: null,
  projects: [],
  people: [],
  view: "projects",
  currentProjectId: null,
  board: null, // { project, today, tasks, members, stats, workload }
  filters: { q: "", assignee: "all", tag: "all" },
  flashTaskId: null,
};

const isMobile = () => window.matchMedia("(max-width: 960px)").matches;
const isAdmin = () => state.me?.role === "admin";
const currentProject = () => state.projects.find((p) => p.id === state.currentProjectId) || null;
const isLead = () => state.board?.project.my_role === LEAD;
const today = () => state.board?.today || todayISO();

// ======================================================================
// Yönlendirme
// ======================================================================
function parseRoute() {
  const hash = window.location.hash;
  const m = hash.match(/^#\/project\/(\d+)$/);
  if (m) return { view: "board", id: Number(m[1]) };
  if (hash === "#/account") return { view: "account" };
  return { view: "projects" };
}

function navigate(hash) {
  if (window.location.hash === hash) route();
  else window.location.hash = hash;
}

async function route() {
  const r = parseRoute();
  closeDrawer();
  hidePopover();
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
    else renderProjectCards();
  }
  renderSidebar();
}

function showView(view) {
  state.view = view;
  $("viewProjects").hidden = view !== "projects";
  $("viewBoard").hidden = view !== "board";
  $("viewAccount").hidden = view !== "account";
  const titles = { projects: "Üzerimdeki Projeler", account: "Hesabım", board: currentProject()?.name || "Proje" };
  $("mobileTitle").textContent = titles[view];
  document.title = `${titles[view]} · TaskFlow`;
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
  peopleModal?.render();
}

async function loadBoard() {
  const id = state.currentProjectId;
  if (!id) return;
  const data = await Api.tasks.board(id);
  if (id !== state.currentProjectId) return; // bu sırada başka projeye geçildiyse
  state.board = data;
  renderProjectView();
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
    // Önceki projenin verisi yeni proje yüklenirken görünmesin.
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
function navItem({ label, iconName, iconEl, href, onClick, active, count, id }) {
  const content = [
    iconEl || icon(iconName, 18),
    h("span", { class: "nav-label" }, label),
    count !== undefined ? h("span", { class: "nav-count" }, String(count)) : null,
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

function renderSidebar() {
  const nav = $("primaryNav");
  nav.replaceChildren(
    h("li", {}, navItem({ label: "Üzerimdeki Projeler", iconName: "grid", href: "#/projects", active: state.view === "projects", count: state.projects.length, id: "navProjects" })),
  );
  const list = $("projectNav");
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
  $("navAccount").classList.toggle("is-active", state.view === "account");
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

function openDrawer() { $("app").classList.add("drawer-open"); }
function closeDrawer() { $("app").classList.remove("drawer-open"); }

// ======================================================================
// Üzerimdeki Projeler
// ======================================================================
function renderProjectCards() {
  const grid = $("projectCards");
  $("projectsSub").textContent = state.projects.length
    ? `Üyesi olduğunuz ${state.projects.length} proje`
    : "Henüz hiçbir projenin üyesi değilsiniz.";
  if (!state.projects.length) {
    grid.replaceChildren(h("div", { class: "empty-state span-all" },
      h("span", { class: "empty-icon" }, icon("folder", 24)),
      h("h2", {}, "Henüz projeniz yok"),
      h("p", {}, "Yeni bir proje oluşturun; projeyi oluşturan kişi projenin Yürütücüsü olur. Başka bir projeye katılmak için o projenin Yürütücüsünden sizi eklemesini isteyin."),
      h("button", { type: "button", class: "btn btn-primary", onclick: newProject }, icon("plus", 16), "Proje oluştur"),
    ));
    return;
  }
  grid.replaceChildren(...state.projects.map((p) => {
    const pct = p.task_count ? Math.round((p.done_count / p.task_count) * 100) : 0;
    const stat = (label, value, tone) => h("div", { class: `pc-stat tone-${tone}` },
      h("span", { class: "pc-stat-value" }, String(value)),
      h("span", { class: "pc-stat-label" }, label),
    );
    return h("a", { class: "project-card", href: `#/project/${p.id}`, "aria-label": `${p.name} projesini aç` },
      h("div", { class: "pc-head" },
        h("span", { class: "pc-icon", style: `--avatar:${colorFor(p.id + 3)}` }, initials(p.name).slice(0, 2)),
        h("div", { class: "pc-title-wrap" },
          h("h3", { class: "pc-title" }, p.name),
          h("span", { class: "pc-sub" }, `${p.member_count} üye · ${p.open_task_count} açık görev`),
        ),
        h("span", { class: `role-pill${p.my_role === LEAD ? " is-lead" : ""}` }, p.my_role),
      ),
      h("div", { class: "pc-leads" },
        h("span", { class: "pc-leads-label" }, "Proje yürütücüsü"),
        h("div", { class: "pc-leads-list" },
          p.leads.length
            ? p.leads.map((l) => h("span", { class: "pc-lead" }, avatar(l, "xs"), l.name))
            : h("span", { class: "muted-text" }, "Belirtilmemiş"),
        ),
      ),
      h("div", { class: "pc-stats" },
        stat("Toplam görev", p.task_count, "primary"),
        stat("Devam eden", p.in_progress_count, "warning"),
        stat("Tamamlanan", p.done_count, "success"),
      ),
      h("div", { class: "pc-progress", title: `%${pct} tamamlandı` },
        h("div", { class: "bar" }, h("span", { style: `width:${pct}%` })),
        h("span", { class: "pc-pct" }, `%${pct}`),
      ),
    );
  }));
}

function newProject() {
  openProjectModal({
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
  const project = currentProject();
  if (!project) return;
  $("projectTitle").textContent = project.name;
  $("projectMeta").textContent = `${project.member_count} üye · ${project.task_count} görev · ${project.open_task_count} açık`;
  $("projectRole").textContent = project.my_role;
  $("projectRole").className = `role-pill${project.my_role === LEAD ? " is-lead" : ""}`;
  $("editProjectBtn").hidden = project.my_role !== LEAD;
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
  const stat = (label, value, alert = false) => h("div", { class: `pop-stat${alert ? " is-alert" : ""}` },
    h("span", { class: "pop-stat-label" }, label),
    h("span", { class: "pop-stat-value" }, String(value)),
  );
  return [
    h("div", { class: "pop-head" },
      avatar(m, "lg"),
      h("div", { style: "min-width:0" },
        h("div", { class: "pop-name" }, m.name, " ", h("span", { class: `role-pill${m.project_role === LEAD ? " is-lead" : ""}` }, m.project_role)),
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
  list.replaceChildren(...members.map((m) => {
    const trigger = h("button", { type: "button", class: "member-trigger", "aria-label": `${m.name} — görev bilgileri` },
      avatar(m, "sm"),
      h("span", { class: "member-name" }, m.name),
      m.project_role === LEAD ? h("span", { class: "member-lead", title: "Proje yürütücüsü" }, icon("star", 12)) : null,
      h("span", { class: "member-load", title: "Açık iş yükü" }, `${m.open_points} puan`),
    );
    attachPopover(trigger, () => memberPopover(m));
    const menuBtn = isLead()
      ? h("button", {
        type: "button", class: "member-menu", "aria-label": `${m.name} üyelik işlemleri`, "aria-haspopup": "menu",
        "data-tooltip": "Üyelik işlemleri", onclick: (e) => openMemberMenu(m, e.currentTarget),
      }, icon("more", 15))
      : null;
    return h("div", { class: `member-chip${m.project_role === LEAD ? " is-lead" : ""}` }, trigger, menuBtn);
  }));
}

function openMemberMenu(m, anchor) {
  const project = currentProject();
  const toLead = m.project_role !== LEAD;
  openMenu(anchor, [
    { heading: m.name },
    {
      label: toLead ? "Yürütücü yap" : "Üye yap", icon: "star",
      onSelect: async () => {
        const role = toLead ? LEAD : MEMBER;
        const r = await runAction(() => Api.members.setRole(project.id, m.id, role), { success: `${m.name} artık ${role}.` });
        if (r.ok) await refresh();
      },
    },
    { divider: true },
    { label: "Projeden çıkar", icon: "user-x", danger: true, onSelect: () => removeMember(m) },
  ]);
}

let memberSelect;
function renderMemberAdd() {
  if (!memberSelect || !state.board) return;
  $("memberAdd").hidden = !isLead();
  $("addPersonBtn").hidden = !isAdmin();
  const memberIds = new Set(state.board.members.map((m) => m.id));
  const candidates = state.people.filter((p) => !memberIds.has(p.id));
  memberSelect.setOptions(candidates.map((p) => ({ value: p.id, label: p.name, avatar: p })));
  memberSelect.setValue("");
  memberSelect.setDisabled(!candidates.length);
  $("memberAddBtn").disabled = !candidates.length;
}

async function addMember() {
  const personId = Number(memberSelect.value);
  if (!personId) {
    memberSelect.setInvalid(true);
    toast("Projeye eklemek için bir kişi seçin.", "error");
    return;
  }
  const r = await runAction(() => Api.members.add(state.currentProjectId, personId), {
    button: $("memberAddBtn"),
    success: (p) => `${p.name} projeye eklendi.`,
  });
  if (r.ok) await refresh({ people: true });
}

async function removeMember(m) {
  const project = currentProject();
  const { confirmed } = await confirmDialog({
    title: "Üyeyi projeden çıkar",
    message: `${m.name}, "${project.name}" projesinden çıkarılacak.`,
    details: [
      m.total_tasks ? `Bu projede atandığı ${m.total_tasks} görev atanmamış olarak kalacak.` : "Bu projede kendisine atanmış görev yok.",
      "Kişi ve proje kayıtları silinmez; yalnızca üyelik kaldırılır.",
    ],
    confirmLabel: "Projeden çıkar",
    danger: true,
    onConfirm: () => Api.members.remove(project.id, m.id),
    success: `${m.name} projeden çıkarıldı.`,
  });
  if (confirmed) await refresh({ people: true });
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
  boardView.render(tasks, { today: state.board.today, filtered: isFiltered(), flashId: state.flashTaskId });
  state.flashTaskId = null;
}

const boardView = createBoard($("board"), {
  onOpen: (task) => openTaskEditor(task),
  onMenu: (task, anchor) => openTaskMenu(task, anchor),
  onMove: (taskId, status) => moveTask(taskId, status),
});

async function moveTask(taskId, status) {
  const task = state.board.tasks.find((t) => t.id === taskId);
  if (!task || task.status === status) return;
  const previous = task.status;
  task.status = status; // iyimser güncelleme: kart hemen yeni sütunda görünür
  state.flashTaskId = taskId;
  renderTasks();
  const r = await runAction(() => Api.tasks.setStatus(taskId, status), { success: `#${task.task_number} → ${status}` });
  if (!r.ok) {
    task.status = previous;
    renderTasks();
    return;
  }
  await refresh();
}

function openTaskMenu(task, anchor) {
  openMenu(anchor, [
    { label: "Görüntüle / düzenle", icon: "pencil", onSelect: () => openTaskEditor(task) },
    { divider: true },
    { heading: "Durumu değiştir" },
    ...STATUSES.filter((s) => s !== task.status).map((s) => ({
      label: s, dot: `dot-status-${STATUS_META[s].key}`, onSelect: () => moveTask(task.id, s),
    })),
    { divider: true },
    { label: "Görevi sil", icon: "trash", danger: true, onSelect: () => deleteTask(task) },
  ]);
}

function openTaskEditor(task) {
  openTaskModal({
    task,
    members: state.board.members,
    today: today(),
    onSaved: async (saved) => {
      state.flashTaskId = saved.id;
      await refresh();
    },
    onDelete: (t, modal) => deleteTask(t, modal),
  });
}

async function deleteTask(task, parentModal) {
  const { confirmed } = await confirmDialog({
    title: "Görevi sil",
    message: `#${task.task_number} "${task.title}" görevi kalıcı olarak silinecek.`,
    details: [
      "Yalnızca bu görev silinir; proje ve kişiler etkilenmez.",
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

function setTaskFormOpen(open) {
  const btn = $("toggleTaskForm");
  const collapse = $("taskFormCollapse");
  collapse.classList.toggle("is-open", open);
  collapse.setAttribute("aria-hidden", String(!open));
  btn.setAttribute("aria-expanded", String(open));
  btn.dataset.tooltip = open ? "Formu kapat" : "Yeni görev ekle";
  btn.querySelector(".btn-label").textContent = open ? "Kapat" : "Yeni görev";
  if (open) setTimeout(() => taskForm.focus(), 180);
  else taskForm.errors.clear();
}

function buildTaskCreatePanel() {
  taskForm = createTaskForm({ members: [], today: todayISO() });
  const submit = h("button", { type: "submit", form: taskForm.form.id, class: "btn btn-primary" }, icon("plus", 16), "Görev oluştur");
  const cancel = h("button", { type: "button", class: "btn btn-secondary", onclick: () => { taskForm.reset(); setTaskFormOpen(false); } }, "Vazgeç");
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
    setTaskFormOpen(false);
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

  // --- profil formu
  const name = h("input", { id: "accName", class: "input", type: "text", autocomplete: "name", value: me.name });
  const email = h("input", { id: "accEmail", class: "input", type: "email", autocomplete: "email", value: me.email });
  const phone = h("input", { id: "accPhone", class: "input", type: "tel", autocomplete: "tel", value: me.phone ?? "", placeholder: "+90 532 123 45 67" });
  const profileForm = h("form", { class: "form-stack", novalidate: true },
    field({ label: "Ad Soyad", control: name, name: "name", required: true }),
    field({ label: "E-posta", control: email, name: "email", required: true, hint: "Giriş yaparken bu e-postayı birebir aynı yazımla kullanın." }),
    field({ label: "Telefon numarası", control: phone, name: "phone", hint: "İsteğe bağlı. 10–15 hane." }),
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

  // --- şifre değiştirme
  const current = passwordInput({ id: "accCurrent", autocomplete: "current-password" });
  const next = passwordInput({ id: "accNew", autocomplete: "new-password", placeholder: "En az 8 karakter, harf ve rakam" });
  const confirm = passwordInput({ id: "accConfirm", autocomplete: "new-password", placeholder: "Yeni şifreyi tekrar girin" });
  const pwForm = h("form", { class: "form-stack", novalidate: true },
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
    h("div", { class: "account-grid" },
      h("section", { class: "panel" },
        h("div", { class: "panel-head" }, h("div", { class: "panel-title" }, icon("user", 17), h("h2", {}, "Hesap bilgileri"))),
        h("div", { class: "panel-body" }, profileForm),
      ),
      h("section", { class: "panel" },
        h("div", { class: "panel-head" }, h("div", { class: "panel-title" }, icon("lock", 17), h("h2", {}, "Şifre değiştir"))),
        h("div", { class: "panel-body" }, pwForm),
      ),
    ),
  );
}

async function afterProfileChange() {
  await refresh({ me: true, people: true, board: false });
  if (state.view === "account") renderAccount();
}

// ======================================================================
// Kişiler modalı (yönetici ekler/düzenler; silme yok)
// ======================================================================
let peopleModal = null;

function openPeopleModal() {
  const search = h("input", { class: "input input-sm", type: "search", placeholder: "İsim, e-posta veya telefon ara…", "aria-label": "Kişi ara" });
  const list = h("div", { class: "people-list" });
  const addBtn = isAdmin()
    ? h("button", { type: "button", class: "btn btn-primary btn-sm", onclick: () => openPersonEditor(null) }, icon("plus", 16), "Yeni kullanıcı")
    : null;
  const memberIds = () => new Set(state.board?.members.map((m) => m.id) || []);

  function row(p) {
    const inProject = memberIds().has(p.id);
    const canAddToProject = state.board && isLead() && !inProject;
    return h("div", { class: "person-row" },
      avatar(p),
      h("div", { class: "person-main" },
        h("div", { class: "person-name" },
          p.name,
          p.role === "admin" ? h("span", { class: "pill" }, "Yönetici") : null,
          !p.has_account ? h("span", { class: "pill pill-muted" }, "Hesap yok") : null,
          inProject ? h("span", { class: "pill pill-success" }, "Bu projede") : null,
          p.id === state.me.id ? h("span", { class: "pill pill-muted" }, "Siz") : null,
        ),
        h("div", { class: "person-email" }, icon("mail", 13), p.email),
      ),
      h("div", { class: "person-phone person-phone-col" }, p.phone ? [icon("phone", 13), p.phone] : h("span", { class: "muted-text" }, "Telefon yok")),
      h("div", { class: "person-stats" }, `${p.project_count} proje · ${p.open_task_count} açık görev`),
      h("div", { class: "person-actions" },
        canAddToProject ? h("button", {
          type: "button", class: "btn btn-ghost btn-icon btn-sm", "aria-label": `${p.name} kişisini projeye ekle`, "data-tooltip": "Projeye ekle",
          onclick: async (e) => {
            const r = await runAction(() => Api.members.add(state.currentProjectId, p.id), { button: e.currentTarget, success: `${p.name} projeye eklendi.` });
            if (r.ok) await refresh({ people: true });
          },
        }, icon("user-plus", 17)) : null,
        isAdmin() ? h("button", { type: "button", class: "btn btn-ghost btn-icon btn-sm", "aria-label": `${p.name} düzenle`, "data-tooltip": "Düzenle", onclick: () => openPersonEditor(p) }, icon("pencil", 16)) : null,
      ),
    );
  }

  function render() {
    const q = trLower(search.value.trim());
    const people = state.people.filter((p) => !q || [p.name, p.email, p.phone].some((v) => trLower(v).includes(q)));
    list.replaceChildren(...(people.length
      ? people.map(row)
      : [h("div", { class: "list-empty" }, state.people.length ? "Aramaya uyan kişi bulunamadı." : "Henüz kayıtlı kişi yok.")]));
    modal.setDescription(`Sistemde kayıtlı ${state.people.length} kişi${isAdmin() ? "" : " · Kullanıcı eklemek ve düzenlemek için yönetici yetkisi gerekir."}`);
  }

  search.addEventListener("input", render);
  const modal = openModal({
    title: "Kişiler",
    size: "lg",
    body: h("div", {},
      h("div", { class: "people-toolbar" }, h("div", { class: "input-icon" }, icon("search", 16), search), addBtn),
      list,
    ),
    initialFocus: search,
    onClose: () => { peopleModal = null; },
  });
  peopleModal = { render };
  render();
}

function openPersonEditor(person) {
  openPersonModal({
    person,
    project: !person && state.board && isLead() ? currentProject() : null,
    currentUserId: state.me.id,
    onSaved: () => refresh({ people: true, me: person?.id === state.me.id }),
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
    description: "Son teslim tarihine 1 gün kala görevin atandığı kişiye otomatik hatırlatma gönderilir.",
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
    body.replaceChildren(info, items.length
      ? h("div", { class: "notif-list" }, items)
      : h("div", { class: "list-empty" }, "Projelerinizde henüz gönderilmiş bir hatırlatma yok."));
  }

  load();
}

// ======================================================================
// Başlangıç
// ======================================================================
async function logout() {
  await Api.auth.logout().catch(() => {});
  window.location.href = "/login";
}

function wire() {
  hydrateIcons();
  initTooltips();
  $("brandMark").replaceChildren(logoMark(32));

  // Sidebar
  setCollapsed(storage.get("sidebarCollapsed") === "1");
  $("collapseBtn").addEventListener("click", () => setCollapsed(!$("app").classList.contains("sidebar-collapsed")));
  $("menuBtn").addEventListener("click", openDrawer);
  $("sidebarBackdrop").addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && $("app").classList.contains("drawer-open")) closeDrawer(); });
  window.addEventListener("resize", debounce(() => { if (!isMobile()) closeDrawer(); }, 150));
  $("newProjectBtn").addEventListener("click", newProject);
  $("projectsNewBtn").addEventListener("click", newProject);
  $("navPeople").addEventListener("click", () => { closeDrawer(); openPeopleModal(); });
  $("navNotifications").addEventListener("click", () => { closeDrawer(); openNotificationsModal(); });
  $("userChip").addEventListener("click", () => navigate("#/account"));
  $("logoutBtn").addEventListener("click", logout);

  // Proje başlığı (yalnızca Yürütücü düzenleyebilir; silme yok)
  $("editProjectBtn").addEventListener("click", () => openProjectModal({ project: currentProject(), onSaved: () => refresh({ board: false }) }));

  // Üyeler
  memberSelect = createSelect({ placeholder: "Projeye eklenecek kişiyi seçin", ariaLabel: "Projeye eklenecek kişi", size: "sm", id: "memberSelect" });
  $("memberAdd").prepend(memberSelect.el);
  $("memberAddBtn").addEventListener("click", addMember);
  $("addPersonBtn").addEventListener("click", () => openPersonEditor(null));

  // Görevler
  buildTaskCreatePanel();
  $("toggleTaskForm").addEventListener("click", () => setTaskFormOpen(!$("taskFormCollapse").classList.contains("is-open")));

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

async function init() {
  wire();
  try {
    await Promise.all([loadMe(), loadProjects(), loadPeople()]);
    $("loadingState").hidden = true;
    if (!window.location.hash) window.history.replaceState(null, "", "#/projects");
    await route();
  } catch (err) {
    $("loadingState").replaceChildren(icon("alert", 18), `Veriler yüklenemedi: ${err.message}`);
    toast(err.message, "error");
  }
}

init();
