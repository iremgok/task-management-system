// Formlar: proje, kullanıcı (kişi) ve görev formları (oluşturma + düzenleme), alan/hata bileşenleri.
import { Api } from "./api.js";
import { EFFORT_POINTS, LEAD, SUBTASK_POINTS, LIMITS, PRIORITIES, PRIORITY_KEY, PROJECT_TYPES, STATUSES, STATUS_META, TAGS, tagLabel } from "./constants.js";
import { avatar, h, icon, sortByName, uid } from "./dom.js";
import { createMultiSelect, createSelect, openModal, runAction, toast } from "./ui.js";
import { validatePerson, validateProjectName, validateTask } from "./validation.js";

// ======================================================================
// Alan ve hata yönetimi
// ======================================================================
export function field({ label, control, name, required = false, hint, span, forId, aside }) {
  const targetId = forId || control.id;
  return h("div", { class: `field${span ? ` span-${span}` : ""}`, "data-field": name },
    h("div", { class: "field-label-row" },
      h("label", { class: "field-label", for: targetId }, label, required ? h("span", { class: "req", "aria-hidden": "true" }, "*") : null),
      aside || null,
    ),
    control,
    hint ? h("div", { class: "field-hint" }, hint) : null,
    h("div", { class: "field-error", role: "alert" }),
  );
}

export function createFormErrors(root) {
  const api = {
    show(name, message, focus = false) {
      const f = root.querySelector(`[data-field="${name}"]`);
      if (!f) return false;
      f.classList.add("has-error");
      f.querySelector(".field-error").textContent = message;
      if (focus) f.querySelector("input, textarea, .select-trigger, button")?.focus();
      return true;
    },
    clear(name) {
      const fields = name ? root.querySelectorAll(`[data-field="${name}"]`) : root.querySelectorAll(".field.has-error");
      fields.forEach((f) => {
        f.classList.remove("has-error");
        f.querySelector(".field-error").textContent = "";
      });
    },
    showAll(errors) {
      api.clear();
      const entries = Object.entries(errors);
      entries.forEach(([name, msg], i) => api.show(name, msg, i === 0));
      return entries.length === 0;
    },
  };
  // Kullanıcı alanı düzelttiğinde hata mesajı kaybolur.
  const clearOwn = (e) => {
    const f = e.target.closest?.(".field.has-error");
    if (f) api.clear(f.dataset.field);
  };
  root.addEventListener("input", clearOwn);
  root.addEventListener("change", clearOwn);
  return api;
}

/** Göster/gizle butonlu şifre alanı. */
export function passwordInput({ id, placeholder = "••••••••", autocomplete = "current-password" } = {}) {
  const input = h("input", { id, class: "input", type: "password", autocomplete, placeholder, maxlength: "128" });
  const toggle = h("button", {
    type: "button", class: "input-affix", "aria-label": "Şifreyi Göster", tabindex: "-1",
    onclick: () => {
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      toggle.setAttribute("aria-label", show ? "Şifreyi Gizle" : "Şifreyi Göster");
      toggle.replaceChildren(icon(show ? "eye-off" : "eye", 16));
    },
  }, icon("eye", 16));
  const wrap = h("div", { class: "input-with-affix" }, input, toggle);
  return { el: wrap, input };
}

function cancelButton(getModal) {
  return h("button", { type: "button", class: "btn btn-secondary", onclick: () => getModal().close() }, "Vazgeç");
}

// ======================================================================
// Proje formu
// ======================================================================
function withCounter(input, max) {
  const counter = h("span", { class: "char-counter" });
  const update = () => {
    const len = input.value.trim().length;
    counter.textContent = `${len}/${max}`;
    counter.classList.toggle("is-over", len > max);
  };
  input.addEventListener("input", update);
  update();
  return counter;
}

/**
 * Proje oluşturma / düzenleme.
 * @param people  sistemdeki aktif kişiler (lider ve üye seçimi için)
 * @param me      giriş yapan kullanıcı (varsayılan lider)
 * @param onArchive(project, modal) düzenlemede "Pasif sil (arşivle)"
 */
