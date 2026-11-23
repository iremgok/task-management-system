// Kanban panosu: dinamik sütunlar (bucket), sade görev kartları, detay popup'ı ve sürükle-bırak.
//
// * Sütunlar sunucudan gelir: 3 varsayılan sütun (Yapılacak / Devam Ediyor / Tamamlandı) + projeye özel
//   sütunlar. Her sütunun rengi ayarlanabilir; göz ikonu sütunu kullanıcının görünümünde daraltır.
// * Kart yalnızca başlık, #numara, etiket ve atanan kişinin avatarını gösterir. Diğer tüm ayrıntılar
//   kartın üzerine gelince (veya klavye odağında) açılan popup'tadır; tıklayınca düzenleme açılır.
// * Sürükle-bırak dnd.js ile (fare, kalem ve dokunmatik). Klavye alternatifi: ⋯ menüsü.
import { DONE, PRIORITY_KEY, tagLabel } from "./constants.js";
import { enableDragAndDrop } from "./dnd.js";
import { avatar, dueInfo, formatDate, h, icon } from "./dom.js";
import { attachPopover } from "./ui.js";

function assigneeOf(task) {
  return task.assigned_person_id
    ? { id: task.assigned_person_id, name: task.assigned_person_name || "?", avatar_version: task.assigned_avatar_version }
    : null;
}

/** Kartın üzerine gelince açılan detay içeriği. */
export function taskPreview(task, today, columnName) {
  const done = task.status === DONE;
  const due = dueInfo(task.due_date, today, done);
  const assignee = assigneeOf(task);
  const row = (label, value) => h("div", { class: "tp-row" }, h("span", { class: "tp-label" }, label), h("span", { class: "tp-value" }, value));
  const pct = task.subtask_total ? Math.round((task.subtask_done / task.subtask_total) * 100) : 0;
  return [
    h("div", { class: "tp-head" },
      h("span", { class: "card-id" }, `#${task.task_number}`),
      h("span", { class: `tag tag-${task.tag.toLowerCase()}` }, tagLabel(task.tag, task.custom_tag)),
      h("span", { class: "tp-status" }, columnName || task.status),
    ),
    h("p", { class: "tp-title" }, task.title),
    task.description ? h("p", { class: "tp-desc" }, task.description) : null,
    h("div", { class: "tp-grid" },
      row("Atanan", assignee ? h("span", { class: "tp-person" }, avatar(assignee, "xs"), assignee.name) : h("span", { class: "muted-text" }, "Atanmamış")),
      row("Yürütücü", task.lead_person_id ? h("span", { class: "tp-person" }, icon("star", 12), task.lead_person_name) : h("span", { class: "muted-text" }, "Belirtilmemiş")),
      row("Son teslim", due ? h("span", { class: `chip chip-due-${due.tone}`, title: due.title }, icon(due.tone === "overdue" ? "alert" : "calendar", 12), due.tone === "normal" || due.tone === "muted" ? formatDate(task.due_date, { long: true }) : due.title) : h("span", { class: "muted-text" }, "Yok")),
      row("Puan", h("span", { class: "chip" }, icon("zap", 12), `${task.effort_points} puan`)),
      row("Önem", h("span", { class: `chip chip-prio-${PRIORITY_KEY[task.priority]}` }, icon("flag", 12), task.priority)),
      task.subtask_total
        ? row("Alt görevler", h("span", { class: "tp-sub" }, h("span", { class: "bar" }, h("span", { style: `width:${pct}%` })), `${task.subtask_done}/${task.subtask_total}`))
        : null,
    ),
    task.note ? h("div", { class: "tp-note" }, icon("note", 13), h("span", {}, task.note)) : null,
    h("div", { class: "tp-foot" }, "Düzenlemek için karta tıklayın"),
  ];
}

function taskCard(task, today, flashId) {
  const done = task.status === DONE;
  const due = dueInfo(task.due_date, today, done);
  const assignee = assigneeOf(task);
  return h("article", {
    class: `task-card${done ? " is-done" : ""}${task.id === flashId ? " is-flash" : ""}${due && !done ? ` due-${due.tone}` : ""}`,
    tabindex: "0",
    "data-id": task.id,
    "data-number": task.task_number,
    "data-status": task.status,
    "aria-label": `#${task.task_number} ${task.title}, ${task.status}`,
  },
    h("div", { class: "card-main" },
      h("div", { class: "card-top" },
        h("span", { class: "card-id", title: "Görev numarası" }, `#${task.task_number}`),
        h("span", { class: `tag tag-${task.tag.toLowerCase()}` }, tagLabel(task.tag, task.custom_tag)),
      ),
      h("p", { class: "card-title" }, task.title),
    ),
    h("div", { class: "card-side" },
      avatar(assignee, "sm", { title: assignee ? `Atanan: ${assignee.name}` : "Atanmamış" }),
      h("button", {
        type: "button", class: "btn btn-ghost btn-xs card-menu", "data-action": "menu",
        "aria-label": `#${task.task_number} işlemleri`, "aria-haspopup": "menu", "aria-expanded": "false",
      }, icon("more", 16)),
    ),
  );
}

