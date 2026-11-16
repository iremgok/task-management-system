// Uygulama giriş noktası: durum yönetimi, veri yükleme ve ekran bölümlerinin çizimi.
import { Api } from "./api.js";
import { createBoard } from "./board.js";
import { STATUSES, STATUS_META, TAGS } from "./constants.js";
import { avatar, colorFor, debounce, formatDate, formatDateTime, h, hydrateIcons, icon, initials, storage, todayISO, trLower } from "./dom.js";
import { createTaskForm, openPersonModal, openProjectModal, openTaskModal } from "./forms.js";
import { attachPopover, confirmDialog, createSelect, hidePopover, initTooltips, openMenu, openModal, runAction, toast } from "./ui.js";

const $ = (id) => document.getElementById(id);

const state = {
  projects: [],
  people: [],
  currentProjectId: null,
  board: null, // { project, today, tasks, members, stats, workload }
  filters: { q: "", assignee: "all", tag: "all" },
  flashTaskId: null,
};

const isMobile = () => window.matchMedia("(max-width: 960px)").matches;
const currentProject = () => state.projects.find((p) => p.id === state.currentProjectId) || null;
const today = () => state.board?.today || todayISO();

// ======================================================================
// Veri yükleme
// ======================================================================
async function loadProjects() {
  state.projects = await Api.projects.list();
  renderSidebarProjects();
  renderPageHead();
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

/** Bir değişiklikten sonra ilgili tüm verileri tazeler; hata olursa kullanıcıya bildirir. */
async function refresh({ projects = true, people = false, board = true } = {}) {
  try {
    await Promise.all([
      projects ? loadProjects() : null,
      people ? loadPeople() : null,
      board ? loadBoard() : null,
    ]);
  } catch (err) {
    toast(err.message, "error");
  }
}

async function selectProject(id) {
  state.currentProjectId = id;
  storage.set("currentProjectId", id ?? "");
  state.board = null;
  state.filters.assignee = "all";
  closeDrawer();
  renderSidebarProjects();
  renderShell();
  if (!id) return;
  // Önceki projenin verisi yeni proje yüklenirken görünmesin.
  const loading = () => h("div", { class: "state-block" }, h("span", { class: "spinner" }), "Yükleniyor…");
  $("board").replaceChildren(loading());
  $("stats").replaceChildren();
  $("memberList").replaceChildren();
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
function renderSidebarProjects() {
  const list = $("projectNav");
  if (!state.projects.length) {
    list.replaceChildren(h("li", { class: "nav-empty" }, "Henüz proje yok"));
    return;
  }
  list.replaceChildren(...state.projects.map((p) => h("li", {},
    h("button", {
      type: "button",
      class: `nav-item${p.id === state.currentProjectId ? " is-active" : ""}`,
      "aria-current": p.id === state.currentProjectId ? "page" : null,
      "data-tooltip": p.name, "data-tooltip-placement": "right", "data-tooltip-collapsed-only": true,
      onclick: () => selectProject(p.id),
    },
      h("span", { class: "nav-icon-box", style: `--avatar:${colorFor(p.id + 3)}` }, initials(p.name).slice(0, 2)),
      h("span", { class: "nav-label" }, p.name),
      h("span", { class: "nav-count", title: "Açık görev" }, String(p.open_task_count)),
    ),
  )));
}

function setCollapsed(collapsed) {
  $("app").classList.toggle("sidebar-collapsed", collapsed);
  storage.set("sidebarCollapsed", collapsed ? "1" : "0");
  const btn = $("collapseBtn");
  const label = collapsed ? "Menüyü genişlet" : "Menüyü daralt";
  btn.setAttribute("aria-expanded", String(!collapsed));
  btn.setAttribute("aria-label", label);
  btn.dataset.tooltip = label;
  btn.querySelector(".nav-label").textContent = label;
}

function openDrawer() { $("app").classList.add("drawer-open"); }
function closeDrawer() { $("app").classList.remove("drawer-open"); }

// ======================================================================
// Sayfa iskeleti
// ======================================================================
function renderShell() {
  const project = currentProject();
  const hasProjects = state.projects.length > 0;
  $("loadingState").hidden = true;
  $("emptyState").hidden = hasProjects && !!project;
  $("projectView").hidden = !project;
  if (!project) {
    $("emptyTitle").textContent = hasProjects ? "Bir proje seçin" : "Henüz proje yok";
    $("emptyText").textContent = hasProjects
      ? "Soldaki menüden bir proje seçerek görev panosunu görüntüleyin."
      : "İlk projenizi oluşturun; ardından üye ekleyip görevleri Kanban panosunda takip edin.";
  }
  $("mobileTitle").textContent = project?.name || "Görev Panosu";
  renderPageHead();
}

function renderPageHead() {
  const project = currentProject();
  if (!project) return;
  $("projectTitle").textContent = project.name;
  $("projectMeta").textContent = `${project.member_count} üye · ${project.task_count} görev · ${project.open_task_count} açık`;
  $("mobileTitle").textContent = project.name;
  document.title = `${project.name} · Görev Panosu`;
}

function renderProjectView() {
  if (!state.board) return;
  renderStats();
  renderMembers();
  renderMemberAdd();
  renderFilters();
  renderTasks();
  taskForm.setMembers(state.board.members);
  taskForm.setToday(state.board.today);
}

// ======================================================================
// İstatistik kartları (gerçek veriden; adet)
// ======================================================================
function renderStats() {
  const s = state.board.stats;
  const cards = [
    { label: "Toplam Açık İş", value: s.open_count, icon: "list-todo", tone: "primary", title: "Henüz tamamlanmamış görev sayısı" },
    { label: "Devam Eden İş", value: s.in_progress_count, icon: "clock", tone: "warning", title: "Durumu Devam Ediyor olan görev sayısı" },
    { label: "Tamamlanan İş", value: s.done_count, icon: "check-circle", tone: "success", title: "Durumu Tamamlandı olan görev sayısı" },
    { label: "Atanmamış İş", value: s.unassigned_open_count, icon: "user-x", tone: "neutral", title: `Kimseye atanmamış açık görev sayısı (${s.unassigned_open_points} puan)` },
  ];
  $("stats").replaceChildren(...cards.map((c) => h("div", { class: `stat-card tone-${c.tone}`, title: c.title },
    h("span", { class: "stat-icon" }, icon(c.icon, 17)),
    h("div", { class: "stat-text" },
      h("span", { class: "stat-label" }, c.label),
      h("span", { class: "stat-value" }, String(c.value)),
    ),
  )));
}

// ======================================================================
// Proje üyeleri + üye bilgi popover'ı
// ======================================================================
function memberPopover(m) {
  const stat = (label, value, alert = false) => h("div", { class: `pop-stat${alert ? " is-alert" : ""}` },
    h("span", { class: "pop-stat-label" }, label),
    h("span", { class: "pop-stat-value" }, String(value)),
  );
  return [
    h("div", { class: "pop-head" },
      avatar(m, "lg"),
      h("div", { style: "min-width:0" },
        h("div", { class: "pop-name" }, m.name),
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
    list.replaceChildren(h("p", { class: "muted-text" }, "Bu projenin henüz üyesi yok. Kişi seçip projeye ekleyin."));
    return;
  }
  list.replaceChildren(...members.map((m) => {
    const trigger = h("button", { type: "button", class: "member-trigger", "aria-label": `${m.name} — görev bilgileri` },
      avatar(m, "sm"),
      h("span", { class: "member-name" }, m.name),
      h("span", { class: "member-load", title: "Açık iş yükü (puan)" }, `${m.open_points}p`),
    );
    attachPopover(trigger, () => memberPopover(m));
    return h("div", { class: "member-chip" },
      trigger,
      h("button", {
        type: "button", class: "member-remove", "aria-label": `${m.name} kişisini projeden çıkar`,
        "data-tooltip": "Projeden çıkar", onclick: () => removeMember(m),
      }, icon("x", 13)),
    );
  }));
}

let memberSelect;
function renderMemberAdd() {
  if (!memberSelect || !state.board) return;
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
  const project = currentProject();
  const r = await runAction(() => Api.members.add(project.id, personId), {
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
      "Kişi sistemden silinmez.",
    ],
    confirmLabel: "Projeden çıkar",
    danger: true,
    onConfirm: () => Api.members.remove(project.id, m.id),
    success: `${m.name} projeden çıkarıldı.`,
  });
  if (confirmed) await refresh({ people: true });
}

// ======================================================================
// Görev filtreleri ve pano
// ======================================================================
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
      const hay = trLower(`${t.id} ${t.title} ${t.description} ${t.note} ${t.assigned_person_name || ""}`);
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
  const r = await runAction(() => Api.tasks.setStatus(taskId, status), { success: `#${taskId} → ${status}` });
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
    message: `#${task.id} "${task.title}" kalıcı olarak silinecek.`,
    details: ["Bu işlem geri alınamaz.", `#${task.id} numarası başka bir göreve verilmeyecek.`],
    confirmLabel: "Görevi sil",
    danger: true,
    onConfirm: () => Api.tasks.remove(task.id),
    success: `#${task.id} silindi.`,
  });
  if (!confirmed) return;
  parentModal?.close();
  await refresh();
}