export function openProjectModal({ project = null, people = [], me = null, onSaved, onArchive } = {}) {
  const formId = uid("project-form");
  const input = h("input", {
    id: `${formId}-name`, class: "input", type: "text", autocomplete: "off",
    placeholder: "Örn. Mobil Uygulama v3", value: project?.name ?? "",
  });
  const counter = withCounter(input, LIMITS.projectName);
  const type = createSelect({ id: `${formId}-type`, ariaLabel: "Proje Türü", value: project?.project_type ?? "Yazılım",
    options: PROJECT_TYPES.map((t) => ({ value: t, label: t, icon: "briefcase" })) });
  const personOptions = sortByName(people).map((p) => ({ value: p.id, label: p.name, avatar: p }));
  const leader = createSelect({ id: `${formId}-leader`, ariaLabel: "Proje Lideri", options: personOptions,
    value: project?.leader_id ?? me?.id ?? "" });
  const members = project ? null : createMultiSelect({ id: `${formId}-members`, ariaLabel: "Proje Üyeleri",
    placeholder: "Projeye eklenecek kişileri seçin",
    options: personOptions.filter((o) => o.value !== me?.id) });
  const description = h("textarea", { id: `${formId}-desc`, class: "input", rows: "4",
    placeholder: "Projenin amacı, kapsamı ve hedefleri…", value: project?.description ?? "" });
  const descCounter = withCounter(description, LIMITS.projectDescription);

  const form = h("form", { id: formId, class: "form-grid form-grid-2", novalidate: true },
    field({ label: "Proje Adı", control: input, name: "name", required: true, aside: counter, span: 4 }),
    field({ label: "Proje Türü", control: type.el, forId: type.trigger.id, name: "project_type" }),
    field({ label: "Proje Lideri", control: leader.el, forId: leader.trigger.id, name: "leader_id",
      hint: "Kişi ekleyip çıkarabilir, görev açıp kapatabilir" }),
    members ? field({ label: "Proje Üyeleri", control: members.el, forId: members.trigger.id, name: "member_ids", span: 4 }) : null,
    field({ label: "Proje Açıklaması", control: description, name: "description", aside: descCounter, span: 4 }),
  );
  const errors = createFormErrors(form);

  const danger = project && onArchive ? h("div", { class: "danger-zone" },
    h("div", {},
      h("strong", {}, "Projeyi Pasife Al"),
      h("p", { class: "muted-text" }, "Proje listelerden kaldırılır; görevleri, üyeleri ve mesajları silinmez ve geri alınabilir."),
    ),
    h("button", { type: "button", class: "btn btn-secondary btn-danger-text", id: "archiveProjectBtn",
      onclick: () => onArchive(project, modal) }, icon("trash", 15), "Projeyi Sil"),
  ) : null;

  const submit = h("button", { type: "submit", form: formId, class: "btn btn-primary" }, project ? "Kaydet" : "Proje Oluştur");
  const modal = openModal({
    title: project ? "Projeyi Düzenle" : "Yeni Proje",
    description: project ? null : "Projeyi oluşturan kişi ve Proje Lideri, projenin Yürütücüsü olur.",
    size: "md",
    body: h("div", { class: "form-stack" }, form, danger),
    footer: [cancelButton(() => modal), submit],
    initialFocus: input,
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const data = {
      name: input.value.trim(),
      project_type: type.value,
      leader_id: leader.value ? Number(leader.value) : null,
      description: description.value.trim(),
      ...(members ? { member_ids: members.values } : {}),
    };
    const errs = {};
    const nameError = validateProjectName(data.name);
    if (nameError) errs.name = nameError;
    if (data.description.length > LIMITS.projectDescription) errs.description = `Açıklama en fazla ${LIMITS.projectDescription} karakter olabilir.`;
    if (!errors.showAll(errs)) return;
    const r = await runAction(
      () => (project ? Api.projects.update(project.id, data) : Api.projects.create(data)),
      { button: submit, errors, success: (p) => (project ? "Proje güncellendi." : `"${p.name}" projesi oluşturuldu.`) },
    );
    if (r.ok) {
      modal.close();
      onSaved?.(r.data);
    }
  });
  return modal;
}

