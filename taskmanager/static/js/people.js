// Kişiler sayfası: üstte iki sekme — "Kişiler" ve "Performans Analizi" (seçilen gösterilir).
//
// * Kişiler: A–Z liste (proje sayısı, açık görev, toplam puan); Tümü / Aktif / Pasif filtresi (yönetici).
//   Satırlarda işlem ikonu yoktur. Yönetici üstteki "Düzenle" ile düzenleme moduna geçer: kişiye tıklayınca
//   düzenleme penceresi açılır (en altta "Kişiyi Sil" = pasif silme); kutular işaretlenerek toplu silinir.
//   Mesajlaşma Mesajlarım ekranından yapılır.
// * Performans Analizi: kişi başına yatay çubuk, tek ölçü seçilir (tek eksen kuralı): tamamlanan görev,
//   kazanılan puan veya gecikme oranı. Üzerine gelince tüm ölçüler tooltip'te; tablo görünümü de var.
import { Api } from "./api.js";
import { avatar, collator, h, icon, storage, trLower } from "./dom.js";
import { confirmDialog, createSelect, runAction, toast } from "./ui.js";

const METRICS = [
  { key: "done_count", label: "Tamamlanan görev", unit: "görev", format: (v) => String(v) },
  { key: "done_points", label: "Kazanılan puan", unit: "puan", format: (v) => String(v) },
  { key: "late_rate", label: "Gecikme oranı", unit: "%", format: (v) => `%${v}` },
];

