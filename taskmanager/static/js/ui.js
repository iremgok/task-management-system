// Yeniden kullanılabilir arayüz bileşenleri:
// toast, buton yükleme durumu, modal, onay penceresi, özel dropdown (select), aksiyon menüsü,
// tooltip ve üye bilgi popover'ı.
import { avatar, h, icon } from "./dom.js";

// ======================================================================
// Toast bildirimleri (success / error / info / loading)
// ======================================================================
const TOAST_ICONS = { success: "check-circle", error: "alert", info: "info" };

export function toast(message, type = "success", { duration } = {}) {
  const root = document.getElementById("toasts");
  const iconBox = h("span", { class: "toast-icon" });
  const text = h("span", { class: "toast-text" });
  const el = h("div", { class: "toast" },
    iconBox, text,
    h("button", { type: "button", class: "toast-close", "aria-label": "Bildirimi kapat", onclick: () => dismiss() }, icon("x", 14)),
  );
  let timer;

  function update(msg, kind) {
    el.className = `toast toast-${kind}`;
    el.setAttribute("role", kind === "error" ? "alert" : "status");
    text.textContent = msg;
    iconBox.replaceChildren(kind === "loading" ? h("span", { class: "spinner" }) : icon(TOAST_ICONS[kind] || "info", 17));
    clearTimeout(timer);
    if (kind !== "loading") timer = setTimeout(dismiss, duration ?? (kind === "error" ? 5500 : 3200));
  }
  function dismiss() {
    clearTimeout(timer);
    el.classList.add("is-leaving");
    setTimeout(() => el.remove(), 180);
  }

  update(message, type);
  root.append(el);
  while (root.children.length > 4) root.firstElementChild.remove();
  return { update, dismiss };
}

// ======================================================================
// Asenkron işlem yardımcıları
// ======================================================================
export function setBusy(button, busy) {
  if (!button) return;
  button.disabled = busy;
  button.classList.toggle("is-loading", busy);
  button.setAttribute("aria-busy", String(busy));
}

/**
 * Bir API işlemini tutarlı biçimde çalıştırır: buton yükleniyor durumu, başarı/hata toast'u,
 * sunucunun bildirdiği hatalı alanı forma işaretleme.
 * @returns {Promise<{ok: boolean, data?: any, error?: Error}>}
 */
export async function runAction(fn, { button, success, errors, loading } = {}) {
  setBusy(button, true);
  const pending = loading ? toast(loading, "loading") : null;
  try {
    const data = await fn();
    const msg = typeof success === "function" ? success(data) : success;
    if (pending) msg ? pending.update(msg, "success") : pending.dismiss();
    else if (msg) toast(msg, "success");
    return { ok: true, data };
  } catch (error) {
    if (errors && error.field) errors.show(error.field, error.message, true);
    const msg = error.message || "Beklenmeyen bir hata oluştu.";
    if (pending) pending.update(msg, "error");
    else toast(msg, "error");
    return { ok: false, error };
  } finally {
    setBusy(button, false);
  }
}

// ======================================================================
// Kayan (floating) katman: dropdown ve menüler için konumlandırma
// ======================================================================
function clamp(v, min, max) { return Math.max(min, Math.min(v, max)); }

export function positionFloating(anchor, el, { placement = "bottom-start", offset = 6 } = {}) {
  const r = anchor.getBoundingClientRect();
  const w = el.offsetWidth;
  const ht = el.offsetHeight;
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  let top;
  let left;
  if (placement.startsWith("right")) {
    left = r.right + offset;
    top = r.top + r.height / 2 - ht / 2;
    if (left + w > vw - 8) left = r.left - w - offset;
  } else if (placement.startsWith("top")) {
    top = r.top - ht - offset;
    left = r.left + r.width / 2 - w / 2;
    if (top < 8) top = r.bottom + offset;
  } else {
    top = r.bottom + offset;
    if (top + ht > vh - 8 && r.top - ht - offset > 8) top = r.top - ht - offset;
    left = placement.endsWith("end") ? r.right - w : r.left;
  }
  el.style.left = `${clamp(left, 8, Math.max(8, vw - w - 8))}px`;
  el.style.top = `${clamp(top, 8, Math.max(8, vh - ht - 8))}px`;
}