// ======================================================================
// Kullanıcı formu (yönetici: ekleme / düzenleme)
// ======================================================================
const SYSTEM_ROLE_OPTIONS = [
  { value: "member", label: "Kullanıcı", icon: "user" },
  { value: "admin", label: "Yönetici", icon: "shield" },
];

export function openPersonModal({ person = null, project = null, currentUserId = null, onSaved, onDelete } = {}) {
  const formId = uid("person-form");
  const name = h("input", { id: `${formId}-name`, class: "input", type: "text", autocomplete: "off", placeholder: "Örn. Ayşe Yılmaz", value: person?.name ?? "" });
  const email = h("input", { id: `${formId}-email`, class: "input", type: "email", autocomplete: "off", placeholder: "ornek@sirket.com", value: person?.email ?? "" });
  const phone = h("input", { id: `${formId}-phone`, class: "input", type: "tel", autocomplete: "off", placeholder: "+90 532 123 45 67", value: person?.phone ?? "" });
  const password = passwordInput({ id: `${formId}-password`, autocomplete: "new-password", placeholder: person ? "Değiştirmek için yeni şifre girin" : "En az 8 karakter, harf ve rakam" });
  const role = createSelect({ id: `${formId}-role`, options: SYSTEM_ROLE_OPTIONS, value: person?.role ?? "member", ariaLabel: "Sistem Rolü" });
  if (person && person.id === currentUserId) role.setDisabled(true); // kendi yönetici yetkisini kaldıramaz
  const addToProject = project && !person ? h("input", { type: "checkbox", checked: true }) : null;

  const passwordHint = person
    ? (person.has_account ? "Boş bırakılırsa şifre değişmez." : "Bu kişinin henüz hesabı yok; şifre tanımlarsanız giriş yapabilir.")
    : "En az 8 karakter; en az bir harf ve bir rakam.";
  const form = h("form", { id: formId, class: "form-stack", novalidate: true },
    field({ label: "Ad Soyad", control: name, name: "name", required: true }),
    field({ label: "E-posta", control: email, name: "email", required: true, hint: "Büyük/küçük harfe duyarlıdır: Ali@x.com ve ali@x.com farklı kayıtlardır." }),
    field({ label: "Telefon Numarası", control: phone, name: "phone" }),
    field({ label: person ? "Yeni Şifre" : "Şifre", control: password.el, forId: password.input.id, name: "password", required: !person, hint: passwordHint }),
    field({ label: "Sistem Rolü", control: role.el, forId: role.trigger.id, name: "role", hint: "Yöneticiler kullanıcı ekleyip düzenleyebilir." }),
    addToProject ? h("label", { class: "checkbox" }, addToProject, h("span", {}, `"${project.name}" projesine üye olarak ekle`)) : null,
  );
  const errors = createFormErrors(form);
  const submit = h("button", { type: "submit", form: formId, class: "btn btn-primary" }, person ? "Değişiklikleri Kaydet" : "Kullanıcıyı Ekle");
  const modal = openModal({
    title: person ? "Kullanıcıyı Düzenle" : "Yeni Kullanıcı",
    description: person ? person.email : "Sisteme giriş yapabilecek yeni bir kullanıcı hesabı oluşturun.",
    size: "sm",
    body: form,
    footer: [
      person && onDelete && person.id !== currentUserId && person.is_active
        ? h("button", { type: "button", class: "btn btn-ghost btn-danger-text", id: "deletePersonBtn", onclick: () => onDelete(person, modal) }, icon("trash", 15), "Kişiyi Sil")
        : null,
      person && onDelete ? h("span", { class: "spacer" }) : null,
      cancelButton(() => modal), submit,
    ].filter(Boolean),
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const data = {
      name: name.value.trim(), email: email.value.trim(), phone: phone.value.trim() || null,
      password: password.input.value, role: role.value,
    };
    if (!errors.showAll(validatePerson(data, { passwordRequired: !person }))) return;
    if (person && !data.password) delete data.password;
    const join = addToProject?.checked;
    const r = await runAction(async () => {
      const saved = person ? await Api.people.update(person.id, data) : await Api.people.create(data);
      if (join) await Api.members.add(project.id, saved.id);
      return saved;
    }, {
      button: submit,
      errors,
      success: (p) => (person ? `${p.name} güncellendi.` : join ? `${p.name} eklendi ve projeye üye yapıldı.` : `${p.name} eklendi.`),
    });
    if (r.ok) {
      modal.close();
      onSaved?.(r.data);
    }
  });
}

