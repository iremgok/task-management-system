// Takvim: aylık görünüm + seçili günün ajandası. Toplantı/etkinlik oluşturma, proje üyelerini davet
// etme, davete yanıt verme. Veriler veritabanında saklanır; davetlilere e-posta gönderilir.
import { Api } from "./api.js";
import { EVENT_KINDS, LIMITS } from "./constants.js";
import { avatar, dateFormat, formatTime, h, icon, isoDate, parseLocalDateTime, sortByName, storage, todayISO } from "./dom.js";
import { createFormErrors, field } from "./forms.js";
import { specialDaysOn } from "./holidays.js";
import { openNoteEditor } from "./notes.js";
import { confirmDialog, createMultiSelect, createSelect, openModal, runAction, toast } from "./ui.js";

const WEEKDAYS = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"];
const RESPONSE_LABEL = { "Bekliyor": "Yanıt bekleniyor", "Katılıyor": "Katılıyor", "Katılmıyor": "Katılmıyor" };
const dayFmt = { format: (d) => dateFormat({ weekday: "long", day: "numeric", month: "long" }).format(d) };
const ZOOM_LEVELS = 4; // 0: küçük … 3: çok büyük

export function mountCalendar(root, ctx) {
  const now = new Date();
  let month = new Date(now.getFullYear(), now.getMonth(), 1);
  let selected = todayISO();
  let events = [];
  let notes = [];
  let zoom = Math.min(ZOOM_LEVELS - 1, Math.max(0, Number(storage.get("calendarZoom") ?? 1)));

  const title = h("h2", { class: "cal-month", id: "calMonth", "aria-live": "polite" });
  const grid = h("div", { class: "cal-grid", role: "grid", "aria-labelledby": "calMonth" });
  const agenda = h("aside", { class: "cal-agenda panel", "aria-label": "Seçili günün etkinlikleri" });

  root.replaceChildren(
    h("div", { class: "page-head" },
      h("div", {}, h("h1", { class: "page-title" }, "Takvim"),
        h("p", { class: "page-sub" }, "Toplantılarınız ve davet edildiğiniz etkinlikler")),
      h("div", { class: "page-actions" },
        h("button", { type: "button", class: "btn btn-secondary", id: "newCalendarNoteBtn", onclick: () => addNote(selected) }, icon("sticky-note", 16), "Takvime not ekle"),
        h("button", { type: "button", class: "btn btn-primary", id: "newEventBtn", onclick: () => openEventModal(null, selected) }, icon("plus", 16), "Yeni toplantı")),
    ),
    h("div", { class: "cal-layout" },
      h("section", { class: "panel cal-main" },
        h("div", { class: "cal-toolbar" },
          h("button", { type: "button", class: "btn btn-ghost btn-icon btn-sm", "aria-label": "Önceki ay", id: "calPrev", onclick: () => shift(-1) }, icon("chevron-left", 18)),
          title,
          h("button", { type: "button", class: "btn btn-ghost btn-icon btn-sm", "aria-label": "Sonraki ay", id: "calNext", onclick: () => shift(1) }, icon("chevron-right", 18)),
          h("div", { class: "cal-zoom", role: "group", "aria-label": "Takvim boyutu" },
            h("button", { type: "button", class: "btn btn-ghost btn-icon btn-sm", id: "calZoomOut", "aria-label": "Küçült", "data-tooltip": "Küçült", onclick: () => setZoom(zoom - 1) }, icon("zoom-out", 17)),
            h("button", { type: "button", class: "btn btn-ghost btn-icon btn-sm", id: "calZoomIn", "aria-label": "Büyüt", "data-tooltip": "Büyüt", onclick: () => setZoom(zoom + 1) }, icon("zoom-in", 17))),
          h("button", { type: "button", class: "btn btn-secondary btn-sm", onclick: goToday }, "Bugün"),
        ),
        h("div", { class: "cal-weekdays", "aria-hidden": "true" }, WEEKDAYS.map((d) => h("span", {}, d))),
        grid,
      ),
      agenda,
    ),
  );

  function range() {
    const start = new Date(month);
    start.setDate(1 - ((start.getDay() + 6) % 7)); // Pazartesi başlangıç
    const end = new Date(start);
    end.setDate(start.getDate() + 42);
    return { start, end };
  }

  function setZoom(level) {
    zoom = Math.min(ZOOM_LEVELS - 1, Math.max(0, level));
    storage.set("calendarZoom", zoom);
    applyZoom();
  }
  function applyZoom() {
    const main = root.querySelector(".cal-layout");
    for (let i = 0; i < ZOOM_LEVELS; i += 1) main.classList.toggle(`cal-zoom-${i}`, i === zoom);
    root.querySelector("#calZoomOut").disabled = zoom === 0;
    root.querySelector("#calZoomIn").disabled = zoom === ZOOM_LEVELS - 1;
  }
  applyZoom();

  async function load() {
    const { start, end } = range();
    try {
      [events, notes] = await Promise.all([Api.events.list(isoDate(start), isoDate(end)), Api.notes.list()]);
      notes = notes.filter((n) => n.note_date);
    } catch (err) {
      toast(err.message, "error");
      events = [];
      notes = [];
    }
    render();
  }

  function addNote(dateIso) {
    openNoteEditor({ date: dateIso, onSaved: (n) => { if (n?.note_date) selected = n.note_date; load(); } });
  }

  function shift(n) { month = new Date(month.getFullYear(), month.getMonth() + n, 1); load(); }
  function goToday() { const d = new Date(); month = new Date(d.getFullYear(), d.getMonth(), 1); selected = todayISO(); load(); }

  const eventsOn = (iso) => events.filter((e) => e.start_at.slice(0, 10) <= iso && e.end_at.slice(0, 10) >= iso && !(e.end_at.slice(0, 10) === iso && e.end_at.slice(11) === "00:00" && e.start_at.slice(0, 10) !== iso));

  function render() {
    title.textContent = dateFormat({ month: "long", year: "numeric" }).format(month);
    const { start } = range();
    const todayIso = todayISO();
    const cells = [];
    for (let i = 0; i < 42; i += 1) {
      const d = new Date(start);
      d.setDate(start.getDate() + i);
      const iso = isoDate(d);
      const list = eventsOn(iso);
      const dayNotes = notes.filter((n) => n.note_date === iso);
      const special = specialDaysOn(iso);
      cells.push(h("div", {
        role: "gridcell", tabindex: iso === selected ? "0" : "-1", "data-date": iso,
        class: `cal-cell${d.getMonth() !== month.getMonth() ? " is-outside" : ""}${iso === todayIso ? " is-today" : ""}${iso === selected ? " is-selected" : ""}`,
        "aria-label": `${dayFmt.format(d)}, ${list.length} etkinlik${special.length ? `, ${special.map((s) => s.name).join(", ")}` : ""}`,
        "aria-selected": String(iso === selected),
        onclick: () => select(iso), ondblclick: () => openEventModal(null, iso),
        onkeydown: (e) => keyNav(e, d),
      },
      h("div", { class: "cal-cell-head" },
        h("span", { class: "cal-day" }, String(d.getDate())),
        special.length ? h("span", { class: "cal-special" }, special.map((s) =>
          h("span", { class: `special-badge special-${s.kind}`, title: `${s.name} · ${s.label}`, "data-tooltip": s.name }, icon(s.icon, 12)))) : null),
      special.length && zoom >= 2 ? h("span", { class: "cal-special-name" }, special[0].name) : null,
      h("div", { class: "cal-events" },
        list.slice(0, 3).map((e) => h("span", { class: `cal-chip kind-${e.kind === "Toplantı" ? "meeting" : "event"}${e.my_response === "Bekliyor" ? " is-pending" : ""}`, title: `${formatTime(e.start_at)} ${e.title}` },
          h("span", { class: "cal-chip-time" }, formatTime(e.start_at)), e.title)),
        dayNotes.slice(0, 2).map((n) => h("span", { class: `cal-chip kind-note note-${n.color}`, title: `Not: ${n.title}` }, icon("sticky-note", 11), n.title)),
        list.length + dayNotes.length > 5 || list.length > 3 ? h("span", { class: "cal-more" }, `+${Math.max(0, list.length - 3) + Math.max(0, dayNotes.length - 2)} daha`) : null),
      ));
    }
    grid.replaceChildren(...cells);
    renderAgenda();
  }

  function keyNav(e, d) {
    const delta = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[e.key];
    if (e.key === "Enter") { openEventModal(null, isoDate(d)); return; }
    if (!delta) return;
    e.preventDefault();
    const n = new Date(d);
    n.setDate(d.getDate() + delta);
    selected = isoDate(n);
    if (n.getMonth() !== month.getMonth()) { month = new Date(n.getFullYear(), n.getMonth(), 1); load().then(() => grid.querySelector(".is-selected")?.focus()); }
    else { render(); grid.querySelector(".is-selected")?.focus(); }
  }

  function select(iso) { selected = iso; render(); }

  function renderAgenda() {
    const list = eventsOn(selected);
    const dayNotes = notes.filter((n) => n.note_date === selected);
    const special = specialDaysOn(selected);
    agenda.replaceChildren(
      h("div", { class: "panel-head" },
        h("div", { class: "panel-title" }, icon("calendar", 17), h("h2", { id: "agendaTitle" }, dayFmt.format(parseLocalDateTime(`${selected}T00:00`)))),
        h("button", { type: "button", class: "btn btn-ghost btn-icon btn-sm", "aria-label": "Bu güne toplantı ekle", "data-tooltip": "Bu güne ekle",
          onclick: () => openEventModal(null, selected) }, icon("plus", 17))),
      h("div", { class: "panel-body agenda-list" },
        special.map((s) => h("div", { class: `agenda-special special-${s.kind}` }, h("span", { class: `special-badge special-${s.kind}` }, icon(s.icon, 13)),
          h("div", {}, h("strong", {}, s.name), h("span", { class: "muted-text" }, s.label)))),
        list.map(eventCard),
        dayNotes.map((n) => h("article", { class: `agenda-note note-${n.color}`, "data-id": n.id },
          h("div", { class: "agenda-note-head" }, icon("sticky-note", 14), h("strong", {}, n.title),
            h("button", { type: "button", class: "btn btn-ghost btn-xs", "aria-label": `${n.title} notunu düzenle`,
              onclick: () => openNoteEditor({ note: n, onSaved: () => load() }) }, icon("pencil", 14))),
          n.content ? h("p", {}, n.content) : null)),
        !list.length && !dayNotes.length ? h("div", { class: "agenda-empty" }, h("p", {}, "Bu gün için planlanmış bir şey yok."),
          h("div", { class: "agenda-empty-actions" },
            h("button", { type: "button", class: "btn btn-secondary btn-sm", onclick: () => openEventModal(null, selected) }, icon("plus", 15), "Toplantı planla"),
            h("button", { type: "button", class: "btn btn-secondary btn-sm", onclick: () => addNote(selected) }, icon("sticky-note", 15), "Not ekle"))) : null),
    );
  }

  function eventCard(e) {
    const respond = async (response) => {
      const r = await runAction(() => Api.events.respond(e.id, response), { success: `Yanıtınız: ${response}` });
      if (r.ok) load();
    };
    return h("article", { class: `agenda-item kind-${e.kind === "Toplantı" ? "meeting" : "event"}`, "data-id": e.id },
      h("div", { class: "agenda-time" }, `${formatTime(e.start_at)} – ${formatTime(e.end_at)}`),
      h("div", { class: "agenda-main" },
        h("h3", {}, e.title),
        h("div", { class: "agenda-meta" },
          h("span", { class: "pill pill-muted" }, e.kind),
          e.project_name ? h("span", { class: "agenda-project" }, icon("folder", 13), e.project_name) : null,
          e.location ? h("span", { class: "agenda-loc" }, icon("map-pin", 13), e.location) : null),
        e.description ? h("p", { class: "agenda-desc" }, e.description) : null,
        h("div", { class: "agenda-people" },
          h("span", { class: "tp-person", title: "Düzenleyen" }, avatar({ id: e.created_by, name: e.created_by_name, avatar_version: e.created_by_avatar_version }, "xs"), e.created_by_name),
          e.attendees.map((a) => h("span", { class: `attendee resp-${a.response === "Katılıyor" ? "yes" : a.response === "Katılmıyor" ? "no" : "wait"}`, title: `${a.name}: ${RESPONSE_LABEL[a.response]}` }, avatar(a, "xs")))),
        e.my_response ? h("div", { class: "agenda-rsvp" },
          h("span", { class: "muted-text" }, `Davet yanıtınız: ${RESPONSE_LABEL[e.my_response]}`),
          h("button", { type: "button", class: `btn btn-sm ${e.my_response === "Katılıyor" ? "btn-primary" : "btn-secondary"}`, onclick: () => respond("Katılıyor") }, icon("check", 14), "Katılıyorum"),
          h("button", { type: "button", class: "btn btn-sm btn-secondary", onclick: () => respond("Katılmıyor") }, "Katılamıyorum")) : null,
        e.can_edit ? h("div", { class: "agenda-actions" },
          h("button", { type: "button", class: "btn btn-ghost btn-sm", onclick: () => openEventModal(e) }, icon("pencil", 14), "Düzenle"),
          h("button", { type: "button", class: "btn btn-ghost btn-sm btn-danger-text", onclick: () => removeEvent(e) }, icon("trash", 14), "Sil")) : null,
      ));
  }

  async function removeEvent(e) {
    const { confirmed } = await confirmDialog({ title: "Toplantıyı sil", message: `"${e.title}" takvimden silinecek.`,
      details: ["Davetlilerin takviminden de kaldırılır."], confirmLabel: "Sil", danger: true,
      onConfirm: () => Api.events.remove(e.id), success: "Silindi." });
    if (confirmed) load();
  }

  function openEventModal(event, dateIso = selected) {
    const id = "event-form";
    const me = ctx.me();
    const titleIn = h("input", { id: `${id}-title`, class: "input", type: "text", autocomplete: "off", value: event?.title ?? "", placeholder: "Örn. Sprint planlama" });
    const kind = createSelect({ id: `${id}-kind`, ariaLabel: "Tür", value: event?.kind ?? "Toplantı", options: EVENT_KINDS.map((k) => ({ value: k, label: k, icon: k === "Toplantı" ? "users" : "calendar" })) });
    const date = h("input", { id: `${id}-date`, class: "input", type: "date", value: event ? event.start_at.slice(0, 10) : dateIso });
    const start = h("input", { id: `${id}-start`, class: "input", type: "time", value: event ? formatTime(event.start_at) : "10:00", step: "300" });
    const end = h("input", { id: `${id}-end`, class: "input", type: "time", value: event ? formatTime(event.end_at) : "11:00", step: "300" });
    const project = createSelect({ id: `${id}-project`, ariaLabel: "Proje", value: event?.project_id ?? "",
      options: [{ value: "", label: "Projesiz (herhangi bir kişi)", icon: "user" }, ...ctx.projects().map((p) => ({ value: p.id, label: p.name, icon: "folder" }))] });
    const attendees = createMultiSelect({ id: `${id}-attendees`, ariaLabel: "Davetliler", placeholder: "Davet edilecek kişileri seçin" });
    const location = h("input", { id: `${id}-loc`, class: "input", type: "text", value: event?.location ?? "", placeholder: "Toplantı odası veya bağlantı" });
    const desc = h("textarea", { id: `${id}-desc`, class: "input", rows: "3", value: event?.description ?? "", placeholder: "Gündem…" });

    const attendeeHint = h("span", {});
    async function loadCandidates(keep) {
      const pid = project.value ? Number(project.value) : null;
      let people = ctx.people();
      attendeeHint.textContent = pid ? "Yalnızca seçili projenin üyeleri davet edilebilir." : "Sistemdeki herhangi bir kişiyi davet edebilirsiniz.";
      if (pid) {
        try { people = await ctx.membersOf(pid); } catch (err) { toast(err.message, "error"); people = []; }
      }
      attendees.setOptions(sortByName(people).filter((p) => p.id !== me.id).map((p) => ({ value: p.id, label: p.name, avatar: p })));
      if (keep) attendees.setValues(keep);
    }
    project.el.addEventListener("change", () => loadCandidates(attendees.values));
    loadCandidates(event ? event.attendees.map((a) => a.id) : []);

    const form = h("form", { id, class: "form-grid", novalidate: true },
      field({ label: "Başlık", control: titleIn, name: "title", required: true, span: 4 }),
      field({ label: "Tür", control: kind.el, forId: kind.trigger.id, name: "kind" }),
      field({ label: "Tarih", control: date, name: "date", required: true }),
      field({ label: "Başlangıç", control: start, name: "start_at", required: true }),
      field({ label: "Bitiş", control: end, name: "end_at", required: true }),
      field({ label: "Proje", control: project.el, forId: project.trigger.id, name: "project_id", span: 2 }),
      field({ label: "Davetliler", control: attendees.el, forId: attendees.trigger.id, name: "attendee_ids", span: 2, hint: attendeeHint }),
      field({ label: "Yer / bağlantı", control: location, name: "location", span: 4 }),
      field({ label: "Açıklama", control: desc, name: "description", span: 4 }),
    );
    const errors = createFormErrors(form);
    const submit = h("button", { type: "submit", form: id, class: "btn btn-primary" }, event ? "Kaydet" : "Toplantı oluştur");
    const modal = openModal({ title: event ? "Toplantıyı düzenle" : "Yeni toplantı / etkinlik",
      description: "Davetlilere e-posta ile bildirim gönderilir.", size: "lg", body: form,
      footer: [h("button", { type: "button", class: "btn btn-secondary", onclick: () => modal.close() }, "Vazgeç"), submit], initialFocus: titleIn });

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const data = {
        title: titleIn.value.trim(), kind: kind.value, location: location.value.trim(), description: desc.value.trim(),
        start_at: `${date.value}T${start.value}`, end_at: `${date.value}T${end.value}`,
        project_id: project.value ? Number(project.value) : null, attendee_ids: attendees.values,
      };
      const errs = {};
      if (!data.title) errs.title = "Başlık boş olamaz.";
      else if (data.title.length > LIMITS.eventTitle) errs.title = `Başlık en fazla ${LIMITS.eventTitle} karakter olabilir.`;
      if (!date.value) errs.date = "Tarih seçin.";
      if (!start.value) errs.start_at = "Başlangıç saati seçin.";
      if (!end.value) errs.end_at = "Bitiş saati seçin.";
      else if (start.value && end.value <= start.value) errs.end_at = "Bitiş, başlangıçtan sonra olmalı.";
      if (data.location.length > LIMITS.eventLocation) errs.location = `En fazla ${LIMITS.eventLocation} karakter.`;
      if (data.description.length > LIMITS.eventDescription) errs.description = `En fazla ${LIMITS.eventDescription} karakter.`;
      if (!errors.showAll(errs)) return;
      const r = await runAction(() => (event ? Api.events.update(event.id, data) : Api.events.create(data)), {
        button: submit, errors,
        success: (ev) => (ev.attendees.length ? `"${ev.title}" kaydedildi, ${ev.attendees.length} kişi davet edildi.` : `"${ev.title}" kaydedildi.`),
      });
      if (r.ok) {
        modal.close();
        selected = date.value;
        const d = parseLocalDateTime(`${date.value}T00:00`);
        month = new Date(d.getFullYear(), d.getMonth(), 1);
        load();
      }
    });
  }

  return { load };
}
