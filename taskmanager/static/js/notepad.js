// Serbest metin not alanı: yazma, madde / numaralı liste, boyutlandırma (alt kenardan sürükleyerek) ve
// otomatik kaydetme. Notlar ekranındaki ana metin alanı ve sidebar'daki not sayfaları bu bileşeni kullanır.
import { h, icon } from "./dom.js";

const BULLET = "• ";
const NUMBERED = /^(\s*)(\d+)\. /;

function lineBounds(value, pos) {
  const start = value.lastIndexOf("\n", pos - 1) + 1;
  const endIdx = value.indexOf("\n", pos);
  return [start, endIdx === -1 ? value.length : endIdx];
}

/**
 * @param save(content) Promise döner; içerik değiştikçe gecikmeli çağrılır
 */
export function createNotePad({ content = "", save, placeholder = "Yazmaya başlayın…", id = "notePad", minHeight = 160 } = {}) {
  const area = h("textarea", { class: "note-pad", id, placeholder, spellcheck: "true", "aria-label": "Not Metni", value: content, style: `min-height:${minHeight}px` });
  const status = h("span", { class: "pad-status", "aria-live": "polite" });
  const btn = (label, iconName, onClick, testId) => h("button", { type: "button", class: "btn btn-ghost btn-sm", "aria-label": label, "data-tooltip": label, id: testId, onclick: onClick }, icon(iconName, 16));

  function toggleList(kind) {
    const v = area.value;
    const [selStart, selEnd] = [area.selectionStart, area.selectionEnd];
    const start = lineBounds(v, selStart)[0];
    const end = lineBounds(v, selEnd)[1];
    const lines = v.slice(start, end).split("\n");
    const has = (l) => (kind === "bullet" ? l.startsWith(BULLET) : NUMBERED.test(l));
    const allOn = lines.every(has);
    const next = lines.map((l, i) => {
      const plain = l.startsWith(BULLET) ? l.slice(BULLET.length) : l.replace(NUMBERED, "$1");
      if (allOn) return plain;
      return kind === "bullet" ? BULLET + plain : `${i + 1}. ${plain}`;
    }).join("\n");
    area.setRangeText(next, start, end, selStart === selEnd ? "end" : "select");
    area.focus();
    changed();
  }

  // Enter: listeyi sürdür; boş madde satırında Enter listeyi bitirir.
  area.addEventListener("keydown", (e) => {
    if (e.key !== "Enter" || e.shiftKey || e.isComposing) return;
    const v = area.value;
    const pos = area.selectionStart;
    const [start] = lineBounds(v, pos);
    const line = v.slice(start, pos);
    let prefix = null;
    if (line.startsWith(BULLET)) prefix = BULLET;
    const m = line.match(NUMBERED);
    if (m) prefix = `${m[1]}${Number(m[2]) + 1}. `;
    if (!prefix) return;
    e.preventDefault();
    const empty = line === BULLET || (m && line === m[0]);
    if (empty) area.setRangeText("", start, pos, "end");
    else area.setRangeText(`\n${prefix}`, pos, area.selectionEnd, "end");
    changed();
  });

  let timer = null;
  let saving = Promise.resolve();
  function changed() {
    status.textContent = "Kaydediliyor…";
    clearTimeout(timer);
    timer = setTimeout(flush, 600);
  }
  async function flush() {
    clearTimeout(timer);
    timer = null;
    const value = area.value;
    saving = saving.then(() => save(value)).then(() => { status.textContent = "Kaydedildi"; },
      (err) => { status.textContent = err?.message || "Kaydedilemedi"; });
    return saving;
  }
  area.addEventListener("input", changed);
  area.addEventListener("blur", () => { if (timer) flush(); });

  const el = h("div", { class: "pad" },
    h("div", { class: "pad-toolbar", role: "toolbar", "aria-label": "Metin Biçimi" },
      btn("Madde Listesi", "list", () => toggleList("bullet"), `${id}-bullet`),
      btn("Numaralı Liste", "list-ordered", () => toggleList("number"), `${id}-number`),
      status),
    area);
  return {
    el, area, flush,
    set(value) { area.value = value; status.textContent = ""; },
    get pending() { return timer !== null; },
  };
}