// ======================================================================
// Görev formu (oluşturma paneli ve düzenleme modalında ortak)
// ======================================================================
export function memberOptions(members) {
  return [
    { value: "", label: "Atanmamış", icon: "user-x" },
    ...members.map((m) => ({ value: m.id, label: m.name, avatar: m })),
  ];
}

export function leadOptions(members) {
  return [
    { value: "", label: "Belirtilmemiş", icon: "user-x" },
    ...members.filter((m) => m.project_role === LEAD).map((m) => ({ value: m.id, label: m.name, avatar: m })),
  ];
}

function createTagPicker(value) {
  let current = value;
  const wrap = h("div", { class: "tag-picker", role: "radiogroup", "aria-label": "Görev Etiketi" });
  const buttons = TAGS.map((tag) => h("button", {
    type: "button", role: "radio", class: `tag-option tag-${tag.toLowerCase()}`, "data-tag": tag,
    "aria-checked": String(tag === current), tabindex: tag === current ? "0" : "-1",
    onclick: () => set(tag),
  }, tagLabel(tag)));
  wrap.append(...buttons);
  wrap.addEventListener("keydown", (e) => {
    if (!["ArrowRight", "ArrowLeft", "ArrowDown", "ArrowUp"].includes(e.key)) return;
    e.preventDefault();
    const step = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : -1;
    const next = TAGS[(TAGS.indexOf(current) + step + TAGS.length) % TAGS.length];
    set(next);
    buttons[TAGS.indexOf(next)].focus();
  });
  function set(tag) {
    current = tag;
    buttons.forEach((b) => {
      const on = b.dataset.tag === tag;
      b.setAttribute("aria-checked", String(on));
      b.tabIndex = on ? 0 : -1;
    });
    wrap.dispatchEvent(new Event("change", { bubbles: true }));
  }
  return { el: wrap, get value() { return current; }, set, focus: () => buttons[TAGS.indexOf(current)].focus() };
}

/** Puan seçimi: yalnızca 1, 2, 3, 5, 8, 13 seçilebilen kartlar. */
function createEffortPicker(value) {
  let current = value;
  const wrap = h("div", { class: "effort-picker", role: "radiogroup", "aria-label": "İş Yükü Puanı" });
  const buttons = EFFORT_POINTS.map((p) => h("button", {
    type: "button", role: "radio", class: "effort-option", "data-points": p,
    "aria-checked": String(p === current), tabindex: p === current ? "0" : "-1",
    title: `${p} puan`, onclick: () => set(p),
  }, String(p)));
  wrap.append(...buttons);
  wrap.addEventListener("keydown", (e) => {
    if (!["ArrowRight", "ArrowLeft"].includes(e.key)) return;
    e.preventDefault();
    const i = EFFORT_POINTS.indexOf(current) + (e.key === "ArrowRight" ? 1 : -1);
    const next = EFFORT_POINTS[(i + EFFORT_POINTS.length) % EFFORT_POINTS.length];
    set(next);
    buttons[EFFORT_POINTS.indexOf(next)].focus();
  });
  function set(p) {
    current = p;
    buttons.forEach((b) => {
      const on = Number(b.dataset.points) === p;
      b.setAttribute("aria-checked", String(on));
      b.tabIndex = on ? 0 : -1;
    });
    wrap.dispatchEvent(new Event("change", { bubbles: true }));
  }
  return { el: wrap, get value() { return current; }, set };
}