function column(col, tasks, today, { filtered, flashId, canManage }) {
  const points = tasks.reduce((sum, t) => sum + t.effort_points, 0);
  const collapsed = Boolean(col.collapsed);
  const statusKey = { "Yapılacak": "todo", "Devam Ediyor": "doing", "Tamamlandı": "done" }[col.status];
  return h("section", {
    class: `board-column column-${statusKey}${collapsed ? " is-collapsed" : ""}${col.is_default ? " is-default" : ""}`,
    "data-column-id": col.id, "data-status": col.status, style: `--col-bg:${col.color}`,
    "aria-label": `${col.name} (${tasks.length} görev)`,
  },
    h("header", { class: "column-head" },
      h("button", {
        type: "button", class: "column-eye", "data-action": "collapse", "data-column-id": col.id,
        "aria-pressed": String(collapsed), "aria-label": collapsed ? `${col.name} sütununu göster` : `${col.name} sütununu gizle`,
        "data-tooltip": collapsed ? "Sütunu göster" : "Sütunu gizle",
      }, icon(collapsed ? "eye-off" : "eye", 16)),
      h("h3", { class: "column-title", title: col.is_default ? col.name : `${col.name} · durum: ${col.status}` }, col.name),
      h("span", { class: "count-badge" }, String(tasks.length)),
      collapsed ? null : h("span", { class: "column-points", title: "Sütundaki toplam puan" }, `${points} puan`),
      canManage && !collapsed ? h("button", {
        type: "button", class: "btn btn-ghost btn-xs column-menu", "data-action": "column-menu", "data-column-id": col.id,
        "aria-label": `${col.name} sütun ayarları`, "aria-haspopup": "menu", "aria-expanded": "false",
      }, icon("more", 16)) : null,
    ),
    h("div", { class: "column-cards" },
      tasks.length
        ? tasks.map((t) => taskCard(t, today, flashId))
        : h("div", { class: "column-empty" },
          icon(filtered ? "search" : "move", 18),
          filtered ? "Filtreye uyan görev yok" : "Görev yok — kartları buraya sürükleyin"),
    ),
  );
}

/**
 * @param handlers.onOpen(task)                 karta tıklama / Enter
 * @param handlers.onMenu(task, anchor)         kart ⋯ butonu
 * @param handlers.onDrop(taskId, columnId)     sürükle-bırak
 * @param handlers.onToggleColumn(column)       göz ikonu
 * @param handlers.onColumnMenu(column, anchor) sütun ⋯ butonu
 * @param handlers.onAddColumn()                "Sütun ekle"
 */
export function createBoard(root, { onOpen, onMenu, onDrop, onToggleColumn, onColumnMenu, onAddColumn }) {
  let tasksById = new Map();
  let columnsById = new Map();
  let ctx = { today: null };

  function render(columns, tasks, { today, filtered = false, flashId = null, canManage = false }) {
    ctx = { today };
    tasksById = new Map(tasks.map((t) => [t.id, t]));
    columnsById = new Map(columns.map((c) => [c.id, c]));
    const fallback = (status) => columns.find((c) => c.is_default && c.status === status)?.id;
    const byColumn = (c) => tasks.filter((t) => (columnsById.has(t.column_id) ? t.column_id : fallback(t.status)) === c.id);
    root.replaceChildren(
      ...columns.map((c) => column(c, byColumn(c), today, { filtered, flashId, canManage })),
      canManage ? h("button", { type: "button", class: "column-add", id: "addColumnBtn", onclick: onAddColumn },
        icon("plus", 18), h("span", {}, "Sütun ekle")) : null,
    );
    root.querySelectorAll(".task-card").forEach((card) => {
      const task = tasksById.get(Number(card.dataset.id));
      const col = card.closest(".board-column");
      const colName = columnsById.get(Number(col.dataset.columnId))?.name;
      attachPopover(card, () => taskPreview(task, ctx.today, colName), { click: false, className: "task-preview", delay: 450 });
    });
  }

  root.addEventListener("click", (e) => {
    const action = e.target.closest("[data-action]");
    if (action?.dataset.action === "collapse") {
      onToggleColumn(columnsById.get(Number(action.dataset.columnId)));
      return;
    }
    if (action?.dataset.action === "column-menu") {
      onColumnMenu(columnsById.get(Number(action.dataset.columnId)), action);
      return;
    }
    const card = e.target.closest(".task-card");
    if (!card) return;
    const task = tasksById.get(Number(card.dataset.id));
    if (!task) return;
    if (action?.dataset.action === "menu") onMenu(task, action);
    else onOpen(task);
  });
  root.addEventListener("keydown", (e) => {
    const card = e.target.closest?.(".task-card");
    if (!card || e.target !== card) return;
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      onOpen(tasksById.get(Number(card.dataset.id)));
    }
  });

  enableDragAndDrop(root, {
    item: ".task-card",
    zone: ".board-column",
    list: ".task-card",
    scroller: root,
    onDrop: (cardEl, zoneEl) => {
      const columnId = Number(zoneEl.dataset.columnId);
      const task = tasksById.get(Number(cardEl.dataset.id));
      if (task && task.column_id !== columnId) onDrop(task.id, columnId);
    },
  });

  return { render, setLoading: (b) => root.classList.toggle("is-loading", b) };
}