// ======================================================================
// Yeni görev paneli (+ ile açılır/kapanır)
// ======================================================================
let taskForm;

function setTaskFormOpen(open) {
  const btn = $("toggleTaskForm");
  const collapse = $("taskFormCollapse");
  collapse.classList.toggle("is-open", open);
  collapse.setAttribute("aria-hidden", String(!open));
  btn.setAttribute("aria-expanded", String(open));
  btn.dataset.tooltip = open ? "Formu kapat" : "Yeni görev ekle";
  btn.querySelector(".btn-label").textContent = open ? "Kapat" : "Yeni görev";
  if (open) {
    setTimeout(() => taskForm.focus(), 180);
  } else {
    taskForm.errors.clear();
  }
}

function buildTaskCreatePanel() {
  taskForm = createTaskForm({ members: [], today: todayISO() });
  const submit = h("button", { type: "submit", form: taskForm.form.id, class: "btn btn-primary" }, icon("plus", 15), "Görev oluştur");
  const cancel = h("button", { type: "button", class: "btn btn-secondary", onclick: () => { taskForm.reset(); setTaskFormOpen(false); } }, "Vazgeç");
  $("taskCreate").append(
    h("div", { class: "panel-head" },
      h("div", { class: "panel-title" }, icon("plus", 16), h("h2", {}, "Yeni görev")),
      h("span", { class: "muted-text" }, "Yeni görevler Yapılacak sütununda başlar."),
    ),
    h("div", { class: "panel-body" }, taskForm.form, h("div", { class: "form-actions" }, cancel, submit)),
  );
  taskForm.form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!taskForm.validate(today())) return;
    const project = currentProject();
    const r = await runAction(() => Api.tasks.create(project.id, taskForm.getData()), {
      button: submit,
      errors: taskForm.errors,
      success: (t) => `#${t.id} "${t.title}" oluşturuldu.`,
    });
    if (!r.ok) return;
    state.flashTaskId = r.data.id;
    taskForm.reset();
    setTaskFormOpen(false);
    await refresh();
  });
}

