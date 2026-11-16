"use strict";

/* ======================================================================
   Sabitler ve durum
   ====================================================================== */
const STATUSES = ["Yapılacak", "Devam Ediyor", "Tamamlandı"];
const STATUS_CLASS = { "Yapılacak": "todo", "Devam Ediyor": "doing", "Tamamlandı": "done" };
const PRIORITY_CLASS = { "Düşük": "low", "Orta": "mid", "Yüksek": "high" };
const TITLE_MAX = 150;
const PROJECT_MAX = 100;
const AVATAR_COLORS = ["#6d4aff", "#e8457c", "#0fa89a", "#f59e0b", "#3b82f6", "#8b5cf6", "#ef4444", "#14b8a6", "#ec4899", "#84cc16"];
const STORAGE_KEY = "taskmanager.currentProjectId";

const state = {
  projects: [],
  people: [],
  currentProjectId: null,
  members: [],
  tasks: [],
  workload: null,
};

const $ = (id) => document.getElementById(id);

/* ======================================================================
   Yardımcılar
   ====================================================================== */
async function api(path, { method = "GET", body } = {}) {
  const options = { method, headers: {} };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(path, options);
  } catch {
    throw new Error("Sunucuya ulaşılamadı.");
  }
  let data = null;
  try { data = await res.json(); } catch { /* gövde yok */ }
  if (!res.ok) throw new Error((data && data.error) || `İstek başarısız (${res.status}).`);
  return data;
}

/** Güvenli DOM oluşturucu: metinler her zaman textContent ile eklenir (XSS'e karşı). */
function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  let value;
  for (const [key, val] of Object.entries(attrs || {})) {
    if (val === null || val === undefined || val === false) continue;
    if (key === "class") el.className = val;
    else if (key === "value") value = val;
    else if (key === "style") el.style.cssText = val;
    else if (key.startsWith("on")) el.addEventListener(key.slice(2), val);
    else if (val === true) el.setAttribute(key, "");
    else el.setAttribute(key, val);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  if (value !== undefined) el.value = value;
  return el;
}

function toast(message, type = "success") {
  const el = h("div", { class: `toast ${type}`, role: type === "error" ? "alert" : "status" }, message);
  $("toasts").append(el);
  setTimeout(() => el.remove(), type === "error" ? 4500 : 2600);
}

function initials(name) {
  return name.trim().split(/\s+/).slice(0, 2).map((p) => p[0]).join("").toLocaleUpperCase("tr-TR");
}

function colorFor(id) {
  return AVATAR_COLORS[(Number(id) || 0) % AVATAR_COLORS.length];
}

function avatar(person, small = false) {
  return h("span", {
    class: small ? "avatar sm" : "avatar",
    style: `background:${colorFor(person.id)}`,
    title: person.name,
  }, initials(person.name));
}

function storageGet() {
  try { return localStorage.getItem(STORAGE_KEY); } catch { return null; }
}
function storageSet(value) {
  try { localStorage.setItem(STORAGE_KEY, String(value)); } catch { /* yok say */ }
}

function currentProject() {
  return state.projects.find((p) => p.id === state.currentProjectId) || null;
}

/* ======================================================================
   Veri yükleme
   ====================================================================== */
async function loadProjects() {
  state.projects = await api("/api/projects");
  renderProjects();
}

async function loadPeople() {
  state.people = await api("/api/people");
  renderPeople();
  renderMemberControls();
}

async function loadBoard() {
  const id = state.currentProjectId;
  if (!id) return;
  const [members, board] = await Promise.all([
    api(`/api/projects/${id}/members`),
    api(`/api/projects/${id}/tasks`),
  ]);
  if (id !== state.currentProjectId) return; // bu arada proje değiştiyse
  state.members = members;
  state.tasks = board.tasks;
  state.workload = board.workload;
  renderMemberControls();
  renderAssigneeSelect();
  renderWorkload();
  renderBoard();
}

async function refreshProjectView() {
  await Promise.all([loadBoard(), loadProjects()]);
}

async function selectProject(id) {
  state.currentProjectId = id;
  storageSet(id);
  state.members = [];
  state.tasks = [];
  state.workload = null;
  renderProjects();
  renderProjectShell();
  try {
    await loadBoard();
  } catch (err) {
    toast(err.message, "error");
  }
}