/**
 * @param defaultLeadId yeni görevde önerilen yürütücü (ör. giriş yapan kullanıcı Yürütücü ise kendisi)
 */
export function createTaskForm({ task = null, members = [], today, withStatus = false, defaultLeadId = null }) {
  const id = uid("task-form");
  const title = h("input", { id: `${id}-title`, class: "input", type: "text", autocomplete: "off", placeholder: "Örn. Ödeme sayfasında kupon alanı", value: task?.title ?? "" });
  const description = h("textarea", { id: `${id}-description`, class: "input", rows: "3", placeholder: "Görevin kapsamı, kabul kriterleri…", value: task?.description ?? "" });
  const note = h("textarea", { id: `${id}-note`, class: "input", rows: "3", placeholder: "Göreve özel ek notlar…", value: task?.note ?? "" });
  const due = h("input", { id: `${id}-due`, class: "input", type: "date", value: task?.due_date ?? "" });
  const lead = createSelect({ id: `${id}-lead`, options: leadOptions(members), value: task ? (task.lead_person_id ?? "") : (defaultLeadId ?? ""), ariaLabel: "Proje Yürütücüsü" });
  const assignee = createSelect({ id: `${id}-assignee`, options: memberOptions(members), value: task?.assigned_person_id ?? "", ariaLabel: "Atanacak Kişi" });
  const effort = createEffortPicker(task?.effort_points ?? 3);
  const priority = createSelect({ id: `${id}-priority`, options: PRIORITIES.map((p) => ({ value: p, label: p, dot: `dot-prio-${PRIORITY_KEY[p]}` })), value: task?.priority ?? "Orta", ariaLabel: "Önem Derecesi" });
  const status = withStatus
    ? createSelect({ id: `${id}-status`, options: STATUSES.map((s) => ({ value: s, label: s, dot: `dot-status-${STATUS_META[s].key}` })), value: task.status, ariaLabel: "Durum" })
    : null;
  const tag = createTagPicker(task?.tag ?? "FEATURE");
  const customTag = h("input", { id: `${id}-custom-tag`, class: "input input-sm custom-tag-input", type: "text", autocomplete: "off",
    maxlength: "40", placeholder: "Etiket adı yazın (en fazla 30 karakter)", value: task?.custom_tag ?? "", "aria-label": "Diğer Etiket Adı" });
  const customTagWrap = h("div", { class: "custom-tag field", "data-field": "custom_tag" }, customTag, h("div", { class: "field-error", role: "alert" }));
  const syncCustomTag = () => { customTagWrap.hidden = tag.value !== "OTHER"; };
  tag.el.addEventListener("change", () => { syncCustomTag(); if (tag.value === "OTHER") customTag.focus(); });
  syncCustomTag();
  const subtaskBuilder = task ? null : createSubtaskBuilder(() => effort.value);
  const counter = h("span", { class: "char-counter" });

  const grid = h("div", { class: "form-grid" },
    field({ label: "Görev Başlığı", control: title, name: "title", required: true, span: 4, aside: counter }),
    field({ label: "Görev Açıklaması", control: description, name: "description", span: 2 }),
    field({ label: "Görev Notu", control: note, name: "note", span: 2 }),
    field({ label: "Proje Yürütücüsü", control: lead.el, forId: lead.trigger.id, name: "lead_person_id", hint: "Projede Yürütücü rolündeki kişiler" }),
    field({ label: "Atanacak Kişi", control: assignee.el, forId: assignee.trigger.id, name: "assigned_person_id", hint: "En fazla bir proje üyesi" }),
    field({ label: "Son Teslim Tarihi", control: due, name: "due_date", hint: "1 gün önce e-posta hatırlatması" }),
    field({ label: "Önem Derecesi", control: priority.el, forId: priority.trigger.id, name: "priority" }),
    field({ label: "İş Yükü Puanı", control: effort.el, name: "effort_points", required: true, span: 2 }),
    status ? field({ label: "Durum", control: status.el, forId: status.trigger.id, name: "status", span: 2 }) : null,
    field({ label: "Görev Etiketi", control: h("div", { class: "tag-field" }, tag.el, customTagWrap), name: "tag", span: status ? 4 : 2 }),

    subtaskBuilder ? field({ label: "Alt Görevler", control: subtaskBuilder.el, name: "subtasks", span: 4 }) : null,
  );
  const form = h("form", { id, class: "task-form", novalidate: true }, grid);
  const errors = createFormErrors(form);

  const updateCounter = () => {
    const len = title.value.trim().length;
    counter.textContent = `${len}/${LIMITS.taskTitle}`;
    counter.classList.toggle("is-over", len > LIMITS.taskTitle);
  };
  title.addEventListener("input", updateCounter);
  updateCounter();
  const updateMinDate = (t) => { if (!task || !task.due_date || task.due_date >= t) due.min = t; else due.removeAttribute("min"); };
  if (today) updateMinDate(today);

  let suggestedLead = defaultLeadId;

  function getData() {
    return {
      title: title.value.trim(),
      description: description.value.trim(),
      note: note.value.trim(),
      lead_person_id: lead.value === "" ? null : Number(lead.value),
      assigned_person_id: assignee.value === "" ? null : Number(assignee.value),
      due_date: due.value || null,
      effort_points: Number(effort.value),
      priority: priority.value,
      tag: tag.value,
      custom_tag: tag.value === "OTHER" ? customTag.value.trim() : null,
      ...(status ? { status: status.value } : {}),
      ...(subtaskBuilder ? { subtasks: subtaskBuilder.values() } : {}),
    };
  }

  return {
    form,
    errors,
    getData,
    validate(currentToday = today) {
      const data = getData();
      const errs = validateTask(data, { today: currentToday, originalDue: task?.due_date ?? null });
      if (data.tag === "OTHER") {
        if (!data.custom_tag) errs.custom_tag = "Diğer etiketi için bir ad yazın.";
        else if (data.custom_tag.length > 30) errs.custom_tag = "Etiket adı en fazla 30 karakter olabilir.";
      }
      const subError = subtaskBuilder?.validate(data.effort_points);
      if (subError) errs.subtasks = subError;
      return errors.showAll(errs);
    },
    reset() {
      form.reset();
      title.value = "";
      description.value = "";
      note.value = "";
      due.value = "";
      assignee.setValue("");
      lead.setValue(suggestedLead ?? "");
      effort.set(3);
      priority.setValue("Orta");
      tag.set("FEATURE");
      customTag.value = "";
      subtaskBuilder?.reset();
      errors.clear();
      updateCounter();
    },
    setMembers(next, nextDefaultLead = suggestedLead) {
      subtaskBuilder?.setMembers(next);
      const keepLead = lead.value;
      assignee.setOptions(memberOptions(next));
      lead.setOptions(leadOptions(next));
      suggestedLead = nextDefaultLead;
      const leadIds = next.filter((m) => m.project_role === LEAD).map((m) => String(m.id));
      lead.setValue(leadIds.includes(keepLead) ? keepLead : (suggestedLead ?? ""));
    },
    setToday(t) { updateMinDate(t); },
    focus() { title.focus(); },
  };
}