// ======================================================================
// Proje işlemleri
// ======================================================================
async function deleteProject() {
  const project = currentProject();
  if (!project) return;
  const { confirmed } = await confirmDialog({
    title: "Projeyi sil",
    message: `"${project.name}" projesi kalıcı olarak silinecek.`,
    details: [
      `${project.task_count} görev ve bu görevlerin bildirim kayıtları silinecek.`,
      `${project.member_count} üyelik kaldırılacak (kişiler sistemde kalır).`,
      "Bu işlem geri alınamaz.",
    ],
    confirmLabel: "Projeyi sil",
    danger: true,
    onConfirm: () => Api.projects.remove(project.id),
    success: `"${project.name}" silindi.`,
  });
  if (!confirmed) return;
  await refresh({ projects: true, people: true, board: false });
  await selectProject(state.projects[0]?.id ?? null);
}

// ======================================================================
// Kişiler modalı
// ======================================================================
let peopleModal = null;

function openPeopleModal() {
  const search = h("input", { class: "input input-sm", type: "search", placeholder: "İsim, e-posta veya telefon ara…", "aria-label": "Kişi ara" });
  const list = h("div", { class: "people-list" });
  const addBtn = h("button", { type: "button", class: "btn btn-primary btn-sm", onclick: () => openPersonEditor(null) }, icon("plus", 15), "Yeni kişi");
  const memberIds = () => new Set(state.board?.members.map((m) => m.id) || []);

  function row(p) {
    const inProject = memberIds().has(p.id);
    const project = currentProject();
    return h("div", { class: "person-row" },
      avatar(p),
      h("div", { class: "person-main" },
        h("div", { class: "person-name" }, p.name, inProject ? h("span", { class: "pill" }, "Bu projede") : null),
        h("div", { class: "person-email" }, icon("mail", 12), p.email),
      ),
      h("div", { class: "person-phone person-phone-col" }, p.phone ? [icon("phone", 12), p.phone] : h("span", { style: "color:var(--subtle)" }, "Telefon yok")),
      h("div", { class: "person-stats" }, `${p.project_count} proje · ${p.open_task_count} açık görev`),
      h("div", { class: "person-actions" },
        project && !inProject ? h("button", {
          type: "button", class: "btn btn-ghost btn-icon btn-sm", "aria-label": `${p.name} kişisini projeye ekle`, "data-tooltip": "Projeye ekle",
          onclick: async (e) => {
            const r = await runAction(() => Api.members.add(project.id, p.id), { button: e.currentTarget, success: `${p.name} projeye eklendi.` });
            if (r.ok) await refresh({ people: true });
          },
        }, icon("user-plus", 16)) : null,
        h("button", { type: "button", class: "btn btn-ghost btn-icon btn-sm", "aria-label": `${p.name} düzenle`, "data-tooltip": "Düzenle", onclick: () => openPersonEditor(p) }, icon("pencil", 15)),
        h("button", { type: "button", class: "btn btn-ghost btn-icon btn-sm btn-danger-text", "aria-label": `${p.name} sil`, "data-tooltip": "Sil", onclick: () => deletePerson(p) }, icon("trash", 15)),
      ),
    );
  }

  function render() {
    const q = trLower(search.value.trim());
    const people = state.people.filter((p) => !q || [p.name, p.email, p.phone].some((v) => trLower(v).includes(q)));
    list.replaceChildren(...(people.length
      ? people.map(row)
      : [h("div", { class: "list-empty" }, state.people.length ? "Aramaya uyan kişi bulunamadı." : "Henüz kayıtlı kişi yok.")]));
    modal.setDescription(`Sistemde kayıtlı ${state.people.length} kişi`);
  }

  search.addEventListener("input", render);
  const modal = openModal({
    title: "Kişiler",
    size: "lg",
    body: h("div", {},
      h("div", { class: "people-toolbar" }, h("div", { class: "input-icon" }, icon("search", 15), search), addBtn),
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
    project: person ? null : currentProject(),
    onSaved: () => refresh({ people: true }),
  });
}

async function deletePerson(p) {
  const { confirmed } = await confirmDialog({
    title: "Kişiyi sil",
    message: `${p.name} (${p.email}) sistemden kalıcı olarak silinecek.`,
    details: [
      p.project_count ? `${p.project_count} projedeki üyeliği kaldırılacak.` : "Hiçbir projeye üye değil.",
      "Atandığı tüm görevler atanmamış olarak kalacak; görevler silinmez.",
    ],
    confirmLabel: "Kişiyi sil",
    danger: true,
    onConfirm: () => Api.people.remove(p.id),
    success: `${p.name} silindi.`,
  });
  if (confirmed) await refresh({ people: true });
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
  }, icon("refresh", 15), "Şimdi kontrol et");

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
      h("div", {}, icon("mail", 15), data.mailer === "smtp"
        ? "E-postalar SMTP sunucusu üzerinden gönderiliyor."
        : "Konsol modu: SMTP ayarlanmadığı için e-postalar gönderilmez, instance/taskmanager.log dosyasına yazılır."),
      h("div", {}, icon("clock", 15), data.scheduler_running
        ? `Otomatik tarama açık: her ${minutes} dakikada bir kontrol edilir.`
        : "Otomatik tarama bu süreçte çalışmıyor (python run.py ile başlatın)."),
    );
    const items = data.items.map((n) => {
      const st = NOTIF_STATUS[n.status] || NOTIF_STATUS.pending;
      return h("div", { class: "notif-row" },
        h("span", { class: `status-badge status-${n.status}` }, icon(st.icon, 12), st.label),
        h("div", { style: "min-width:0" },
          h("div", { class: "notif-title" }, `#${n.task_id} ${n.task_title || "(silinmiş görev)"}`),
          h("div", { class: "notif-meta" }, `${n.recipient_email} · Teslim: ${formatDate(n.due_date)} · ${n.project_name || ""} · ${n.attempts} deneme`),
          n.status === "failed" && n.last_error ? h("div", { class: "notif-error" }, n.last_error) : null,
        ),
        h("span", { class: "notif-time" }, formatDateTime(n.sent_at || n.updated_at)),
      );
    });
    body.replaceChildren(info, items.length
      ? h("div", { class: "notif-list" }, items)
      : h("div", { class: "list-empty" }, "Henüz gönderilmiş bir hatırlatma yok."));
  }

  load();
}