/* ======================================================================
   Render
   ====================================================================== */
function renderProjectShell() {
  const project = currentProject();
  $("emptyState").hidden = Boolean(project);
  $("projectView").hidden = !project;
  $("currentProjectLabel").textContent = project ? project.name : "Proje seçilmedi";
  $("memberForm").querySelectorAll("select, button").forEach((el) => { el.disabled = !project; });
}

function renderProjects() {
  const list = $("projectList");
  list.replaceChildren();
  if (!state.projects.length) {
    list.append(h("li", { class: "empty" }, "Henüz proje yok."));
  }
  for (const p of state.projects) {
    list.append(h("li", {},
      h("button", {
        type: "button",
        class: `project-item${p.id === state.currentProjectId ? " active" : ""}`,
        onclick: () => selectProject(p.id),
      },
        h("span", { class: "name", title: p.name }, p.name),
        h("span", { class: "meta" }, `${p.member_count} üye · ${p.open_task_count} açık`),
      ),
    ));
  }
  renderProjectShell();
}

function personRow(person) {
  return h("li", { class: "person-row" },
    avatar(person),
    h("div", { class: "info" },
      h("div", { class: "pname" }, person.name),
      h("div", { class: "pmail", title: person.email }, person.email),
    ),
  );
}

function renderPeople() {
  const list = $("peopleList");
  list.replaceChildren();
  if (!state.people.length) list.append(h("li", { class: "empty" }, "Henüz kişi kaydı yok."));
  state.people.forEach((p) => list.append(personRow(p)));
}

function renderMemberControls() {
  const select = $("memberSelect");
  const list = $("memberList");
  select.replaceChildren();
  list.replaceChildren();

  if (!currentProject()) {
    select.append(h("option", { value: "" }, "Önce proje seçin"));
    list.append(h("li", { class: "empty" }, "Proje seçilmedi."));
    return;
  }

  const memberIds = new Set(state.members.map((m) => m.id));
  const candidates = state.people.filter((p) => !memberIds.has(p.id));
  select.append(h("option", { value: "" },
    candidates.length ? "Kişi seçin…" : (state.people.length ? "Tüm kişiler üye" : "Önce kişi kaydedin")));
  candidates.forEach((p) => select.append(h("option", { value: p.id }, `${p.name} (${p.email})`)));

  if (!state.members.length) list.append(h("li", { class: "empty" }, "Bu projenin henüz üyesi yok."));
  state.members.forEach((m) => list.append(personRow(m)));
}

function assigneeOptions() {
  const opts = [h("option", { value: "" }, "— Atanmamış —")];
  state.members.forEach((m) => opts.push(h("option", { value: m.id }, m.name)));
  return opts;
}

function renderAssigneeSelect() {
  const select = $("taskAssignee");
  const previous = select.value;
  select.replaceChildren(...assigneeOptions());
  if ([...select.options].some((o) => o.value === previous)) select.value = previous;
}

function metricCard({ cls = "", label, icon, points, sub, color, ratio }) {
  return h("div", { class: `metric-card ${cls}`, style: color ? `border-left-color:${color}` : null },
    h("div", { class: "top" }, icon, h("span", { class: "label", title: label }, label)),
    h("div", { class: "value" }, String(points), " ", h("small", {}, "puan")),
    ratio !== undefined
      ? h("div", { class: "bar" }, h("span", { style: `width:${Math.round(ratio * 100)}%;background:${color}` }))
      : null,
    h("div", { class: "sub" }, sub),
  );
}

function renderWorkload() {
  const grid = $("workloadGrid");
  grid.replaceChildren();
  const w = state.workload;
  if (!w) return;

  const max = Math.max(1, w.unassigned_open_points, ...w.members.map((m) => m.open_points));

  grid.append(metricCard({
    cls: "total",
    label: "Toplam açık iş",
    icon: h("span", { class: "avatar", style: "background:rgba(255,255,255,.25)" }, "Σ"),
    points: w.total_open_points,
    sub: `${state.tasks.filter((t) => t.status !== "Tamamlandı").length} açık görev`,
  }));

  w.members.forEach((m) => {
    const person = { id: m.person_id, name: m.name };
    grid.append(metricCard({
      label: m.name,
      icon: avatar(person),
      points: m.open_points,
      sub: `${m.open_task_count} açık görev`,
      color: colorFor(m.person_id),
      ratio: m.open_points / max,
    }));
  });

  grid.append(metricCard({
    cls: "unassigned",
    label: "Atanmamış",
    icon: h("span", { class: "avatar", style: "background:#94a3b8" }, "?"),
    points: w.unassigned_open_points,
    sub: `${w.unassigned_open_task_count} açık görev`,
    color: "#94a3b8",
    ratio: w.unassigned_open_points / max,
  }));
}

