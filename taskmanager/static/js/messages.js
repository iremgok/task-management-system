// Mesajlarım: proje sohbet grupları (her proje için otomatik) ve kişiler arası birebir mesajlaşma.
// Mesajlar veritabanında saklanır; açık sohbet 3 sn'de bir, sohbet listesi 10 sn'de bir yoklanır
// (yalnızca yeni mesajlar çekilir: ?after=<son id>).
import { Api } from "./api.js";
import { LIMITS } from "./constants.js";
import { avatar, colorFor, formatDateTime, h, icon, initials, sortByName, trLower } from "./dom.js";
import { createSelect, openModal, runAction, toast } from "./ui.js";

const timeFmt = new Intl.DateTimeFormat("tr-TR", { hour: "2-digit", minute: "2-digit" });
const dayFmt = new Intl.DateTimeFormat("tr-TR", { weekday: "long", day: "numeric", month: "long" });
const toDate = (sql) => new Date(sql.replace(" ", "T") + "Z");

export function mountMessages(root, ctx) {
  let conversations = [];
  let activeId = null;
  let messages = [];
  let query = "";
  let timers = [];

  const listEl = h("div", { class: "conv-list", role: "list", id: "convList" });
  const threadEl = h("section", { class: "thread", "aria-live": "polite" });
  const search = h("input", { class: "input input-sm", type: "search", placeholder: "Sohbet ara", "aria-label": "Sohbet ara" });
  search.addEventListener("input", () => { query = trLower(search.value.trim()); renderList(); });

  root.replaceChildren(
    h("div", { class: "page-head" },
      h("div", {}, h("h1", { class: "page-title" }, "Mesajlarım"),
        h("p", { class: "page-sub" }, "Proje grupları ve birebir mesajlar")),
      h("div", { class: "page-actions" },
        h("button", { type: "button", class: "btn btn-primary", id: "newMessageBtn", onclick: newDirect }, icon("plus", 16), "Yeni mesaj")),
    ),
    h("div", { class: "messenger panel" },
      h("aside", { class: "conv-pane" }, h("div", { class: "conv-search input-icon" }, icon("search", 16), search), listEl),
      threadEl,
    ),
  );

  function title(c) { return c.kind === "project" ? c.project_name : c.partner_name; }
  function convAvatar(c, size = "md") {
    if (c.kind === "project") return h("span", { class: `avatar avatar-${size} avatar-square`, style: `--avatar:${colorFor(c.project_id + 3)}` }, initials(c.project_name).slice(0, 2));
    return avatar({ id: c.partner_id, name: c.partner_name, avatar_version: c.partner_avatar_version }, size);
  }

  async function loadConversations() {
    const data = await Api.messages.conversations();
    conversations = data.conversations;
    ctx.setUnread(data.unread_total);
    renderList();
  }

  function renderList() {
    const shown = conversations.filter((c) => !query || trLower(title(c)).includes(query));
    const section = (label, items) => (items.length ? [h("div", { class: "conv-section" }, label), ...items.map(convItem)] : []);
    const groups = shown.filter((c) => c.kind === "project");
    const dms = shown.filter((c) => c.kind === "dm");
    listEl.replaceChildren(...section("Proje grupları", groups), ...section("Birebir", dms));
    if (!shown.length) listEl.append(h("div", { class: "list-empty" }, query ? "Sonuç yok." : "Henüz sohbet yok."));
  }

  function convItem(c) {
    const preview = c.last_body
      ? `${c.last_sender_id === ctx.me().id ? "Siz" : c.kind === "project" ? c.last_sender_name.split(" ")[0] : ""}${c.last_sender_id === ctx.me().id || c.kind === "project" ? ": " : ""}${c.last_body}`
      : c.kind === "project" ? `${c.member_count} üye · henüz mesaj yok` : "Henüz mesaj yok";
    return h("button", {
      type: "button", role: "listitem", class: `conv-item${c.id === activeId ? " is-active" : ""}${c.unread ? " has-unread" : ""}`,
      "data-id": c.id, onclick: () => ctx.navigate(`#/messages/${c.id}`),
    },
    convAvatar(c),
    h("span", { class: "conv-text" },
      h("span", { class: "conv-title" }, title(c), c.kind === "dm" && !c.partner_active ? h("span", { class: "pill pill-muted" }, "Pasif") : null),
      h("span", { class: "conv-preview" }, preview)),
    h("span", { class: "conv-side" },
      c.last_at ? h("span", { class: "conv-time" }, formatDateTime(c.last_at)) : null,
      c.unread ? h("span", { class: "nav-badge" }, String(c.unread)) : null),
    );
  }

  function renderThreadShell(c) {
    const input = h("textarea", { class: "input composer-input", rows: "1", id: "messageInput", placeholder: "Mesaj yazın… (Enter: gönder, Shift+Enter: yeni satır)", "aria-label": "Mesaj", maxlength: String(LIMITS.message) });
    const send = h("button", { type: "submit", class: "btn btn-primary btn-icon", id: "sendMessageBtn", "aria-label": "Gönder" }, icon("send", 17));
    const form = h("form", { class: "composer", novalidate: true }, input, send);
    const autosize = () => { input.style.height = "auto"; input.style.height = `${Math.min(input.scrollHeight, 160)}px`; };
    input.addEventListener("input", autosize);
    input.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); } });
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const body = input.value.trim();
      if (!body) return;
      if (body.length > LIMITS.message) { toast(`Mesaj en fazla ${LIMITS.message} karakter olabilir.`, "error"); return; }
      const r = await runAction(() => Api.messages.send(c.id, body), { button: send });
      if (r.ok) {
        input.value = "";
        autosize();
        appendMessages([r.data]);
        loadConversations().catch(() => {});
        input.focus();
      }
    });
    threadEl.replaceChildren(
      h("header", { class: "thread-head" },
        h("button", { type: "button", class: "btn btn-ghost btn-icon btn-sm thread-back", "aria-label": "Sohbetlere dön", onclick: () => ctx.navigate("#/messages") }, icon("chevron-left", 18)),
        convAvatar(c, "sm"),
        h("div", { style: "min-width:0" },
          h("h2", { class: "thread-title" }, title(c)),
          h("p", { class: "muted-text" }, c.kind === "project" ? `Proje grubu · ${c.member_count} üye` : "Birebir mesaj"))),
      h("div", { class: "thread-messages", id: "threadMessages" }),
      form,
    );
    root.querySelector(".messenger").classList.add("has-thread");
    input.focus();
  }

  function messageEl(m, prev) {
    const mine = m.sender_id === ctx.me().id;
    const d = toDate(m.created_at);
    const pd = prev ? toDate(prev.created_at) : null;
    const newDay = !pd || pd.toDateString() !== d.toDateString();
    const grouped = !newDay && prev.sender_id === m.sender_id && d - pd < 5 * 60000;
    return [
      newDay ? h("div", { class: "day-sep" }, h("span", {}, dayFmt.format(d))) : null,
      h("div", { class: `msg${mine ? " is-mine" : ""}${grouped ? " is-grouped" : ""}`, "data-id": m.id },
        !mine && !grouped ? avatar({ id: m.sender_id, name: m.sender_name, avatar_version: m.sender_avatar_version }, "sm") : h("span", { class: "msg-spacer" }),
        h("div", { class: "msg-bubble" },
          !mine && !grouped ? h("span", { class: "msg-sender" }, m.sender_name) : null,
          h("p", { class: "msg-body" }, m.body),
          h("time", { class: "msg-time", datetime: d.toISOString() }, timeFmt.format(d)))),
    ];
  }

  function renderMessages() {
    const box = threadEl.querySelector("#threadMessages");
    if (!box) return;
    box.replaceChildren(...(messages.length ? messages.flatMap((m, i) => messageEl(m, messages[i - 1]))
      : [h("div", { class: "thread-empty" }, icon("message", 22), h("p", {}, "Henüz mesaj yok. İlk mesajı siz yazın."))]));
    box.scrollTop = box.scrollHeight;
  }

  function appendMessages(items) {
    const known = new Set(messages.map((m) => m.id));
    const fresh = items.filter((m) => !known.has(m.id));
    if (!fresh.length) return;
    const box = threadEl.querySelector("#threadMessages");
    const atBottom = box && box.scrollHeight - box.scrollTop - box.clientHeight < 80;
    messages.push(...fresh);
    if (!box || messages.length === fresh.length) { renderMessages(); return; }
    box.querySelector(".thread-empty")?.remove();
    fresh.forEach((m) => box.append(...messageEl(m, messages[messages.indexOf(m) - 1]).filter(Boolean)));
    if (atBottom || fresh.some((m) => m.sender_id === ctx.me().id)) box.scrollTop = box.scrollHeight;
  }

  async function poll() {
    if (document.hidden || !activeId) return;
    const last = messages[messages.length - 1]?.id || 0;
    try {
      const items = await Api.messages.list(activeId, { after: last || undefined });
      if (last) appendMessages(items);
      else if (items.length) { messages = items; renderMessages(); }
    } catch { /* geçici hata */ }
  }

  function stop() { timers.forEach(clearInterval); timers = []; }

  async function open(conversationId) {
    stop();
    activeId = conversationId;
    messages = [];
    try {
      await loadConversations();
    } catch (err) { toast(err.message, "error"); return; }
    const c = conversations.find((x) => x.id === activeId);
    if (!c) {
      activeId = null;
      root.querySelector(".messenger").classList.remove("has-thread");
      threadEl.replaceChildren(h("div", { class: "thread-placeholder" }, icon("message", 28),
        h("p", {}, conversationId ? "Sohbet bulunamadı." : "Bir sohbet seçin veya yeni mesaj başlatın.")));
      renderList();
    } else {
      renderThreadShell(c);
      try {
        messages = await Api.messages.list(c.id);
      } catch (err) { toast(err.message, "error"); }
      renderMessages();
      loadConversations().catch(() => {});
      timers.push(setInterval(poll, 3000));
    }
    timers.push(setInterval(() => { if (!document.hidden) loadConversations().catch(() => {}); }, 10000));
  }

  function newDirect() {
    const people = sortByName(ctx.people().filter((p) => p.id !== ctx.me().id));
    const sel = createSelect({ id: "dmPerson", ariaLabel: "Kişi", placeholder: "Kişi seçin", options: people.map((p) => ({ value: p.id, label: p.name, avatar: p })) });
    const go = h("button", { type: "button", class: "btn btn-primary", id: "dmStart" }, icon("message", 15), "Sohbeti aç");
    const modal = openModal({ title: "Yeni mesaj", size: "sm", body: h("div", { class: "form-stack" }, sel.el),
      footer: [h("button", { type: "button", class: "btn btn-secondary", onclick: () => modal.close() }, "Vazgeç"), go], initialFocus: sel.trigger });
    go.addEventListener("click", async () => {
      if (!sel.value) { sel.setInvalid(true); return; }
      const r = await runAction(() => Api.messages.direct(Number(sel.value)), { button: go });
      if (r.ok) { modal.close(); ctx.navigate(`#/messages/${r.data.id}`); }
    });
  }

  return { open, stop };
}