/**
 * Alt görevler: ekle, tamamlandı işaretle, sil. Değişiklikler anında kaydedilir.
 * @param onChange() alt görev sayısı/ilerlemesi değişince (panoyu tazelemek için)
 */
function subtaskPointOptions(parentPoints) {
  return SUBTASK_POINTS.filter((p) => p === 0 || p < parentPoints).map((p) => ({ value: p, label: p === 0 ? "0 puan" : `${p} puan` }));
}

/** Yeni görev formunda alt görev listesi (görevle birlikte kaydedilir). */
function createSubtaskBuilder(getParentPoints) {
  let members = [];
  let rows = [];
  const list = h("div", { class: "subtask-builder-list" });
  const input = h("input", { class: "input input-sm", type: "text", placeholder: "Alt görev başlığı yazıp Enter'a basın", "aria-label": "Alt Görev Başlığı", maxlength: "170" });
  const add = h("button", { type: "button", class: "btn btn-secondary btn-sm" }, icon("plus", 15), "Alt Görev Ekle");
  const addRow = () => {
    const title = input.value.trim();
    if (!title) { input.focus(); return; }
    const assignee = createSelect({ size: "sm", ariaLabel: "Alt görev sorumlusu", options: memberOptions(members) });
    const points = createSelect({ size: "sm", ariaLabel: "Alt görev puanı", value: 0, options: subtaskPointOptions(getParentPoints()) });
    const row = { title, assignee, points };
    row.el = h("div", { class: "subtask-builder-row" },
      icon("check-square", 15), h("span", { class: "subtask-title" }, title), assignee.el, points.el,
      h("button", { type: "button", class: "btn btn-ghost btn-xs", "aria-label": `${title} alt görevini kaldır`,
        onclick: () => { rows = rows.filter((r) => r !== row); row.el.remove(); } }, icon("x", 14)));
    rows.push(row);
    list.append(row.el);
    input.value = "";
    input.focus();
  };
  add.addEventListener("click", addRow);
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); addRow(); } });
  return {
    el: h("div", { class: "subtask-builder" }, list, h("div", { class: "subtask-add" }, input, add)),
    values: () => rows.map((r) => ({ title: r.title, assigned_person_id: r.assignee.value ? Number(r.assignee.value) : null, effort_points: Number(r.points.value) || 0 })),
    validate(parent) {
      if (rows.some((r) => r.title.length > LIMITS.subtaskTitle)) return `Alt görev başlığı en fazla ${LIMITS.subtaskTitle} karakter olabilir.`;
      if (rows.some((r) => Number(r.points.value) && Number(r.points.value) >= parent)) return `Alt görev puanı ana görev puanından (${parent}) düşük olmalıdır.`;
      return null;
    },
    setMembers(next) { members = next; rows.forEach((r) => r.assignee.setOptions(memberOptions(next))); },
    reset() { rows = []; list.replaceChildren(); input.value = ""; },
  };
}