let currentFloating = null;

export function closeFloating() {
  currentFloating?.close();
}

export function isFloatingOpenFor(anchor) {
  return currentFloating?.anchor === anchor;
}

export function openFloating(anchor, el, { placement, matchWidth = false, onClose } = {}) {
  closeFloating();
  el.classList.add("floating");
  if (matchWidth) el.style.minWidth = `${anchor.offsetWidth}px`;
  document.body.append(el);
  positionFloating(anchor, el, { placement });

  const onPointerDown = (e) => { if (!el.contains(e.target) && !anchor.contains(e.target)) close(); };
  // Açılıştan hemen sonra gelen (tıklama öncesi yumuşak kaydırmadan kalan) scroll olayları yok sayılır.
  const openedAt = performance.now();
  const onScroll = (e) => { if (!el.contains(e.target) && performance.now() - openedAt > 150) close(); };
  const onKey = (e) => {
    if (e.key === "Escape") {
      e.stopPropagation();
      e.preventDefault();
      close();
      anchor.focus();
    }
  };
  document.addEventListener("pointerdown", onPointerDown, true);
  document.addEventListener("keydown", onKey, true);
  window.addEventListener("scroll", onScroll, true);
  window.addEventListener("resize", close);

  function close() {
    if (currentFloating !== handle) return;
    currentFloating = null;
    document.removeEventListener("pointerdown", onPointerDown, true);
    document.removeEventListener("keydown", onKey, true);
    window.removeEventListener("scroll", onScroll, true);
    window.removeEventListener("resize", close);
    el.classList.add("closing");
    setTimeout(() => el.remove(), 120);
    onClose?.();
  }

  const handle = { el, anchor, close };
  currentFloating = handle;
  return handle;
}

// ======================================================================
// Özel dropdown (select) — native <select> yerine
// ======================================================================
/**
 * @param {object} cfg
 * @param {Array<{value, label, avatar?, icon?, dot?}>} cfg.options
 * @returns {{el, trigger, value, setValue, setOptions, setDisabled, setInvalid, focus}}
 */