// ======================================================================
// Başlangıç
// ======================================================================
function wire() {
  hydrateIcons();
  initTooltips();

  // Sidebar
  setCollapsed(storage.get("sidebarCollapsed") === "1");
  $("collapseBtn").addEventListener("click", () => setCollapsed(!$("app").classList.contains("sidebar-collapsed")));
  $("menuBtn").addEventListener("click", openDrawer);
  $("sidebarBackdrop").addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && $("app").classList.contains("drawer-open")) closeDrawer(); });
  window.addEventListener("resize", debounce(() => { if (!isMobile()) closeDrawer(); }, 150));

  const newProject = () => openProjectModal({ onSaved: async (p) => { closeDrawer(); await refresh({ board: false }); await selectProject(p.id); } });
  $("newProjectBtn").addEventListener("click", newProject);
  $("emptyCreateBtn").addEventListener("click", newProject);
  $("navPeople").addEventListener("click", () => { closeDrawer(); openPeopleModal(); });
  $("navNotifications").addEventListener("click", () => { closeDrawer(); openNotificationsModal(); });

  // Proje başlığı
  $("editProjectBtn").addEventListener("click", () => openProjectModal({ project: currentProject(), onSaved: () => refresh({ board: false }) }));
  $("deleteProjectBtn").addEventListener("click", deleteProject);

  // Üyeler
  memberSelect = createSelect({ placeholder: "Projeye eklenecek kişiyi seçin", ariaLabel: "Projeye eklenecek kişi", size: "sm", id: "memberSelect" });
  $("memberAdd").prepend(memberSelect.el);
  $("memberAddBtn").addEventListener("click", addMember);
  $("showPeopleBtn").addEventListener("click", openPeopleModal);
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
}

async function init() {
  wire();
  try {
    await Promise.all([loadProjects(), loadPeople()]);
    const saved = Number(storage.get("currentProjectId"));
    const initial = state.projects.find((p) => p.id === saved) || state.projects[0];
    await selectProject(initial?.id ?? null);
  } catch (err) {
    $("loadingState").replaceChildren(icon("alert", 18), `Veriler yüklenemedi: ${err.message}`);
    toast(err.message, "error");
  }
}

init();
