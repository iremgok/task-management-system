// Formlar: proje, kullanıcı (kişi) ve görev formları (oluşturma + düzenleme), alan/hata bileşenleri.
import { Api } from "./api.js";
import { EFFORT_POINTS, LEAD, LIMITS, PRIORITIES, PRIORITY_KEY, STATUSES, STATUS_META, TAGS } from "./constants.js";
import { h, icon, uid } from "./dom.js";
import { createSelect, openModal, runAction } from "./ui.js";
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
    type: "button", class: "input-affix", "aria-label": "Şifreyi göster", tabindex: "-1",
    onclick: () => {
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      toggle.setAttribute("aria-label", show ? "Şifreyi gizle" : "Şifreyi göster");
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
export function openProjectModal({ project = null, onSaved } = {}) {
  const formId = uid("project-form");
  const input = h("input", {
    id: `${formId}-name`, class: "input", type: "text", autocomplete: "off",
    placeholder: "Örn. Mobil Uygulama v3", value: project?.name ?? "",
  });
  const counter = h("span", { class: "char-counter" });
  const form = h("form", { id: formId, class: "form-stack", novalidate: true },
    field({ label: "Proje adı", control: input, name: "name", required: true, aside: counter, hint: "1–100 karakter. Baştaki ve sondaki boşluklar dikkate alınmaz." }),
  );
  const errors = createFormErrors(form);
  const updateCounter = () => {
    const len = input.value.trim().length;
    counter.textContent = `${len}/${LIMITS.projectName}`;
    counter.classList.toggle("is-over", len > LIMITS.projectName);
  };
  input.addEventListener("input", updateCounter);
  updateCounter();

  const submit = h("button", { type: "submit", form: formId, class: "btn btn-primary" }, project ? "Kaydet" : "Proje oluştur");
  const modal = openModal({
    title: project ? "Projeyi düzenle" : "Yeni proje",
    description: project ? null : "Projeyi oluşturan kişi projenin Yürütücüsü olur.",
    size: "sm",
    body: form,
    footer: [cancelButton(() => modal), submit],
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = input.value.trim();
    const error = validateProjectName(name);
    if (error) return errors.show("name", error, true);
    const r = await runAction(
      () => (project ? Api.projects.update(project.id, { name }) : Api.projects.create({ name })),
      { button: submit, errors, success: (p) => (project ? "Proje güncellendi." : `"${p.name}" projesi oluşturuldu.`) },
    );
    if (r.ok) {
      modal.close();
      onSaved?.(r.data);
    }
  });
}

// ======================================================================
// Kullanıcı formu (yönetici: ekleme / düzenleme)
// ======================================================================
const SYSTEM_ROLE_OPTIONS = [
  { value: "member", label: "Kullanıcı", icon: "user" },
  { value: "admin", label: "Yönetici", icon: "shield" },
];

export function openPersonModal({ person = null, project = null, currentUserId = null, onSaved } = {}) {
  const formId = uid("person-form");
  const name = h("input", { id: `${formId}-name`, class: "input", type: "text", autocomplete: "off", placeholder: "Örn. Ayşe Yılmaz", value: person?.name ?? "" });
  const email = h("input", { id: `${formId}-email`, class: "input", type: "email", autocomplete: "off", placeholder: "ornek@sirket.com", value: person?.email ?? "" });
  const phone = h("input", { id: `${formId}-phone`, class: "input", type: "tel", autocomplete: "off", placeholder: "+90 532 123 45 67", value: person?.phone ?? "" });
  const password = passwordInput({ id: `${formId}-password`, autocomplete: "new-password", placeholder: person ? "Değiştirmek için yeni şifre girin" : "En az 8 karakter, harf ve rakam" });
  const role = createSelect({ id: `${formId}-role`, options: SYSTEM_ROLE_OPTIONS, value: person?.role ?? "member", ariaLabel: "Sistem rolü" });
  if (person && person.id === currentUserId) role.setDisabled(true); // kendi yönetici yetkisini kaldıramaz
  const addToProject = project && !person ? h("input", { type: "checkbox", checked: true }) : null;

  const passwordHint = person
    ? (person.has_account ? "Boş bırakılırsa şifre değişmez." : "Bu kişinin henüz hesabı yok; şifre tanımlarsanız giriş yapabilir.")
    : "En az 8 karakter; en az bir harf ve bir rakam.";
  const form = h("form", { id: formId, class: "form-stack", novalidate: true },
    field({ label: "Ad Soyad", control: name, name: "name", required: true }),
    field({ label: "E-posta", control: email, name: "email", required: true, hint: "Büyük/küçük harfe duyarlıdır: Ali@x.com ve ali@x.com farklı kayıtlardır." }),
    field({ label: "Telefon numarası", control: phone, name: "phone", hint: "İsteğe bağlı. 10–15 hane." }),
    field({ label: person ? "Yeni şifre" : "Şifre", control: password.el, forId: password.input.id, name: "password", required: !person, hint: passwordHint }),
    field({ label: "Sistem rolü", control: role.el, forId: role.trigger.id, name: "role", hint: "Yöneticiler kullanıcı ekleyip düzenleyebilir." }),
    addToProject ? h("label", { class: "checkbox" }, addToProject, h("span", {}, `"${project.name}" projesine üye olarak ekle`)) : null,
  );
  const errors = createFormErrors(form);
  const submit = h("button", { type: "submit", form: formId, class: "btn btn-primary" }, person ? "Değişiklikleri kaydet" : "Kullanıcıyı ekle");
  const modal = openModal({
    title: person ? "Kullanıcıyı düzenle" : "Yeni kullanıcı",
    description: person ? person.email : "Sisteme giriş yapabilecek yeni bir kullanıcı hesabı oluşturun.",
    size: "sm",
    body: form,
    footer: [cancelButton(() => modal), submit],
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
  const wrap = h("div", { class: "tag-picker", role: "radiogroup", "aria-label": "Görev etiketi" });
  const buttons = TAGS.map((tag) => h("button", {
    type: "button", role: "radio", class: `tag-option tag-${tag.toLowerCase()}`, "data-tag": tag,
    "aria-checked": String(tag === current), tabindex: tag === current ? "0" : "-1",
    onclick: () => set(tag),
  }, tag));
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
  const wrap = h("div", { class: "effort-picker", role: "radiogroup", "aria-label": "İş yükü puanı" });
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
  const lead = createSelect({ id: `${id}-lead`, options: leadOptions(members), value: task ? (task.lead_person_id ?? "") : (defaultLeadId ?? ""), ariaLabel: "Proje yürütücüsü" });
  const assignee = createSelect({ id: `${id}-assignee`, options: memberOptions(members), value: task?.assigned_person_id ?? "", ariaLabel: "Atanacak kişi" });
  const effort = createEffortPicker(task?.effort_points ?? 3);
  const priority = createSelect({ id: `${id}-priority`, options: PRIORITIES.map((p) => ({ value: p, label: p, dot: `dot-prio-${PRIORITY_KEY[p]}` })), value: task?.priority ?? "Orta", ariaLabel: "Önem derecesi" });
  const status = withStatus
    ? createSelect({ id: `${id}-status`, options: STATUSES.map((s) => ({ value: s, label: s, dot: `dot-status-${STATUS_META[s].key}` })), value: task.status, ariaLabel: "Durum" })
    : null;
  const tag = createTagPicker(task?.tag ?? "FEATURE");
  const counter = h("span", { class: "char-counter" });

  const grid = h("div", { class: "form-grid" },
    field({ label: "Görev başlığı", control: title, name: "title", required: true, span: 4, aside: counter }),
    field({ label: "Görev açıklaması", control: description, name: "description", span: 2 }),
    field({ label: "Görev notu", control: note, name: "note", span: 2 }),
    field({ label: "Proje yürütücüsü", control: lead.el, forId: lead.trigger.id, name: "lead_person_id", hint: "Projede Yürütücü rolündeki kişiler" }),
    field({ label: "Atanacak kişi", control: assignee.el, forId: assignee.trigger.id, name: "assigned_person_id", hint: "En fazla bir proje üyesi" }),
    field({ label: "Son teslim tarihi", control: due, name: "due_date", hint: "1 gün önce e-posta hatırlatması" }),
    field({ label: "Önem derecesi", control: priority.el, forId: priority.trigger.id, name: "priority" }),
    field({ label: "İş yükü puanı", control: effort.el, name: "effort_points", required: true, span: 2, hint: "Saat değil, göreli büyüklük (Fibonacci)" }),
    status ? field({ label: "Durum", control: status.el, forId: status.trigger.id, name: "status", span: 2 }) : null,
    field({ label: "Görev etiketi", control: tag.el, name: "tag", span: status ? 4 : 2 }),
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
      ...(status ? { status: status.value } : {}),
    };
  }

  return {
    form,
    errors,
    getData,
    validate(currentToday = today) {
      return errors.showAll(validateTask(getData(), { today: currentToday, originalDue: task?.due_date ?? null }));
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
      errors.clear();
      updateCounter();
    },
    setMembers(next, nextDefaultLead = suggestedLead) {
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

/** Görev düzenleme modalı: tüm alanlar + durum, kaydet ve sil. */
export function openTaskModal({ task, members, today, onSaved, onDelete }) {
  const tf = createTaskForm({ task, members, today, withStatus: true });
  const save = h("button", { type: "submit", form: tf.form.id, class: "btn btn-primary" }, "Değişiklikleri kaydet");
  const remove = h("button", { type: "button", class: "btn btn-ghost btn-danger-text", onclick: () => onDelete(task, modal) }, icon("trash", 15), "Görevi sil");
  const modal = openModal({
    title: `#${task.task_number} · Görevi düzenle`,
    description: task.title,
    size: "lg",
    body: tf.form,
    footer: [remove, h("span", { class: "spacer" }), cancelButton(() => modal), save],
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