export function createSelect({ options = [], value = "", placeholder = "Seçin", onChange, ariaLabel, size, id, className = "", disabled = false } = {}) {
  let opts = [];
  let current = value == null ? "" : String(value);
  let handle = null;
  let active = -1;

  const valueEl = h("span", { class: "select-value" });
  const trigger = h("button", {
    type: "button", class: "select-trigger", id,
    "aria-haspopup": "listbox", "aria-expanded": "false", "aria-label": ariaLabel, disabled,
  }, valueEl, icon("chevron-down", 16, "select-caret"));
  const root = h("div", { class: `select ${size ? `select-${size}` : ""} ${className}`.trim() }, trigger);

  const normalize = (o) => (typeof o === "object" ? { ...o, value: String(o.value ?? "") } : { value: String(o), label: String(o) });
  const content = (o) => [
    o.avatar !== undefined ? avatar(o.avatar, "xs") : null,
    o.dot ? h("span", { class: `dot ${o.dot}` }) : null,
    o.icon ? icon(o.icon, 15) : null,
    h("span", { class: "select-text" }, o.label),
  ];

  function renderValue() {
    const o = opts.find((x) => x.value === current);
    // replaceChildren(null) DOM'a "null" metni ekler; boş yuvaları ayıklıyoruz.
    valueEl.replaceChildren(...(o ? content(o).filter(Boolean) : [h("span", { class: "select-placeholder" }, placeholder)]));
  }

  function setActive(i) {
    if (!handle) return;
    active = i;
    handle.el.querySelectorAll(".select-option").forEach((el, j) => {
      el.classList.toggle("is-active", j === i);
      if (j === i) trigger.setAttribute("aria-activedescendant", el.id);
    });
    handle.el.querySelector(".select-option.is-active")?.scrollIntoView({ block: "nearest" });
  }

  function open() {
    if (trigger.disabled) return;
    const list = h("div", { class: "select-popup", role: "listbox" });
    opts.forEach((o, i) => {
      const selected = o.value === current;
      list.append(h("div", {
        id: `${trigger.id || "sel"}-opt-${i}`,
        class: `select-option${selected ? " is-selected" : ""}`,
        role: "option", "aria-selected": String(selected),
        onclick: () => choose(o.value),
        onmousemove: () => { if (active !== i) setActive(i); },
      }, ...content(o), selected ? icon("check", 15, "select-check") : null));
    });
    if (!opts.length) list.append(h("div", { class: "select-empty" }, "Seçenek yok"));
    handle = openFloating(trigger, list, {
      matchWidth: true,
      onClose: () => {
        handle = null;
        root.classList.remove("is-open");
        trigger.setAttribute("aria-expanded", "false");
        trigger.removeAttribute("aria-activedescendant");
      },
    });
    root.classList.add("is-open");
    trigger.setAttribute("aria-expanded", "true");
    setActive(Math.max(0, opts.findIndex((o) => o.value === current)));
  }

  function choose(v) {
    const changed = v !== current;
    current = v;
    renderValue();
    handle?.close();
    trigger.focus();
    root.classList.remove("is-invalid");
    root.dispatchEvent(new Event("change", { bubbles: true }));
    if (changed) onChange?.(v);
  }

  trigger.addEventListener("click", () => (handle ? handle.close() : open()));
  trigger.addEventListener("keydown", (e) => {
    if (!handle) {
      if (["ArrowDown", "ArrowUp", "Enter", " "].includes(e.key)) { e.preventDefault(); open(); }
      return;
    }
    if (e.key === "ArrowDown") { e.preventDefault(); setActive(Math.min(opts.length - 1, active + 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive(Math.max(0, active - 1)); }
    else if (e.key === "Home") { e.preventDefault(); setActive(0); }
    else if (e.key === "End") { e.preventDefault(); setActive(opts.length - 1); }
    else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); if (opts[active]) choose(opts[active].value); }
    else if (e.key === "Tab") handle.close();
  });

  function setOptions(next) {
    opts = next.map(normalize);
    if (!opts.some((o) => o.value === current)) current = opts.some((o) => o.value === "") ? "" : (opts[0]?.value ?? "");
    renderValue();
  }

  setOptions(options);
  return {
    el: root,
    trigger,
    get value() { return current; },
    setValue(v) { current = v == null ? "" : String(v); renderValue(); },
    setOptions,
    setDisabled(b) { trigger.disabled = b; },
    setInvalid(b) { root.classList.toggle("is-invalid", b); },
    focus() { trigger.focus(); },
  };
}

// ======================================================================
// Aksiyon menüsü (⋯)
// ======================================================================
/** items: {label, icon, onSelect, danger} | {divider: true} | {heading} */
export function openMenu(anchor, items, { placement = "bottom-end" } = {}) {
  if (isFloatingOpenFor(anchor)) { closeFloating(); return null; }
  const menu = h("div", { class: "menu", role: "menu" });
  for (const item of items.filter(Boolean)) {
    if (item.divider) menu.append(h("div", { class: "menu-divider", role: "separator" }));
    else if (item.heading) menu.append(h("div", { class: "menu-heading" }, item.heading));
    else {
      menu.append(h("button", {
        type: "button", role: "menuitem",
        class: `menu-item${item.danger ? " is-danger" : ""}`,
        onclick: () => { handle.close(); item.onSelect(); },
      }, item.icon ? icon(item.icon, 15) : null, item.dot ? h("span", { class: `dot ${item.dot}` }) : null, h("span", {}, item.label)));
    }
  }
  menu.addEventListener("keydown", (e) => {
    const buttons = [...menu.querySelectorAll(".menu-item")];
    const i = buttons.indexOf(document.activeElement);
    if (e.key === "ArrowDown") { e.preventDefault(); buttons[(i + 1) % buttons.length]?.focus(); }
    if (e.key === "ArrowUp") { e.preventDefault(); buttons[(i - 1 + buttons.length) % buttons.length]?.focus(); }
  });
  anchor.setAttribute("aria-expanded", "true");
  const handle = openFloating(anchor, menu, { placement, onClose: () => anchor.setAttribute("aria-expanded", "false") });
  menu.querySelector(".menu-item")?.focus();
  return handle;
}

