// Kişiler sayfası: A–Z kişi listesi (proje sayısı, açık görev, toplam puan), yönetici işlemleri
// (ekle, düzenle, pasif sil / aktif et) ve etkileşimli Performans Analizi grafiği (SVG).
//
// Grafik: kişi başına yatay çubuk, tek ölçü seçilir (tek eksen kuralı): tamamlanan görev, kazanılan
// puan veya gecikme oranı. Üzerine gelince tüm ölçüler tooltip'te; erişilebilirlik için tablo görünümü.
import { Api } from "./api.js";
import { avatar, collator, h, icon, storage, trLower } from "./dom.js";
import { confirmDialog, runAction, toast } from "./ui.js";

const METRICS = [
  { key: "done_count", label: "Tamamlanan görev", unit: "görev", format: (v) => String(v) },
  { key: "done_points", label: "Kazanılan puan", unit: "puan", format: (v) => String(v) },
  { key: "late_rate", label: "Gecikme oranı", unit: "%", format: (v) => `%${v}` },
];

export function mountPeople(root, ctx) {
  let people = [];
  let perf = null;
  let showInactive = false;
  let query = "";
  let metric = storage.get("perfMetric") || "done_count";
  let perfView = "chart";

  const search = h("input", { class: "input input-sm", type: "search", placeholder: "İsim, e-posta veya telefon ara…", "aria-label": "Kişi ara", id: "peopleSearch" });
  search.addEventListener("input", () => { query = trLower(search.value.trim()); renderList(); });
  const inactiveToggle = h("label", { class: "checkbox", id: "showInactiveWrap" },
    h("input", { type: "checkbox", id: "showInactive", onchange: (e) => { showInactive = e.target.checked; loadPeople(); } }),
    h("span", {}, "Pasif kişileri göster"));
  const addBtn = h("button", { type: "button", class: "btn btn-primary btn-sm", id: "addUserBtn", onclick: () => ctx.editPerson(null) }, icon("plus", 16), "Yeni kullanıcı");
  const list = h("div", { class: "people-list" });
  const sub = h("p", { class: "page-sub" });
  const perfBody = h("div", { class: "perf-body" });
  const perfTabs = METRICS.map((m) => h("button", { type: "button", class: "seg-tab", "data-metric": m.key,
    onclick: () => { metric = m.key; storage.set("perfMetric", m.key); renderPerf(); } }, m.label));
  const viewToggle = h("button", { type: "button", class: "btn btn-ghost btn-sm", id: "perfViewToggle",
    onclick: () => { perfView = perfView === "chart" ? "table" : "chart"; renderPerf(); } });
  const perfSub = h("p", { class: "muted-text" });

  root.replaceChildren(
    h("div", { class: "page-head" },
      h("div", {}, h("h1", { class: "page-title" }, "Kişiler"), sub),
    ),
    h("section", { class: "panel perf-panel", "aria-labelledby": "perfTitle" },
      h("div", { class: "panel-head" },
        h("div", {},
          h("div", { class: "panel-title" }, icon("chart", 17), h("h2", { id: "perfTitle" }, "Performans analizi")),
          perfSub),
        h("div", { class: "perf-controls" },
          h("div", { class: "seg-tabs", role: "group", "aria-label": "Ölçü" }, perfTabs),
          viewToggle)),
      perfBody,
    ),
    h("section", { class: "panel" },
      h("div", { class: "panel-head" },
        h("div", { class: "panel-title" }, icon("users", 17), h("h2", {}, "Kişi listesi"), h("span", { class: "count-badge", id: "peopleListCount" }, "0")),
        h("div", { class: "people-toolbar" },
          h("div", { class: "input-icon" }, icon("search", 16), search),
          inactiveToggle,
          addBtn)),
      h("div", { class: "panel-body" }, list),
    ),
  );

  async function loadPeople() {
    try {
      people = await Api.people.list({ includeInactive: showInactive && ctx.isAdmin() });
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
    inactiveToggle.hidden = !ctx.isAdmin();
    addBtn.hidden = !ctx.isAdmin();
    loadPeople();
    loadPerf();
  }

  // ------------------------------------------------------------ liste
  function row(p) {
    const me = ctx.me();
    const actions = [];
    if (p.id !== me.id && p.is_active) {
      actions.push(h("button", { type: "button", class: "btn btn-ghost btn-icon btn-sm", "aria-label": `${p.name} kişisine mesaj gönder`, "data-tooltip": "Mesaj gönder",
        onclick: () => ctx.message(p.id) }, icon("message", 16)));
    }
    if (ctx.isAdmin()) {
      actions.push(h("button", { type: "button", class: "btn btn-ghost btn-icon btn-sm", "aria-label": `${p.name} düzenle`, "data-tooltip": "Düzenle", onclick: () => ctx.editPerson(p) }, icon("pencil", 16)));
      if (p.id !== me.id) {
        actions.push(p.is_active
          ? h("button", { type: "button", class: "btn btn-ghost btn-icon btn-sm btn-danger-text", "aria-label": `${p.name} pasife al`, "data-tooltip": "Pasif sil", "data-action": "deactivate", onclick: () => deactivate(p) }, icon("archive", 16))
          : h("button", { type: "button", class: "btn btn-secondary btn-sm", "data-action": "activate", onclick: (e) => activate(p, e.currentTarget) }, icon("restore", 15), "Aktif et"));
      }
    }
    return h("div", { class: `person-row${p.is_active ? "" : " is-inactive"}`, "data-id": p.id },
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
      h("div", { class: "person-actions" }, actions),
    );
  }

  function renderList() {
    const active = people.filter((p) => p.is_active).length;
    sub.textContent = `Sistemde kayıtlı ${active} aktif kişi, alfabetik sırada`;
    const shown = people.filter((p) => !query || [p.name, p.email, p.phone].some((v) => trLower(v).includes(query)));
    root.querySelector("#peopleListCount").textContent = String(shown.length);
    list.replaceChildren(...(shown.length ? shown.map(row) : [h("div", { class: "list-empty" }, people.length ? "Aramaya uyan kişi bulunamadı." : "Henüz kayıtlı kişi yok.")]));
  }

  async function deactivate(p) {
    const { confirmed } = await confirmDialog({
      title: "Kişiyi pasife al",
      message: `${p.name} pasife alınacak.`,
      details: [
        "Kişi giriş yapamaz; listelerde, proje üyelerinde ve seçim kutularında görünmez.",
        "Kayıt ve geçmiş görevleri veritabanında korunur (kalıcı silme yapılmaz).",
        "İstediğiniz zaman \"Pasif kişileri göster\" ile geri alabilirsiniz.",
      ],
      confirmLabel: "Pasife al",
      danger: true,
      onConfirm: () => Api.people.deactivate(p.id),
      success: `${p.name} pasife alındı.`,
    });
    if (confirmed) { await ctx.reloadPeople(); load(); }
  }

  async function activate(p, button) {
    const r = await runAction(() => Api.people.activate(p.id), { button, success: `${p.name} yeniden aktif.` });
    if (r.ok) { await ctx.reloadPeople(); load(); }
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