export function mountPeople(root, ctx) {
  let people = [];
  let perf = null;
  let filter = "active"; // all | active | inactive
  let query = "";
  let metric = storage.get("perfMetric") || "done_count";
  let perfView = "chart";
  let section = storage.get("peopleSection") === "performance" ? "performance" : "people";
  let editing = false;
  const selected = new Set();

  const search = h("input", { class: "input input-sm", type: "search", placeholder: "İsim, e-posta veya telefon ara…", "aria-label": "Kişi ara", id: "peopleSearch" });
  search.addEventListener("input", () => { query = trLower(search.value.trim()); renderList(); });
  const statusFilter = createSelect({ id: "peopleStatusFilter", size: "sm", ariaLabel: "Durum filtresi", value: filter,
    options: [{ value: "all", label: "Tümü", icon: "users" }, { value: "active", label: "Aktif", icon: "check-circle" }, { value: "inactive", label: "Pasif", icon: "archive" }],
    onChange: (v) => { filter = v; selected.clear(); loadPeople(); } });
  const addBtn = h("button", { type: "button", class: "btn btn-primary btn-sm", id: "addUserBtn", onclick: () => ctx.editPerson(null) }, icon("plus", 16), "Yeni kullanıcı");
  const editBtn = h("button", { type: "button", class: "btn btn-secondary btn-sm", id: "peopleEditBtn", "aria-pressed": "false",
    onclick: () => setEditing(!editing) });
  const bulkBtn = h("button", { type: "button", class: "btn btn-danger btn-sm", id: "bulkDeleteBtn", onclick: bulkDelete });
  const editBar = h("div", { class: "edit-bar", id: "peopleEditBar" },
    h("span", { class: "muted-text" }, "Kişiyi düzenlemek için üzerine tıklayın, toplu silmek için kutuları işaretleyin."), bulkBtn);
  const list = h("div", { class: "people-list" });
  const sub = h("p", { class: "page-sub" });
  const perfBody = h("div", { class: "perf-body" });
  const perfTabs = METRICS.map((m) => h("button", { type: "button", class: "seg-tab", "data-metric": m.key,
    onclick: () => { metric = m.key; storage.set("perfMetric", m.key); renderPerf(); } }, m.label));
  const viewToggle = h("button", { type: "button", class: "btn btn-ghost btn-sm", id: "perfViewToggle",
    onclick: () => { perfView = perfView === "chart" ? "table" : "chart"; renderPerf(); } });
  const perfSub = h("p", { class: "muted-text" });

  const sectionTabs = [["people", "Kişiler", "users"], ["performance", "Performans Analizi", "chart"]].map(([key, label, ic]) =>
    h("button", { type: "button", role: "tab", class: "seg-tab", id: `peopleTab-${key}`, "data-section": key,
      onclick: () => selectSection(key) }, icon(ic, 15), label));

  const peoplePanel = h("section", { class: "panel", id: "peoplePanel", role: "tabpanel" },
    h("div", { class: "panel-head" },
      h("div", { class: "panel-title" }, icon("users", 17), h("h2", {}, "Kişi listesi"), h("span", { class: "count-badge", id: "peopleListCount" }, "0")),
      h("div", { class: "people-toolbar" },
        h("div", { class: "input-icon" }, icon("search", 16), search),
        statusFilter.el, editBtn, addBtn)),
    editBar,
    h("div", { class: "panel-body" }, list));
  const perfPanel = h("section", { class: "panel perf-panel", id: "perfPanel", role: "tabpanel", "aria-labelledby": "perfTitle" },
    h("div", { class: "panel-head" },
      h("div", {},
        h("div", { class: "panel-title" }, icon("chart", 17), h("h2", { id: "perfTitle" }, "Performans analizi")),
        perfSub),
      h("div", { class: "perf-controls" },
        h("div", { class: "seg-tabs", role: "group", "aria-label": "Ölçü" }, perfTabs),
        viewToggle)),
    perfBody);

  root.replaceChildren(
    h("div", { class: "page-head" },
      h("div", {}, h("h1", { class: "page-title" }, "Kişiler"), sub),
    ),
    h("div", { class: "seg-tabs section-tabs", role: "tablist", "aria-label": "Kişiler bölümleri" }, sectionTabs),
    peoplePanel,
    perfPanel,
  );

  function selectSection(key) {
    section = key;
    storage.set("peopleSection", key);
    sectionTabs.forEach((b) => b.setAttribute("aria-selected", String(b.dataset.section === key)));
    peoplePanel.hidden = key !== "people";
    perfPanel.hidden = key !== "performance";
    if (key === "performance") loadPerf();
  }

  function setEditing(on) {
    editing = on && ctx.isAdmin();
    selected.clear();
    editBtn.setAttribute("aria-pressed", String(editing));
    editBtn.replaceChildren(icon(editing ? "check" : "pencil", 15), editing ? "Düzenlemeyi bitir" : "Düzenle");
    renderList();
  }

  async function loadPeople() {
    try {
      const all = await Api.people.list({ includeInactive: ctx.isAdmin() && filter !== "active" });
      people = filter === "inactive" ? all.filter((p) => !p.is_active) : all;
      renderList();
    } catch (err) { toast(err.message, "error"); }
  }

  async function loadPerf() {
    try {
      perf = await Api.people.performance();
      renderPerf();
    } catch (err) {
      perfBody.replaceChildren(h("div", { class: "list-empty" }, err.message));
    }
  }

  function load() {
    statusFilter.el.hidden = !ctx.isAdmin();
    addBtn.hidden = !ctx.isAdmin();
    editBtn.hidden = !ctx.isAdmin();
    setEditing(false);
    selectSection(section);
    loadPeople();
    if (section === "performance") loadPerf();
  }

  // ------------------------------------------------------------ liste
  function row(p) {
    const me = ctx.me();
    const selectable = editing && p.id !== me.id && p.is_active;
    const check = selectable ? h("input", {
      type: "checkbox", class: "person-check", "aria-label": `${p.name} seç`, checked: selected.has(p.id),
      onclick: (e) => e.stopPropagation(),
      onchange: (e) => { if (e.target.checked) selected.add(p.id); else selected.delete(p.id); updateBulk(); e.currentTarget.closest(".person-row").classList.toggle("is-selected", e.target.checked); },
    }) : (editing ? h("span", { class: "person-check-spacer" }) : null);
    return h("div", {
      class: `person-row${p.is_active ? "" : " is-inactive"}${editing ? " is-editable" : ""}${selected.has(p.id) ? " is-selected" : ""}`,
      "data-id": p.id, tabindex: editing ? "0" : null, role: editing ? "button" : null,
      onclick: editing ? () => openPerson(p) : null,
      onkeydown: editing ? (e) => { if (e.key === "Enter" && e.target === e.currentTarget) openPerson(p); } : null,
    },
    check,
    avatar(p),
    h("div", { class: "person-main" },
      h("div", { class: "person-name" },
        p.name,
        p.role === "admin" ? h("span", { class: "pill" }, "Yönetici") : null,
        !p.is_active ? h("span", { class: "pill pill-muted" }, "Pasif") : null,
        p.id === me.id ? h("span", { class: "pill pill-muted" }, "Siz") : null,
      ),
      h("div", { class: "person-stats" },
        h("span", {}, h("strong", {}, String(p.project_count)), " proje"),
        h("span", {}, h("strong", {}, String(p.open_task_count)), " açık görev"),
        h("span", {}, h("strong", {}, String(p.total_points)), " toplam puan")),
    ),
    h("div", { class: "person-contact" },
      h("div", { class: "person-email" }, icon("mail", 13), p.email),
      h("div", { class: "person-phone" }, p.phone ? [icon("phone", 13), p.phone] : h("span", { class: "muted-text" }, "Telefon yok"))),
    editing ? h("span", { class: "person-edit-hint", "aria-hidden": "true" }, icon("chevron-right", 16)) : null,
    );
  }

  function updateBulk() {
    bulkBtn.replaceChildren(icon("trash", 15), `Seçilenleri Sil (${selected.size})`);
    bulkBtn.disabled = !selected.size;
  }

  function renderList() {
    const active = people.filter((p) => p.is_active).length;
    sub.textContent = `Sistemde kayıtlı ${active} aktif kişi, alfabetik sırada`;
    const shown = people.filter((p) => !query || [p.name, p.email, p.phone].some((v) => trLower(v).includes(query)));
    root.querySelector("#peopleListCount").textContent = String(shown.length);
    editBar.hidden = !editing;
    peoplePanel.classList.toggle("is-editing", editing);
    updateBulk();
    list.replaceChildren(...(shown.length ? shown.map(row) : [h("div", { class: "list-empty" }, people.length ? "Aramaya uyan kişi bulunamadı." : "Bu filtrede kişi yok.")]));
  }

  function openPerson(p) {
    if (!p.is_active) { activate(p); return; }
    ctx.editPerson(p, { onDelete: (person, modal) => deactivate(person, modal) });
  }

  async function deactivate(p, parentModal) {
    const { confirmed } = await confirmDialog({
      title: "Kişiyi Sil",
      message: `${p.name} silinecek (pasife alınacak).`,
      details: [
        "Kişi giriş yapamaz; listelerde, proje üyelerinde ve seçim kutularında görünmez.",
        "Kayıt ve geçmiş görevleri veritabanında korunur (kalıcı silme yapılmaz).",
        "Durum filtresinden \"Pasif\" seçilerek yeniden aktif edilebilir.",
      ],
      confirmLabel: "Kişiyi Sil",
      danger: true,
      onConfirm: () => Api.people.deactivate(p.id),
      success: `${p.name} silindi (pasif).`,
    });
    if (confirmed) { parentModal?.close(); await ctx.reloadPeople(); loadPeople(); }
  }

  async function bulkDelete() {
    const ids = [...selected];
    if (!ids.length) return;
    const names = people.filter((p) => selected.has(p.id)).map((p) => p.name);
    const { confirmed } = await confirmDialog({
      title: "Seçilenleri Sil",
      message: `${ids.length} kişi silinecek (pasife alınacak).`,
      details: [names.join(", "), "Kayıtlar veritabanında korunur; Pasif filtresinden geri alınabilir."],
      confirmLabel: `${ids.length} kişiyi sil`,
      danger: true,
      onConfirm: () => Api.people.deactivateMany(ids),
      success: `${ids.length} kişi silindi (pasif).`,
    });
    if (confirmed) { selected.clear(); await ctx.reloadPeople(); loadPeople(); }
  }

  async function activate(p) {
    const { confirmed } = await confirmDialog({
      title: "Kişiyi aktif et", message: `${p.name} yeniden aktif edilsin mi?`, details: ["Kişi tekrar giriş yapabilir ve projelere eklenebilir."],
      confirmLabel: "Aktif et", onConfirm: () => Api.people.activate(p.id), success: `${p.name} yeniden aktif.`,
    });
    if (confirmed) { await ctx.reloadPeople(); loadPeople(); }
  }

  // ------------------------------------------------------- performans
  function renderPerf() {
    perfTabs.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.metric === metric)));
    viewToggle.replaceChildren(icon(perfView === "chart" ? "table" : "chart", 15), perfView === "chart" ? "Tablo" : "Grafik");
    if (!perf) { perfBody.replaceChildren(h("div", { class: "state-block" }, h("span", { class: "spinner" }), "Yükleniyor…")); return; }
    perfSub.textContent = perf.scope === "all"
      ? `Tüm aktif projeler (${perf.project_count}) · gecikme: süresi geçmiş açık görevler + geç tamamlananlar`
      : `Üyesi olduğunuz ${perf.project_count} proje · gecikme: süresi geçmiş açık görevler + geç tamamlananlar`;
    if (!perf.people.length) { perfBody.replaceChildren(h("div", { class: "list-empty" }, "Gösterilecek veri yok.")); return; }
    perfBody.replaceChildren(perfView === "chart" ? chart() : table());
  }

  function chart() {
    const m = METRICS.find((x) => x.key === metric);
    const rows = [...perf.people].sort((a, b) => b[m.key] - a[m.key] || collator.compare(a.name, b.name));
    const max = m.key === "late_rate" ? 100 : Math.max(1, ...rows.map((r) => r[m.key]));
    const ticks = niceTicks(max);
    const scaleMax = ticks[ticks.length - 1];
    const tip = h("div", { class: "chart-tip", role: "status", hidden: true });
    const wrap = h("div", { class: "perf-chart", role: "img", "aria-label": `${m.label} kişi başına çubuk grafik` });
    const axis = h("div", { class: "perf-axis", "aria-hidden": "true" }, h("span", { class: "perf-axis-spacer" }),
      h("div", { class: "perf-axis-track" }, ticks.map((t) => h("span", { style: `left:${(t / scaleMax) * 100}%` }, m.format(t)))));
    const body = rows.map((r) => {
      const v = r[m.key];
      const pct = (v / scaleMax) * 100;
      const bar = h("div", { class: "perf-row", tabindex: "0", "data-id": r.id,
        "aria-label": `${r.name}: ${m.format(v)} ${m.unit === "%" ? "" : m.unit}`.trim() },
      h("span", { class: "perf-name" }, avatar(r, "xs"), h("span", {}, r.name)),
      h("div", { class: "perf-track" },
        ticks.map((t) => h("span", { class: "perf-grid", style: `left:${(t / scaleMax) * 100}%` })),
        h("span", { class: "perf-bar", style: `width:${Math.max(pct, v ? 1.5 : 0)}%` }),
        h("span", { class: "perf-value", style: `left:${pct}%` }, m.format(v))));
      const show = () => {
        tip.replaceChildren(
          h("strong", {}, r.name),
          h("span", {}, `Tamamlanan: ${r.done_count} / ${r.total_tasks} görev`),
          h("span", {}, `Kazanılan puan: ${r.done_points} / ${r.total_points}`),
          h("span", {}, `Gecikme: ${r.late_count} / ${r.with_due} teslim tarihli görev (%${r.late_rate})`),
          h("span", {}, `Açık görev: ${r.open_count}`));
        tip.hidden = false;
        const wr = wrap.getBoundingClientRect();
        const br = bar.getBoundingClientRect();
        tip.style.top = `${br.bottom - wr.top + 4}px`;
        tip.style.left = `${Math.min(Math.max(8, br.left - wr.left + 160), wr.width - 280)}px`;
        bar.classList.add("is-hover");
      };
      const hide = () => { tip.hidden = true; bar.classList.remove("is-hover"); };
      bar.addEventListener("mouseenter", show);
      bar.addEventListener("mouseleave", hide);
      bar.addEventListener("focus", show);
      bar.addEventListener("blur", hide);
      return bar;
    });
    wrap.append(axis, ...body, tip);
    return wrap;
  }

  function table() {
    const rows = [...perf.people].sort((a, b) => collator.compare(a.name, b.name));
    return h("div", { class: "table-wrap" }, h("table", { class: "data-table perf-table" },
      h("caption", { class: "sr-only" }, "Kişi performans tablosu"),
      h("thead", {}, h("tr", {}, ["Kişi", "Görev", "Tamamlanan", "Kazanılan puan", "Toplam puan", "Geciken", "Gecikme oranı"].map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", {}, rows.map((r) => h("tr", {},
        h("td", {}, h("span", { class: "tp-person" }, avatar(r, "xs"), r.name)),
        h("td", { class: "num" }, String(r.total_tasks)),
        h("td", { class: "num" }, String(r.done_count)),
        h("td", { class: "num" }, String(r.done_points)),
        h("td", { class: "num" }, String(r.total_points)),
        h("td", { class: "num" }, `${r.late_count}/${r.with_due}`),
        h("td", { class: "num" }, `%${r.late_rate}`))))));
  }

  return { load };
}

function niceTicks(max) {
  const steps = [1, 2, 5, 10, 20, 25, 50, 100, 200, 500];
  const step = steps.find((s) => max / s <= 5) || Math.ceil(max / 5);
  const out = [];
  for (let v = 0; v <= max + step - 1e-9; v += step) out.push(v);
  if (out[out.length - 1] < max) out.push(out[out.length - 1] + step);
  return out;
}