// ======================================================================
// Modal
// ======================================================================
const modalStack = [];

document.addEventListener("keydown", (e) => {
  const top = modalStack[modalStack.length - 1];
  if (!top) return;
  if (e.key === "Escape") { e.preventDefault(); top.close(); }
  if (e.key === "Tab") trapFocus(e, top.dialog);
});

function trapFocus(e, container) {
  const focusables = [...container.querySelectorAll('button:not(:disabled), input:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])')]
    .filter((el) => el.offsetParent !== null);
  if (!focusables.length) return;
  const first = focusables[0];
  const last = focusables[focusables.length - 1];
  if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  else if (!container.contains(document.activeElement)) { e.preventDefault(); first.focus(); }
}

export function openModal({ title, description, body, footer, size = "md", onClose, initialFocus } = {}) {
  const titleId = `modal-title-${modalStack.length}-${Date.now()}`;
  const descEl = h("p", { class: "modal-desc" }, description || "");
  if (!description) descEl.hidden = true;
  const dialog = h("div", { class: `modal modal-${size}`, role: "dialog", "aria-modal": "true", "aria-labelledby": titleId },
    h("div", { class: "modal-head" },
      h("div", {}, h("h2", { class: "modal-title", id: titleId }, title), descEl),
      h("button", { type: "button", class: "btn btn-ghost btn-icon btn-sm", "aria-label": "Kapat", onclick: () => close() }, icon("x", 18)),
    ),
    h("div", { class: "modal-body" }, body),
    footer ? h("div", { class: "modal-foot" }, footer) : null,
  );
  const overlay = h("div", { class: "modal-overlay" }, dialog);
  let downOnOverlay = false;
  overlay.addEventListener("pointerdown", (e) => { downOnOverlay = e.target === overlay; });
  overlay.addEventListener("click", (e) => { if (downOnOverlay && e.target === overlay) close(); });

  const previousFocus = document.activeElement;
  document.body.append(overlay);
  document.body.classList.add("has-modal");
  requestAnimationFrame(() => overlay.classList.add("is-open"));
  // Odak hemen (senkron) verilir; gecikmeli odak, kullanıcının o arada tıkladığı alanı çalabilir.
  const focusTarget = initialFocus || dialog.querySelector(".modal-body input, .modal-body textarea, .modal-body .select-trigger") || dialog.querySelector(".modal-foot .btn-primary, .modal-foot .btn");
  focusTarget?.focus({ preventScroll: true });

  let closed = false;
  function close() {
    if (closed) return;
    closed = true;
    closeFloating();
    const i = modalStack.indexOf(handle);
    if (i >= 0) modalStack.splice(i, 1);
    overlay.classList.remove("is-open");
    overlay.classList.add("is-closing");
    setTimeout(() => overlay.remove(), 200);
    if (!modalStack.length) document.body.classList.remove("has-modal");
    if (previousFocus && document.contains(previousFocus)) previousFocus.focus?.();
    onClose?.();
  }

  const handle = {
    close,
    dialog,
    setDescription(text) { descEl.textContent = text; descEl.hidden = !text; },
    get isOpen() { return !closed; },
  };
  modalStack.push(handle);
  return handle;
}

/**
 * Onay penceresi. onConfirm verilirse pencere, işlem bitene kadar açık kalır (buton yükleniyor);
 * işlem hata verirse pencere kapanmaz.
 * @returns {Promise<{confirmed: boolean, data?: any}>}
 */