function taskCard(task) {
  const idx = STATUSES.indexOf(task.status);
  const prev = STATUSES[idx - 1];
  const next = STATUSES[idx + 1];

  const assigneeSelect = h("select", {
    "aria-label": "Atanan kişi",
    value: task.assigned_person_id ?? "",
    onchange: (e) => changeAssignee(task, e.target),
  }, assigneeOptions());
  // Atanan kişi artık seçenekler arasında yoksa (ör. eski veri) yine de göster
  if (task.assigned_person_id && !state.members.some((m) => m.id === task.assigned_person_id)) {
    assigneeSelect.append(h("option", { value: task.assigned_person_id }, task.assigned_person_name || "Bilinmeyen"));
    assigneeSelect.value = task.assigned_person_id;
  }

  const moveBtn = (target, label) => h("button", {
    type: "button",
    class: `move-btn to-${STATUS_CLASS[target]}`,
    title: `Durumu "${target}" yap`,
    onclick: (e) => changeStatus(task, target, e.currentTarget),
  }, label);

  return h("article", { class: `card p-${PRIORITY_CLASS[task.priority]}${task.status === "Tamamlandı" ? " is-done" : ""}` },
    h("p", { class: "card-title" }, task.title),
    h("div", { class: "badges" },
      h("span", { class: `badge ${PRIORITY_CLASS[task.priority]}` }, task.priority),
      h("span", { class: "badge effort" }, `${task.effort_points} puan`),
      h("span", { class: "badge id" }, `#${task.id}`),
    ),
    h("div", { class: "card-assignee" },
      task.assigned_person_id
        ? avatar({ id: task.assigned_person_id, name: task.assigned_person_name || "?" }, true)
        : h("span", { class: "avatar sm", style: "background:#cbd5e1" }, "–"),
      assigneeSelect,
    ),
    h("div", { class: "card-actions" },
      prev ? moveBtn(prev, `◀ ${prev}`) : null,
      next ? moveBtn(next, `${next} ▶`) : null,
    ),
  );
}

function renderBoard() {
  const board = $("board");
  board.replaceChildren();
  for (const status of STATUSES) {
    const tasks = state.tasks.filter((t) => t.status === status);
    const points = tasks.reduce((sum, t) => sum + t.effort_points, 0);
    board.append(h("div", { class: `column ${STATUS_CLASS[status]}` },
      h("div", { class: "column-head" },
        h("span", {}, status),
        h("span", { class: "counts" },
          h("span", { class: "pill" }, `${tasks.length} görev`),
          h("span", { class: "pill" }, `${points} puan`),
        ),
      ),
      h("div", { class: "cards" },
        tasks.length ? tasks.map(taskCard) : h("div", { class: "column-empty" }, "Bu sütunda görev yok."),
      ),
    ));
  }
}

/* ======================================================================
   Eylemler
   ====================================================================== */
async function changeStatus(task, status, button) {
  button.disabled = true;
  try {
    await api(`/api/tasks/${task.id}/status`, { method: "PUT", body: { status } });
    toast(`"${task.title}" → ${status}`);
    await refreshProjectView();
  } catch (err) {
    toast(err.message, "error");
    button.disabled = false;
  }
}

async function changeAssignee(task, select) {
  const value = select.value === "" ? null : Number(select.value);
  select.disabled = true;
  try {
    await api(`/api/tasks/${task.id}/assignee`, { method: "PUT", body: { assigned_person_id: value } });
    toast(value ? "Görev atandı." : "Görev atanmamış olarak bırakıldı.");
    await refreshProjectView();
  } catch (err) {
    toast(err.message, "error");
    select.value = task.assigned_person_id ?? "";
    select.disabled = false;
  }
}

