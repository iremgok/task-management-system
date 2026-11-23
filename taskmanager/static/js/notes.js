// Notlar: kişisel notlar. Kanban (sürükle-bırak ile sütunlar arası taşıma) ve tablo görünümü.
import { Api } from "./api.js";
import { LIMITS, NOTE_COLORS, NOTE_STATUSES } from "./constants.js";
import { enableDragAndDrop } from "./dnd.js";
import { collator, formatDateTime, h, icon, storage, trLower } from "./dom.js";
import { createFormErrors, field } from "./forms.js";
import { confirmDialog, createSelect, createSwatchPicker, openMenu, openModal, runAction, toast } from "./ui.js";

const STATUS_ICON = { "Fikirler": "sticky-note", "Yapılacaklar": "list-todo", "Tamamlananlar": "check-circle" };
const colorLabel = (v) => NOTE_COLORS.find((c) => c.value === v)?.label || v;

export function mountNotes(root) {
  let notes = [];
  let view = storage.get("notesView") === "table" ? "table" : "kanban";
  let query = "";
  let sort = { key: "updated_at", dir: -1 };

  const search = h("input", { class: "input input-sm", type: "search", placeholder: "Notlarda ara", "aria-label": "Notlarda ara", id: "noteSearch" });
  search.addEventListener("input", () => { query = trLower(search.value.trim()); render(); });
  const viewBtns = ["kanban", "table"].map((v) => h("button", {
    type: "button", class: "seg-tab", "data-view": v, id: v === "kanban" ? "notesKanbanBtn" : "notesTableBtn",
    "aria-pressed": "false", onclick: () => { view = v; storage.set("notesView", v); render(); },
  }, icon(v === "kanban" ? "columns" : "table", 15), v === "kanban" ? "Kanban" : "Tablo"));
  const body = h("div", { class: "notes-body" });

  root.replaceChildren(
    h("div", { class: "page-head" },
      h("div", {}, h("h1", { class: "page-title" }, "Notlar"), h("p", { class: "page-sub", id: "notesSub" }, "")),
      h("div", { class: "page-actions" },
        h("button", { type: "button", class: "btn btn-primary", id: "newNoteBtn", onclick: () => openNoteModal(null) }, icon("plus", 16), "Yeni not")),
    ),
    h("div", { class: "notes-toolbar" },
      h("div", { class: "seg-tabs", role: "group", "aria-label": "Görünüm" }, viewBtns),
      h("div", { class: "input-icon" }, icon("search", 16), search),
    ),
    body,
  );

  enableDragAndDrop(body, {
    item: ".note-card",
    zone: ".note-column",
    list: ".note-card",
    onDrop: (el, zone, index) => move(Number(el.dataset.id), zone.dataset.status, index),
  });

  async function load() {
    try {
      notes = await Api.notes.list();
      render();
    } catch (err) {
      toast(err.message, "error");
    }
  }

  const visible = () => notes.filter((n) => !query || trLower(`${n.title} ${n.content}`).includes(query));

  function render() {
    viewBtns.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.view === view)));
    root.querySelector("#notesSub").textContent = notes.length ? `${notes.length} not · yalnızca siz görürsünüz` : "Fikirlerinizi ve yapılacaklarınızı not alın; yalnızca siz görürsünüz.";
    body.classList.toggle("is-table", view === "table");
    if (view === "kanban") renderKanban();
    else renderTable();
  }

  function noteCard(n) {
    return h("article", { class: `note-card note-${n.color}`, "data-id": n.id, tabindex: "0", "aria-label": n.title,
      onkeydown: (e) => { if (e.key === "Enter" && e.target === e.currentTarget) openNoteModal(n); },
      ondblclick: () => openNoteModal(n) },
    h("div", { class: "note-head" },
      h("h3", { class: "note-title" }, n.title),
      h("button", { type: "button", class: "btn btn-ghost btn-xs note-menu", "aria-label": `${n.title} not işlemleri`, "aria-haspopup": "menu",
        onclick: (e) => noteMenu(n, e.currentTarget) }, icon("more", 16))),
    n.content ? h("p", { class: "note-content" }, n.content) : null,
    h("div", { class: "note-foot" }, h("span", {}, formatDateTime(n.updated_at))),
    );
  }

  function renderKanban() {
    const shown = visible();
    body.replaceChildren(h("div", { class: "notes-board" }, NOTE_STATUSES.map((s) => {
      const items = shown.filter((n) => n.status === s);
      return h("section", { class: "note-column", "data-status": s, "aria-label": s },
        h("header", { class: "column-head" },
          icon(STATUS_ICON[s], 16),
          h("h3", { class: "column-title" }, s),
          h("span", { class: "count-badge" }, String(items.length)),
          h("button", { type: "button", class: "btn btn-ghost btn-xs", style: "margin-left:auto", "aria-label": `${s} sütununa not ekle`,
            onclick: () => openNoteModal(null, s) }, icon("plus", 16))),
        h("div", { class: "note-list" }, items.length ? items.map(noteCard)
          : h("div", { class: "column-empty" }, icon("move", 18), query ? "Aramaya uyan not yok" : "Notları buraya sürükleyin")));
    })));
  }

  function renderTable() {
    const shown = visible().sort((a, b) => {
      const va = a[sort.key] ?? "";
      const vb = b[sort.key] ?? "";
      if (sort.key === "status") return (NOTE_STATUSES.indexOf(va) - NOTE_STATUSES.indexOf(vb)) * sort.dir;
      return (typeof va === "string" ? collator.compare(va, vb) : va - vb) * sort.dir;
    });
    const th = (key, label) => h("th", { scope: "col", "aria-sort": sort.key === key ? (sort.dir > 0 ? "ascending" : "descending") : "none" },
      h("button", { type: "button", class: "th-sort", onclick: () => { sort = { key, dir: sort.key === key ? -sort.dir : 1 }; render(); } },
        label, sort.key === key ? icon(sort.dir > 0 ? "chevron-down" : "chevron-right", 13) : null));
    if (!shown.length) {
      body.replaceChildren(h("div", { class: "list-empty" }, query ? "Aramaya uyan not yok." : "Henüz not yok."));
      return;
    }
    body.replaceChildren(h("div", { class: "table-wrap" }, h("table", { class: "data-table notes-table" },
      h("thead", {}, h("tr", {}, th("title", "Başlık"), h("th", { scope: "col" }, "İçerik"), th("status", "Sütun"), th("color", "Renk"), th("updated_at", "Güncellendi"), h("th", { scope: "col" }, h("span", { class: "sr-only" }, "İşlemler")))),
      h("tbody", {}, shown.map((n) => {
        const statusSel = createSelect({ size: "sm", ariaLabel: `${n.title} sütunu`, value: n.status,
          options: NOTE_STATUSES.map((s) => ({ value: s, label: s, icon: STATUS_ICON[s] })),
          onChange: (v) => move(n.id, v, null) });
        return h("tr", { "data-id": n.id },
          h("td", { class: "cell-title" }, h("span", { class: `note-dot note-${n.color}` }), n.title),
          h("td", { class: "cell-content" }, n.content || h("span", { class: "muted-text" }, "—")),
          h("td", {}, statusSel.el),
          h("td", {}, h("button", { type: "button", class: "btn btn-ghost btn-sm", onclick: (e) => colorMenu(n, e.currentTarget) },
            h("span", { class: `note-dot note-${n.color}` }), colorLabel(n.color))),
          h("td", { class: "muted-text" }, formatDateTime(n.updated_at)),
          h("td", { class: "cell-actions" }, h("button", { type: "button", class: "btn btn-ghost btn-xs", "aria-label": `${n.title} not işlemleri`, onclick: (e) => noteMenu(n, e.currentTarget) }, icon("more", 16))),
        );
      })))));
  }

  function noteMenu(n, anchor) {
    openMenu(anchor, [
      { label: "Düzenle", icon: "pencil", onSelect: () => openNoteModal(n) },
      { label: "Rengi değiştir", icon: "palette", onSelect: () => colorMenu(n, anchor) },
      { divider: true },
      { heading: "Taşı" },
      ...NOTE_STATUSES.filter((s) => s !== n.status).map((s) => ({ label: s, icon: STATUS_ICON[s], onSelect: () => move(n.id, s, null) })),
      { divider: true },
      { label: "Notu sil", icon: "trash", danger: true, onSelect: () => remove(n) },
    ]);
  }

  function colorMenu(n, anchor) {
    openMenu(anchor, [{ heading: "Not rengi" }, ...NOTE_COLORS.map((c) => ({
      label: c.label, dot: `note-dot note-${c.value}`, onSelect: () => update(n, { color: c.value }),
    }))]);
  }

  async function update(n, data) {
    const r = await runAction(() => Api.notes.update(n.id, data), { success: "Not güncellendi." });
    if (r.ok) { Object.assign(n, r.data); render(); }
  }

  async function move(id, status, index) {
    const n = notes.find((x) => x.id === id);
    if (!n) return;
    const r = await runAction(() => Api.notes.move(id, status, index ?? undefined));
    if (r.ok) await load();
  }

  async function remove(n) {
    const { confirmed } = await confirmDialog({
      title: "Notu sil", message: `"${n.title}" notu silinecek.`, confirmLabel: "Notu sil", danger: true,
      onConfirm: () => Api.notes.remove(n.id), success: "Not silindi.",
    });
    if (confirmed) await load();
  }

  function openNoteModal(note, status = NOTE_STATUSES[0]) {
    const id = "note-form";
    const title = h("input", { id: `${id}-title`, class: "input", type: "text", autocomplete: "off", value: note?.title ?? "", placeholder: "Not başlığı" });
    const content = h("textarea", { id: `${id}-content`, class: "input", rows: "6", value: note?.content ?? "", placeholder: "Not içeriği…" });
    const color = createSwatchPicker({ colors: NOTE_COLORS, value: note?.color ?? "yellow", swatchClass: "note-swatch note", ariaLabel: "Not rengi" });
    const form = h("form", { id, class: "form-stack", novalidate: true },
      field({ label: "Başlık", control: title, name: "title", required: true }),
      field({ label: "İçerik", control: content, name: "content" }),
      field({ label: "Renk", control: color.el, name: "color" }));
    const errors = createFormErrors(form);
    const submit = h("button", { type: "submit", form: id, class: "btn btn-primary" }, note ? "Kaydet" : "Not ekle");
    const modal = openModal({ title: note ? "Notu düzenle" : "Yeni not", description: note ? null : `"${status}" sütununa eklenecek.`, size: "sm", body: form,
      footer: [h("button", { type: "button", class: "btn btn-secondary", onclick: () => modal.close() }, "Vazgeç"), submit], initialFocus: title });
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const data = { title: title.value.trim(), content: content.value.trim(), color: color.value };
      const errs = {};
      if (!data.title) errs.title = "Başlık boş olamaz.";
      else if (data.title.length > LIMITS.noteTitle) errs.title = `Başlık en fazla ${LIMITS.noteTitle} karakter olabilir.`;
      if (data.content.length > LIMITS.noteContent) errs.content = `İçerik en fazla ${LIMITS.noteContent} karakter olabilir.`;
      if (!errors.showAll(errs)) return;
      const r = await runAction(() => (note ? Api.notes.update(note.id, data) : Api.notes.create({ ...data, status })), {
        button: submit, errors, success: note ? "Not güncellendi." : "Not eklendi.",
      });
      if (r.ok) { modal.close(); await load(); }
    });
  }

  return { load };
}