export function createSubtaskPanel(task, { members = [], onChange } = {}) {
  let items = [];
  const list = h("ul", { class: "subtask-list" });
  const progressBar = h("span", { style: "width:0%" });
  const progressText = h("span", { class: "subtask-count" });
  const input = h("input", { class: "input input-sm", type: "text", placeholder: "Alt görev ekle…", maxlength: String(LIMITS.subtaskTitle + 20), "aria-label": "Yeni Alt Görev", id: `subtask-input-${task.id}` });
  const addBtn = h("button", { type: "submit", class: "btn btn-secondary btn-sm" }, icon("plus", 15), "Ekle");
  const addForm = h("form", { class: "subtask-add", novalidate: true }, input, addBtn);

  function render() {
    const done = items.filter((s) => s.is_done).length;
    const pct = items.length ? Math.round((done / items.length) * 100) : 0;
    progressBar.style.width = `${pct}%`;
    progressText.textContent = items.length ? `${done}/${items.length} tamamlandı · %${pct}` : "Henüz alt görev yok";
    list.replaceChildren(...items.map((s) => {
      const assignee = createSelect({ size: "sm", ariaLabel: `${s.title} sorumlusu`, value: s.assigned_person_id ?? "",
        options: memberOptions(members), onChange: (v) => patch(s, { assigned_person_id: v ? Number(v) : null }) });
      const points = createSelect({ size: "sm", ariaLabel: `${s.title} puanı`, value: s.effort_points ?? 0,
        options: subtaskPointOptions(task.effort_points), onChange: (v) => patch(s, { effort_points: Number(v) }) });
      return h("li", { class: `subtask${s.is_done ? " is-done" : ""}`, "data-id": s.id },
        h("label", { class: "checkbox" },
          h("input", { type: "checkbox", checked: Boolean(s.is_done), onchange: (e) => toggle(s, e.target.checked) }),
          h("span", { class: "subtask-title" }, s.title)),
        h("div", { class: "subtask-meta" }, assignee.el, points.el),
        h("button", { type: "button", class: "btn btn-ghost btn-xs", "aria-label": `${s.title} alt görevini sil`, onclick: () => remove(s) }, icon("x", 14)),
      );
    }));
  }
  async function patch(s, data) {
    const r = await runAction(() => Api.subtasks.update(s.id, data), { success: "Alt görev güncellendi." });
    if (r.ok) Object.assign(s, r.data);
    render();
    onChange?.();
  }
  async function load() {
    try { items = await Api.subtasks.list(task.id); render(); } catch (err) { toast(err.message, "error"); }
  }
  async function toggle(s, done) {
    const r = await runAction(() => Api.subtasks.update(s.id, { is_done: done }));
    if (r.ok) Object.assign(s, r.data);
    render();
    onChange?.();
  }
  async function remove(s) {
    const r = await runAction(() => Api.subtasks.remove(s.id));
    if (r.ok) { items = items.filter((x) => x.id !== s.id); render(); onChange?.(); }
  }
  addForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    e.stopPropagation();
    const title = input.value.trim();
    if (!title) { input.focus(); return; }
    if (title.length > LIMITS.subtaskTitle) { toast(`Alt görev en fazla ${LIMITS.subtaskTitle} karakter olabilir.`, "error"); return; }
    const r = await runAction(() => Api.subtasks.create(task.id, title), { button: addBtn });
    if (r.ok) { items.push(r.data); input.value = ""; render(); onChange?.(); input.focus(); }
  });
  render();
  load();
  return h("section", { class: "subtasks" },
    h("div", { class: "subtasks-head" },
      h("h3", {}, icon("check-square", 16), "Alt Görevler"),
      progressText),
    h("div", { class: "bar subtask-bar" }, progressBar),
    list,
    addForm);
}

