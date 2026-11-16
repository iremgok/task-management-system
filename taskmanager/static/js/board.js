// Kanban panosu: sütunlar, görev kartları ve sürükle-bırak.
//
// Sürükle-bırak Pointer Events ile yazılmıştır; böylece fare, kalem ve dokunmatik ekranlarda
// aynı kod çalışır:
//   * Fare: kartı tutup 4px'ten fazla sürükleyince taşıma başlar.
//   * Dokunmatik: karta ~0.3 sn basılı tutunca kart "kalkar", ardından sürüklenir.
//     Basılı tutmadan kaydırma yapılırsa sayfa normal şekilde kayar.
//   * Ekran kenarına yaklaşınca sayfa otomatik kayar (mobilde alt alta dizilmiş sütunlar için).
// Klavye/erişilebilirlik alternatifi: kart üzerindeki ⋯ menüsünden "Durumu değiştir".
import { DONE, PRIORITY_KEY, STATUSES, STATUS_META } from "./constants.js";
import { avatar, dueInfo, h, icon } from "./dom.js";

function taskCard(task, today, flashId) {
  const done = task.status === DONE;
  const due = dueInfo(task.due_date, today, done);
  const prioKey = PRIORITY_KEY[task.priority];
  const assignee = task.assigned_person_id
    ? { id: task.assigned_person_id, name: task.assigned_person_name || "?", avatar_version: task.assigned_avatar_version }
    : null;

  return h("article", {
    class: `task-card${done ? " is-done" : ""}${task.id === flashId ? " is-flash" : ""}`,
    tabindex: "0",
    "data-id": task.id,
    "data-number": task.task_number,
    "data-status": task.status,
    "aria-label": `#${task.task_number} ${task.title}, ${task.status}`,
  },
    h("div", { class: "card-top" },
      h("span", { class: "card-id", title: "Görev numarası" }, `#${task.task_number}`),
      h("span", { class: `tag tag-${task.tag.toLowerCase()}` }, task.tag),
      h("button", {
        type: "button", class: "btn btn-ghost btn-xs card-menu", "data-action": "menu",
        "aria-label": `#${task.task_number} işlemleri`, "aria-haspopup": "menu", "aria-expanded": "false",
      }, icon("more", 16)),
    ),
    h("p", { class: "card-title" }, task.title),
    task.description ? h("p", { class: "card-desc" }, task.description) : null,
    task.lead_person_id
      ? h("div", { class: "card-lead", title: "Proje yürütücüsü" }, icon("star", 12), h("span", {}, "Yürütücü:"), h("strong", {}, task.lead_person_name))
      : null,
    h("div", { class: "card-meta" },
      due ? h("span", { class: `chip chip-due-${due.tone}`, title: due.title }, icon(due.tone === "overdue" ? "alert" : "calendar", 12), due.label) : null,
      h("span", { class: "chip", title: `${task.effort_points} iş yükü puanı` }, icon("zap", 12), String(task.effort_points)),
      h("span", { class: `chip chip-prio-${prioKey}`, title: `Önem: ${task.priority}` }, icon("flag", 12), task.priority),
      h("span", { class: "card-foot-right" },
        task.note ? h("span", { class: "card-note", title: `Not: ${task.note}` }, icon("note", 14)) : null,
        avatar(assignee, "sm", { title: assignee ? `Atanan: ${assignee.name}` : "Atanmamış" }),
      ),
    ),
  );
}

