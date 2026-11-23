// Genel sürükle-bırak (Pointer Events): görev panosu ve not panosu ortak kullanır.
//
//   * Fare: öğeyi tutup 4px'ten fazla sürükleyince taşıma başlar.
//   * Dokunmatik: öğeye ~0.3 sn basılı tutunca öğe "kalkar", ardından sürüklenir.
//     Basılı tutmadan kaydırma yapılırsa sayfa normal şekilde kayar.
//   * Ekran kenarına yaklaşınca sayfa (ve yatay kayan pano) otomatik kayar.
//
// onDrop(itemEl, zoneEl, index): index = bırakılan bölgedeki yeni sıra (öğenin kendisi hariç).

/**
 * @param root       dinlenen kapsayıcı
 * @param item       sürüklenebilir öğe seçicisi (ör. ".task-card")
 * @param zone       bırakma bölgesi seçicisi (ör. ".board-column")
 * @param list       bölge içindeki öğe listesi seçicisi (sıra hesaplamak için)
 * @param onDrop     (itemEl, zoneEl, index) => void
 * @param scroller   yatay otomatik kaydırılacak eleman (isteğe bağlı)
 */
export function enableDragAndDrop(root, { item, zone, list, onDrop, scroller = null }) {
  let s = null;
  const EDGE = 72;
  let suppressClick = false;

  root.addEventListener("click", (e) => {
    if (suppressClick) { suppressClick = false; e.stopPropagation(); e.preventDefault(); }
  }, true);

  root.addEventListener("pointerdown", (e) => {
    if (s || (e.pointerType === "mouse" && e.button !== 0)) return;
    const el = e.target.closest(item);
    if (!el || !root.contains(el) || e.target.closest("button, a, input, textarea, select, [data-no-drag]")) return;
    const touch = e.pointerType !== "mouse";
    s = {
      el, from: el.closest(zone), pointerId: e.pointerId,
      x0: e.clientX, y0: e.clientY, x: e.clientX, y: e.clientY,
      touch, ready: !touch, started: false, over: null, ghost: null, raf: 0, timer: 0,
    };
    if (touch) {
      s.timer = setTimeout(() => {
        if (!s) return;
        s.ready = true;
        el.classList.add("is-armed");
        navigator.vibrate?.(12);
      }, 280);
    }
    window.addEventListener("pointermove", onPointerMove, { passive: false });
    window.addEventListener("pointerup", onPointerUp);
    window.addEventListener("pointercancel", onPointerCancel);
  });

  // Dokunmatik ekranda öğe "kalktıktan" sonra sayfanın kaymasını engelle.
  root.addEventListener("touchmove", (e) => { if (s && (s.ready || s.started)) e.preventDefault(); }, { passive: false });
  root.addEventListener("contextmenu", (e) => { if (s?.touch) e.preventDefault(); });

  function onPointerMove(e) {
    if (!s || e.pointerId !== s.pointerId) return;
    s.x = e.clientX;
    s.y = e.clientY;
    const dist = Math.hypot(s.x - s.x0, s.y - s.y0);
    if (!s.started) {
      if (!s.ready) { if (dist > 8) cleanup(); return; }
      if (dist < 4) return;
      start();
    }
    e.preventDefault();
    moveGhost();
    updateTarget();
  }

  function start() {
    const r = s.el.getBoundingClientRect();
    s.offX = s.x0 - r.left;
    s.offY = s.y0 - r.top;
    const ghost = s.el.cloneNode(true);
    ghost.classList.remove("is-armed", "is-flash");
    ghost.classList.add("drag-ghost");
    ghost.style.width = `${r.width}px`;
    document.body.append(ghost);
    s.ghost = ghost;
    s.started = true;
    s.el.classList.remove("is-armed");
    s.el.classList.add("is-drag-source");
    document.body.classList.add("is-dragging");
    moveGhost();
    s.raf = requestAnimationFrame(autoScroll);
  }

  function moveGhost() {
    s.ghost.style.transform = `translate(${s.x - s.offX}px, ${s.y - s.offY}px) rotate(1.5deg)`;
  }

  function updateTarget() {
    const z = document.elementFromPoint(s.x, s.y)?.closest(zone) || null;
    if (z === s.over) return;
    s.over?.classList.remove("is-drop-target");
    s.over = z && root.contains(z) ? z : null;
    s.over?.classList.add("is-drop-target");
  }

  function autoScroll() {
    if (!s?.started) return;
    let dy = 0;
    if (s.y < EDGE) dy = -Math.ceil((EDGE - s.y) / 5);
    else if (s.y > window.innerHeight - EDGE) dy = Math.ceil((s.y - (window.innerHeight - EDGE)) / 5);
    if (dy) window.scrollBy(0, dy);
    if (scroller) {
      const r = scroller.getBoundingClientRect();
      let dx = 0;
      if (s.x < r.left + EDGE) dx = -Math.ceil((r.left + EDGE - s.x) / 5);
      else if (s.x > r.right - EDGE) dx = Math.ceil((s.x - (r.right - EDGE)) / 5);
      if (dx) scroller.scrollLeft += dx;
      if (dx || dy) updateTarget();
    } else if (dy) updateTarget();
    s.raf = requestAnimationFrame(autoScroll);
  }

  function dropIndex(zoneEl) {
    const items = [...zoneEl.querySelectorAll(list)].filter((x) => x !== s.el);
    const i = items.findIndex((x) => {
      const r = x.getBoundingClientRect();
      return s.y < r.top + r.height / 2;
    });
    return i === -1 ? items.length : i;
  }

  function onPointerUp(e) {
    if (!s || e.pointerId !== s.pointerId) return;
    const { started, over, el, from } = s;
    const index = started && over ? dropIndex(over) : 0;
    cleanup();
    if (!started) return; // normal tıklama
    suppressClick = true;
    setTimeout(() => { suppressClick = false; }, 60);
    if (over) onDrop(el, over, index, from);
  }

  function onPointerCancel(e) {
    if (s && e.pointerId === s.pointerId) cleanup();
  }

  function cleanup() {
    if (!s) return;
    clearTimeout(s.timer);
    cancelAnimationFrame(s.raf);
    s.ghost?.remove();
    s.el.classList.remove("is-drag-source", "is-armed");
    s.over?.classList.remove("is-drop-target");
    document.body.classList.remove("is-dragging");
    window.removeEventListener("pointermove", onPointerMove);
    window.removeEventListener("pointerup", onPointerUp);
    window.removeEventListener("pointercancel", onPointerCancel);
    s = null;
  }
}