function markInvalid(input, message) {
  input.classList.add("invalid");
  input.focus();
  toast(message, "error");
}

function wireForms() {
  document.querySelectorAll("input").forEach((input) =>
    input.addEventListener("input", () => input.classList.remove("invalid")));

  // Proje oluşturma
  $("projectForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const input = $("projectName");
    const name = input.value.trim();
    if (name.length < 1) return markInvalid(input, "Proje adı boş olamaz.");
    if (name.length > PROJECT_MAX) return markInvalid(input, `Proje adı en fazla ${PROJECT_MAX} karakter olabilir.`);
    try {
      const project = await api("/api/projects", { method: "POST", body: { name } });
      input.value = "";
      toast(`"${project.name}" projesi oluşturuldu.`);
      await loadProjects();
      await selectProject(project.id);
    } catch (err) {
      toast(err.message, "error");
    }
  });

  // Kişi kaydı
  $("personForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const nameInput = $("personName");
    const emailInput = $("personEmail");
    const name = nameInput.value.trim();
    const email = emailInput.value.trim();
    if (!name) return markInvalid(nameInput, "Kişi adı zorunludur.");
    if (!email) return markInvalid(emailInput, "E-posta zorunludur.");
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return markInvalid(emailInput, "Geçerli bir e-posta adresi giriniz.");
    try {
      const person = await api("/api/people", { method: "POST", body: { name, email } });
      nameInput.value = "";
      emailInput.value = "";
      toast(`${person.name} kaydedildi.`);
      await loadPeople();
    } catch (err) {
      toast(err.message, "error");
    }
  });

  // Projeye üye ekleme
  $("memberForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = state.currentProjectId;
    const personId = Number($("memberSelect").value);
    if (!id) return toast("Önce bir proje seçin.", "error");
    if (!personId) return toast("Üye eklemek için bir kişi seçin.", "error");
    try {
      const person = await api(`/api/projects/${id}/members`, { method: "POST", body: { person_id: personId } });
      toast(`${person.name} projeye eklendi.`);
      await refreshProjectView();
    } catch (err) {
      toast(err.message, "error");
    }
  });

  // Görev oluşturma
  const titleInput = $("taskTitle");
  const counter = $("titleCounter");
  const updateCounter = () => {
    const len = titleInput.value.trim().length;
    counter.textContent = `${len} / ${TITLE_MAX}`;
    counter.classList.toggle("over", len > TITLE_MAX);
  };
  titleInput.addEventListener("input", updateCounter);

  $("taskForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = state.currentProjectId;
    if (!id) return toast("Önce bir proje seçin.", "error");

    // 1. Veri toplama ve ön temizlik (trim)
    const title = titleInput.value.trim();
    if (title.length < 1) return markInvalid(titleInput, "Görev başlığı boş olamaz.");
    if (title.length > TITLE_MAX) return markInvalid(titleInput, `Görev başlığı en fazla ${TITLE_MAX} karakter olabilir.`);
    const assigneeValue = $("taskAssignee").value;
    const body = {
      title,
      priority: $("taskPriority").value,
      effort_points: Number($("taskEffort").value),
      assigned_person_id: assigneeValue === "" ? null : Number(assigneeValue),
    };

    // 2. İstek gönderimi → 3-4. sunucu doğrulaması ve kayıt → 5. yeniden render
    const button = e.submitter || $("taskForm").querySelector("button");
    button.disabled = true;
    try {
      await api(`/api/projects/${id}/tasks`, { method: "POST", body });
      titleInput.value = "";
      updateCounter();
      toast("Görev oluşturuldu.");
      await refreshProjectView();
    } catch (err) {
      toast(err.message, "error");
    } finally {
      button.disabled = false;
    }
  });
}

/* ======================================================================
   Başlangıç
   ====================================================================== */
async function init() {
  wireForms();
  try {
    await Promise.all([loadProjects(), loadPeople()]);
    const saved = Number(storageGet());
    const initial = state.projects.find((p) => p.id === saved) || state.projects[0];
    if (initial) await selectProject(initial.id);
    else renderMemberControls();
  } catch (err) {
    toast(err.message, "error");
  }
}

document.addEventListener("DOMContentLoaded", init);