function column(status, tasks, today, { filtered, flashId }) {
  const meta = STATUS_META[status];
  const points = tasks.reduce((sum, t) => sum + t.effort_points, 0);
  return h("section", { class: `board-column column-${meta.key}`, "data-status": status, "aria-label": status },
    h("header", { class: "column-head" },
      h("span", { class: `dot dot-status-${meta.key}` }),
      h("h3", { class: "column-title" }, status),
      h("span", { class: "count-badge" }, String(tasks.length)),
      h("span", { class: "column-points", title: "Sütundaki toplam puan" }, `${points} puan`),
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
 * @param root .board elemanı
 * @param handlers.onOpen(task)          karta tıklama / Enter
 * @param handlers.onMenu(task, anchor)  ⋯ butonu
 * @param handlers.onMove(taskId, status) sürükle-bırak ile durum değişikliği
 */
export function createBoard(root, { onOpen, onMenu, onMove: onStatusDrop }) {
  let tasksById = new Map();

  function render(tasks, { today, filtered = false, flashId = null }) {
    tasksById = new Map(tasks.map((t) => [t.id, t]));
    root.replaceChildren(...STATUSES.map((s) => column(s, tasks.filter((t) => t.status === s), today, { filtered, flashId })));
  }

  // ----- tıklama / klavye
  let suppressClick = false;
  root.addEventListener("click", (e) => {
    if (suppressClick) { suppressClick = false; e.stopPropagation(); e.preventDefault(); return; }
    const card = e.target.closest(".task-card");
    if (!card) return;
    const task = tasksById.get(Number(card.dataset.id));
    if (!task) return;
    const menuBtn = e.target.closest('[data-action="menu"]');
    if (menuBtn) onMenu(task, menuBtn);
    else onOpen(task);
  }, true);
  root.addEventListener("keydown", (e) => {
    const card = e.target.closest?.(".task-card");
    if (!card || e.target !== card) return;
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      onOpen(tasksById.get(Number(card.dataset.id)));
    }
  });

  // ----- sürükle-bırak
  let s = null; // aktif sürükleme oturumu
  const EDGE = 72;

  root.addEventListener("pointerdown", (e) => {
    if (s || (e.pointerType === "mouse" && e.button !== 0)) return;
    const card = e.target.closest(".task-card");
    if (!card || e.target.closest("button, a, input, textarea")) return;
    const touch = e.pointerType !== "mouse";
    s = {
      card, id: Number(card.dataset.id), from: card.dataset.status, pointerId: e.pointerId,
      x0: e.clientX, y0: e.clientY, x: e.clientX, y: e.clientY,
      touch, ready: !touch, started: false, over: null, ghost: null, raf: 0, timer: 0,
    };
    if (touch) {
      s.timer = setTimeout(() => {
        if (!s) return;
        s.ready = true;
        card.classList.add("is-armed");
        navigator.vibrate?.(12);
      }, 280);
    }
    window.addEventListener("pointermove", onPointerMove, { passive: false });
    window.addEventListener("pointerup", onPointerUp);
    window.addEventListener("pointercancel", onPointerCancel);
  });

  // Dokunmatik ekranda kart "kalktıktan" sonra sayfanın kaymasını engelle.
  root.addEventListener("touchmove", (e) => { if (s && (s.ready || s.started)) e.preventDefault(); }, { passive: false });
  root.addEventListener("contextmenu", (e) => { if (s?.touch) e.preventDefault(); });

  function onPointerMove(e) {
    if (!s || e.pointerId !== s.pointerId) return;
    s.x = e.clientX;
    s.y = e.clientY;
    const dist = Math.hypot(s.x - s.x0, s.y - s.y0);
    if (!s.started) {
      if (!s.ready) { if (dist > 8) cleanup(); return; } // basılı tutmadan kaydırma -> normal scroll
      if (dist < 4) return;
      start();
    }
    e.preventDefault();
    moveGhost();
    updateTarget();
  }

  function start() {
    const r = s.card.getBoundingClientRect();
    s.offX = s.x0 - r.left;
    s.offY = s.y0 - r.top;
    const ghost = s.card.cloneNode(true);
    ghost.classList.remove("is-armed", "is-flash");
    ghost.classList.add("drag-ghost");
    ghost.style.width = `${r.width}px`;
    document.body.append(ghost);
    s.ghost = ghost;
    s.started = true;
    s.card.classList.remove("is-armed");
    s.card.classList.add("is-drag-source");
    document.body.classList.add("is-dragging");
    moveGhost();
    s.raf = requestAnimationFrame(autoScroll);
  }

  function moveGhost() {
    s.ghost.style.transform = `translate(${s.x - s.offX}px, ${s.y - s.offY}px) rotate(1.5deg)`;
  }

  function updateTarget() {
    const col = document.elementFromPoint(s.x, s.y)?.closest(".board-column") || null;
    if (col === s.over) return;
    s.over?.classList.remove("is-drop-target");
    s.over = col && root.contains(col) ? col : null;
    s.over?.classList.add("is-drop-target");
  }

  function autoScroll() {
    if (!s?.started) return;
    let dy = 0;
    if (s.y < EDGE) dy = -Math.ceil((EDGE - s.y) / 5);
    else if (s.y > window.innerHeight - EDGE) dy = Math.ceil((s.y - (window.innerHeight - EDGE)) / 5);
    if (dy) {
      window.scrollBy(0, dy);
      updateTarget();
    }
    s.raf = requestAnimationFrame(autoScroll);
  }

  function onPointerUp(e) {
    if (!s || e.pointerId !== s.pointerId) return;
    const { started, over, id, from } = s;
    cleanup();
    if (!started) return; // normal tıklama: click olayı kartı açar
    suppressClick = true;
    setTimeout(() => { suppressClick = false; }, 60);
    const to = over?.dataset.status;
    if (to && to !== from) onStatusDrop(id, to);
  }

  function onPointerCancel(e) {
    if (s && e.pointerId === s.pointerId) cleanup();
  }

  function cleanup() {
    if (!s) return;
    clearTimeout(s.timer);
    cancelAnimationFrame(s.raf);
    s.ghost?.remove();
    s.card.classList.remove("is-drag-source", "is-armed");
    s.over?.classList.remove("is-drop-target");
    document.body.classList.remove("is-dragging");
    window.removeEventListener("pointermove", onPointerMove);
    window.removeEventListener("pointerup", onPointerUp);
    window.removeEventListener("pointercancel", onPointerCancel);
    s = null;
  }

  return { render, setLoading: (b) => root.classList.toggle("is-loading", b) };
}