/** Görev düzenleme modalı: tüm alanlar + durum + alt görevler, kaydet ve sil. */
export function openTaskModal({ task, members, today, onSaved, onDelete, onSubtasksChange }) {
  const tf = createTaskForm({ task, members, today, withStatus: true });
  const save = h("button", { type: "submit", form: tf.form.id, class: "btn btn-primary" }, "Değişiklikleri Kaydet");
  const remove = h("button", { type: "button", class: "btn btn-ghost btn-danger-text", onclick: () => onDelete(task, modal) }, icon("trash", 15), "Görevi Sil");
  const modal = openModal({
    title: `#${task.task_number} · Görevi Düzenle`,
    description: task.title,
    size: "lg",
    body: h("div", { class: "task-modal-body" }, tf.form, createSubtaskPanel(task, { members, onChange: onSubtasksChange })),
    footer: [remove, h("span", { class: "spacer" }), cancelButton(() => modal), save],
    initialFocus: tf.form.querySelector("input"),
  });

  tf.form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!tf.validate()) return;
    const r = await runAction(() => Api.tasks.update(task.id, tf.getData()), {
      button: save,
      errors: tf.errors,
      success: (t) => `#${t.task_number} güncellendi.`,
    });
    if (r.ok) {
      modal.close();
      onSaved?.(r.data);
    }
  });
  return modal;
}