export function confirmDialog({ title, message, details, confirmLabel = "Onayla", cancelLabel = "Vazgeç", danger = false, onConfirm, success } = {}) {
  return new Promise((resolve) => {
    let result = { confirmed: false };
    const cancel = h("button", { type: "button", class: "btn btn-secondary", onclick: () => modal.close() }, cancelLabel);
    const ok = h("button", {
      type: "button", class: `btn ${danger ? "btn-danger" : "btn-primary"}`,
      onclick: async () => {
        if (onConfirm) {
          const r = await runAction(onConfirm, { button: ok, success });
          if (!r.ok) return;
          result = { confirmed: true, data: r.data };
        } else {
          result = { confirmed: true };
        }
        modal.close();
      },
    }, confirmLabel);
    const modal = openModal({
      title,
      size: "sm",
      body: h("div", { class: "confirm" },
        danger ? h("div", { class: "confirm-icon" }, icon("alert", 19)) : null,
        h("div", {},
          h("p", { class: "confirm-text" }, message),
          details?.length ? h("ul", { class: "confirm-details" }, details.map((d) => h("li", {}, d))) : null,
        ),
      ),
      footer: [cancel, ok],
      initialFocus: cancel,
      onClose: () => resolve(result),
    });
  });
}

// ======================================================================
// Tooltip (data-tooltip özniteliği olan her öğe için)
// data-tooltip-placement="right|top", data-tooltip-collapsed-only: yalnızca sidebar daraltılmışken
// ======================================================================
export function initTooltips() {
  const tip = h("div", { class: "tooltip", role: "tooltip" });
  document.body.append(tip);
  let anchor = null;
  let timer;
  const canHover = window.matchMedia("(hover: hover)");

  function show(el) {
    const text = el.dataset.tooltip;
    if (!text || el.getAttribute("aria-expanded") === "true") return;
    if ("tooltipCollapsedOnly" in el.dataset) {
      const app = document.getElementById("app");
      const mobile = window.matchMedia("(max-width: 960px)").matches;
      if (!app.classList.contains("sidebar-collapsed") || mobile) return;
    }
    anchor = el;
    tip.textContent = text;
    tip.classList.add("is-visible");
    positionFloating(el, tip, { placement: el.dataset.tooltipPlacement || "top", offset: 8 });
  }
  function hide() {
    clearTimeout(timer);
    anchor = null;
    tip.classList.remove("is-visible");
  }

  document.addEventListener("mouseover", (e) => {
    if (!canHover.matches) return;
    const el = e.target.closest?.("[data-tooltip]");
    if (el === anchor) return;
    hide();
    if (el) timer = setTimeout(() => show(el), 280);
  });
  document.addEventListener("focusin", (e) => {
    const el = e.target.closest?.("[data-tooltip]");
    hide();
    if (el && el.matches(":focus-visible")) show(el);
  });
  document.addEventListener("focusout", hide);
  document.addEventListener("pointerdown", hide, true);
  window.addEventListener("scroll", hide, true);
}

// ======================================================================
// Popover (üye bilgi kartı). Aynı anda tek popover açık olur.
// Masaüstünde hover/odak ile, dokunmatik cihazlarda dokunarak açılır.
// ======================================================================
const pop = { el: null, anchor: null, showTimer: null, hideTimer: null };

function hidePopover() {
  clearTimeout(pop.showTimer);
  clearTimeout(pop.hideTimer);
  const el = pop.el;
  pop.el = null;
  pop.anchor = null;
  if (el) {
    el.classList.remove("is-visible");
    setTimeout(() => el.remove(), 160);
  }
}

function showPopover(anchor, render, className = "") {
  clearTimeout(pop.hideTimer);
  if (pop.anchor === anchor) return;
  hidePopover();
  const el = h("div", { class: `popover ${className}`.trim(), role: "dialog" }, render());
  el.addEventListener("mouseenter", () => clearTimeout(pop.hideTimer));
  el.addEventListener("mouseleave", scheduleHide);
  document.body.append(el);
  positionFloating(anchor, el, { placement: "bottom-start", offset: 8 });
  pop.el = el;
  pop.anchor = anchor;
  requestAnimationFrame(() => el.classList.add("is-visible"));
}

function scheduleHide() {
  clearTimeout(pop.showTimer);
  clearTimeout(pop.hideTimer);
  pop.hideTimer = setTimeout(hidePopover, 160);
}

document.addEventListener("pointerdown", (e) => {
  if (pop.el && !pop.el.contains(e.target) && !pop.anchor?.contains(e.target)) hidePopover();
}, true);
window.addEventListener("scroll", () => pop.el && hidePopover(), true);
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && pop.el) hidePopover(); });

/**
 * @param hover  fareyle üzerine gelince aç (varsayılan: evet)
 * @param click  tıklayınca aç/kapat (varsayılan: evet)
 * @param delay  hover gecikmesi (ms)
 */
export function attachPopover(anchor, render, { hover = true, click = true, focus = true, className = "", delay = 200 } = {}) {
  if (hover) {
    anchor.addEventListener("mouseenter", () => {
      if (!canHover.matches || document.body.classList.contains("is-dragging")) return;
      clearTimeout(pop.showTimer);
      pop.showTimer = setTimeout(() => {
        if (!document.body.classList.contains("is-dragging")) showPopover(anchor, render, className);
      }, delay);
    });
    anchor.addEventListener("mouseleave", scheduleHide);
  }
  if (focus) {
    anchor.addEventListener("focus", () => { if (anchor.matches(":focus-visible")) showPopover(anchor, render, className); });
    anchor.addEventListener("blur", scheduleHide);
  }
  if (click) {
    anchor.addEventListener("click", () => {
      clearTimeout(pop.showTimer);
      if (pop.anchor === anchor) hidePopover();
      else showPopover(anchor, render, className);
    });
  }
}

/** Bir öğe için popover'ı programatik olarak açar (ör. dokunmatikte bilgi butonu). */
export function togglePopover(anchor, render, className = "") {
  if (pop.anchor === anchor) hidePopover();
  else showPopover(anchor, render, className);
}

const canHover = window.matchMedia("(hover: hover)");

export { hidePopover };

// ======================================================================
// Çoklu seçim (kişi seçimi: proje üyeleri, davetliler)
// ======================================================================
/**
 * @param {Array<{value, label, avatar?, hint?}>} options
 * @returns {{el, trigger, values, setValues, setOptions, setDisabled, focus}}
 */
export function createMultiSelect({ options = [], values = [], placeholder = "Kişi seçin", onChange, id, ariaLabel, emptyText = "Seçenek yok" } = {}) {
  let opts = [];
  let selected = new Set(values.map(String));
  let handle = null;
  const summary = h("span", { class: "select-value" });
  const trigger = h("button", {
    type: "button", class: "select-trigger multi-trigger", id, "aria-haspopup": "listbox", "aria-expanded": "false", "aria-label": ariaLabel,
  }, summary, icon("chevron-down", 16, "select-caret"));
  const root = h("div", { class: "select multi-select" }, trigger);

  function renderSummary() {
    const chosen = opts.filter((o) => selected.has(o.value));
    if (!chosen.length) { summary.replaceChildren(h("span", { class: "select-placeholder" }, placeholder)); return; }
    summary.replaceChildren(
      h("span", { class: "avatar-stack" }, chosen.slice(0, 4).map((o) => (o.avatar !== undefined ? avatar(o.avatar, "xs") : null))),
      h("span", { class: "select-text" }, chosen.length <= 2 ? chosen.map((o) => o.label).join(", ") : `${chosen.length} kişi seçildi`),
    );
  }

  function open() {
    if (trigger.disabled) return;
    const search = h("input", { class: "input input-sm", type: "search", placeholder: "Ara…", "aria-label": "Listede ara" });
    const list = h("div", { class: "multi-list", role: "listbox", "aria-multiselectable": "true" });
    const renderList = () => {
      const q = search.value.trim().toLocaleLowerCase("tr-TR");
      const shown = opts.filter((o) => !q || o.label.toLocaleLowerCase("tr-TR").includes(q));
      list.replaceChildren(...(shown.length ? shown.map((o) => {
        const on = selected.has(o.value);
        return h("button", {
          type: "button", role: "option", "aria-selected": String(on), class: `multi-option${on ? " is-selected" : ""}`, "data-value": o.value,
          onclick: () => { toggle(o.value); renderList(); },
        }, h("span", { class: "multi-check" }, on ? icon("check", 13) : null),
        o.avatar !== undefined ? avatar(o.avatar, "xs") : null,
        h("span", { class: "select-text" }, o.label),
        o.hint ? h("span", { class: "multi-hint" }, o.hint) : null);
      }) : [h("div", { class: "select-empty" }, opts.length ? "Sonuç yok" : emptyText)]));
    };
    search.addEventListener("input", renderList);
    const popup = h("div", { class: "select-popup multi-popup" }, opts.length > 6 ? search : null, list,
      h("div", { class: "multi-foot" },
        h("button", { type: "button", class: "btn btn-ghost btn-sm", onclick: () => { selected.clear(); changed(); renderList(); } }, "Temizle"),
        h("button", { type: "button", class: "btn btn-primary btn-sm", onclick: () => handle?.close() }, "Tamam")));
    renderList();
    handle = openFloating(trigger, popup, {
      matchWidth: true,
      onClose: () => { handle = null; root.classList.remove("is-open"); trigger.setAttribute("aria-expanded", "false"); },
    });
    root.classList.add("is-open");
    trigger.setAttribute("aria-expanded", "true");
    (opts.length > 6 ? search : list.querySelector("button"))?.focus();
  }
  function changed() {
    renderSummary();
    root.dispatchEvent(new Event("change", { bubbles: true }));
    onChange?.([...selected].map(Number));
  }
  function toggle(v) {
    if (selected.has(v)) selected.delete(v); else selected.add(v);
    changed();
  }
  trigger.addEventListener("click", () => (handle ? handle.close() : open()));
  trigger.addEventListener("keydown", (e) => { if (!handle && (e.key === "ArrowDown" || e.key === "Enter" || e.key === " ")) { e.preventDefault(); open(); } });

  function setOptions(next) {
    opts = next.map((o) => ({ ...o, value: String(o.value) }));
    const valid = new Set(opts.map((o) => o.value));
    selected = new Set([...selected].filter((v) => valid.has(v)));
    renderSummary();
  }
  setOptions(options);
  return {
    el: root, trigger,
    get values() { return [...selected].map(Number); },
    setValues(v) { selected = new Set(v.map(String)); renderSummary(); },
    setOptions,
    setDisabled(b) { trigger.disabled = b; },
    focus() { trigger.focus(); },
  };
}

// ======================================================================
// Renk seçici (hazır palet + özel renk)
// ======================================================================
export function createSwatchPicker({ colors, value, allowCustom = false, ariaLabel = "Renk", swatchClass = "" } = {}) {
  let current = value;
  const wrap = h("div", { class: "swatches", role: "radiogroup", "aria-label": ariaLabel });
  const custom = allowCustom ? h("input", { type: "color", class: "swatch-custom", "aria-label": "Özel renk", value: /^#/.test(value) ? value : "#EDE9FE" }) : null;
  const buttons = colors.map((c) => h("button", {
    type: "button", role: "radio", class: `swatch ${swatchClass}${swatchClass ? `-${c.value}` : ""}`.trim(),
    style: swatchClass ? null : `--swatch:${c.value}`, "data-value": c.value, "aria-label": c.label, title: c.label,
    onclick: () => set(c.value),
  }));
  wrap.append(...buttons);
  if (custom) {
    custom.addEventListener("input", () => set(custom.value.toUpperCase()));
    wrap.append(h("label", { class: "swatch-custom-wrap", title: "Özel renk" }, custom));
  }
  function set(v) {
    current = v;
    buttons.forEach((b) => b.setAttribute("aria-checked", String(b.dataset.value.toLowerCase() === String(v).toLowerCase())));
    wrap.dispatchEvent(new Event("change", { bubbles: true }));
  }
  set(value);
  return { el: wrap, get value() { return current; }, set };
}
