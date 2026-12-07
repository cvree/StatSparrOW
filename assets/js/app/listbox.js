/* =====================================================================
   StatSparrOW — app/listbox.js
   A select that can show group headings: Blizzard's role list, where
   "Damage" is bold caps and its subroles (Flanker, Sharpshooter …) sit
   indented under it. A native <select> cannot style a heading, so this
   draws the select-only combobox from the ARIA Authoring Practices
   (a button with role="combobox" and a role="listbox" popup; focus stays
   on the button and aria-activedescendant names the active option).

   On a phone the native <select> is shown instead (CSS: .lb / .lb__native
   swap at 640px, as the range bar's region buttons do), so the system
   picker opens. Both carry the same value; either one changing calls
   onChange(key, value).

     P.listbox.html({ key, label, value, items: [{ value, label, level, name }] })
       level 0 = a heading row (bold caps), 1 = indented under it.
       name    = the option's accessible name when the label alone is
                 ambiguous ("Flanker, Damage").
     P.listbox.bind(root, onChange)   once per container; delegated.
   onChange may redraw the container: it should put focus back on the
   control that had it (by id), as page-tiers.js renderFilters does.

   Keyboard (closed): ↓ ↑ Enter Space Alt+↓ open; Home / End open at the
   first / last; a letter opens and jumps. (Open): ↓ ↑ move, Home End,
   PageUp PageDown jump 8, a letter jumps, Enter Space pick, Alt+↑ pick,
   Tab picks and moves on, Escape closes without picking.
   ===================================================================== */
(function () {
  "use strict";
  const P = window.OWCS;
  if (!P) return;
  const esc = P.esc;

  function html(o) {
    const id = "lb-" + o.key;
    const cur = o.items.find((it) => String(it.value) === String(o.value)) || o.items[0];
    const opts = o.items.map((it, i) => '<li role="option" id="' + id + "-o" + i + '" class="lb__opt lb__opt--l' + (it.level || 0) +
      '" data-v="' + esc(it.value) + '" aria-selected="' + (it === cur) + '"' +
      (it.name ? ' aria-label="' + esc(it.name) + '"' : "") + ">" + esc(it.label) + "</li>").join("");
    const native = o.items.map((it) => '<option value="' + esc(it.value) + '"' + (it === cur ? " selected" : "") + ">" +
      (it.level ? " " + esc(it.label) : esc(it.label)) + "</option>").join("");
    return '<div class="hs-field hs-field--lb" data-lb="' + esc(o.key) + '">' +
      '<span class="hs-field__k" id="' + id + '-k">' + esc(o.label) + "</span>" +
      '<div class="lb">' +
        '<button type="button" class="hs-select lb__btn" id="' + id + '-btn" role="combobox" aria-haspopup="listbox"' +
          ' aria-expanded="false" aria-controls="' + id + '-list" aria-labelledby="' + id + "-k " + id + '-btn">' +
          '<span class="lb__v">' + esc(cur.label) + "</span></button>" +
        '<ul class="lb__list" id="' + id + '-list" role="listbox" aria-labelledby="' + id + '-k" tabindex="-1" hidden>' + opts + "</ul>" +
      "</div>" +
      '<select class="hs-select lb__native" data-key="' + esc(o.key) + '" aria-labelledby="' + id + '-k">' + native + "</select>" +
      "</div>";
  }

  const opts = (box) => Array.prototype.slice.call(box.querySelectorAll(".lb__opt"));
  const parts = (el) => {
    const box = el && el.closest(".hs-field--lb");
    return box ? { box: box, btn: box.querySelector(".lb__btn"), list: box.querySelector(".lb__list"), key: box.dataset.lb } : null;
  };
  const isOpen = (p) => p.btn.getAttribute("aria-expanded") === "true";

  function setActive(p, i) {
    const all = opts(p.box);
    if (!all.length) return;
    i = Math.max(0, Math.min(all.length - 1, i));
    all.forEach((o, k) => o.classList.toggle("is-active", k === i));
    p.btn.setAttribute("aria-activedescendant", all[i].id);
    const o = all[i], l = p.list;
    if (o.offsetTop < l.scrollTop) l.scrollTop = o.offsetTop;
    else if (o.offsetTop + o.offsetHeight > l.scrollTop + l.clientHeight) l.scrollTop = o.offsetTop + o.offsetHeight - l.clientHeight;
  }
  const activeIndex = (p) => opts(p.box).findIndex((o) => o.classList.contains("is-active"));
  const selectedIndex = (p) => Math.max(0, opts(p.box).findIndex((o) => o.getAttribute("aria-selected") === "true"));

  function open(p, at) {
    if (!isOpen(p)) {
      document.querySelectorAll('.lb__btn[aria-expanded="true"]').forEach((b) => { if (b !== p.btn) close(parts(b)); });
      p.list.hidden = false;
      p.btn.setAttribute("aria-expanded", "true");
    }
    setActive(p, at == null ? selectedIndex(p) : at);
  }
  function close(p) {
    if (!p) return;
    p.list.hidden = true;
    p.btn.setAttribute("aria-expanded", "false");
    p.btn.removeAttribute("aria-activedescendant");
    opts(p.box).forEach((o) => o.classList.remove("is-active"));
  }
  function pick(p, i, onChange) {
    const o = opts(p.box)[i];
    close(p);
    if (!o || o.getAttribute("aria-selected") === "true") return;
    opts(p.box).forEach((x) => x.setAttribute("aria-selected", String(x === o)));
    p.btn.querySelector(".lb__v").textContent = o.textContent;
    const nat = p.box.querySelector(".lb__native");
    if (nat) nat.value = o.dataset.v;
    onChange(p.key, o.dataset.v);
  }

  /* Type-ahead: letters typed within half a second build one prefix. */
  function seek(p, ch) {
    const now = Date.now();
    p.box._q = (now - (p.box._t || 0) < 500 ? p.box._q || "" : "") + ch.toLowerCase();
    p.box._t = now;
    const all = opts(p.box);
    const from = Math.max(0, activeIndex(p));
    const start = p.box._q.length === 1 ? from + 1 : from;
    for (let k = 0; k < all.length; k++) {
      const i = (start + k) % all.length;
      if (all[i].textContent.trim().toLowerCase().indexOf(p.box._q) === 0) return i;
    }
    return -1;
  }

  function bind(root, onChange) {
    if (!root || root._lb) return;
    root._lb = true;
    root.addEventListener("click", (e) => {
      const o = e.target.closest(".lb__opt");
      if (o) { const p = parts(o); p.btn.focus(); pick(p, opts(p.box).indexOf(o), onChange); return; }
      const b = e.target.closest(".lb__btn");
      if (b) { const p = parts(b); if (isOpen(p)) close(p); else open(p); }
    });
    /* Keep focus on the button while the pointer works the list. */
    root.addEventListener("mousedown", (e) => { if (e.target.closest(".lb__list")) e.preventDefault(); });
    root.addEventListener("mousemove", (e) => {
      const o = e.target.closest(".lb__opt");
      if (o) { const p = parts(o); const i = opts(p.box).indexOf(o); if (i !== activeIndex(p)) setActive(p, i); }
    });
    root.addEventListener("focusout", (e) => {
      const p = parts(e.target);
      if (p && isOpen(p) && !(e.relatedTarget && p.box.contains(e.relatedTarget))) close(p);
    });
    root.addEventListener("keydown", (e) => {
      const b = e.target.closest && e.target.closest(".lb__btn");
      if (!b) return;
      const p = parts(b);
      const n = opts(p.box).length;
      const k = e.key;
      const letter = k.length === 1 && /\S/.test(k) && !e.ctrlKey && !e.metaKey && !e.altKey;
      if (!isOpen(p)) {
        if (k === "ArrowDown" || k === "ArrowUp" || k === "Enter" || k === " ") { e.preventDefault(); open(p); }
        else if (k === "Home") { e.preventDefault(); open(p, 0); }
        else if (k === "End") { e.preventDefault(); open(p, n - 1); }
        else if (letter) { e.preventDefault(); open(p); const i = seek(p, k); if (i >= 0) setActive(p, i); }
        return;
      }
      const a = activeIndex(p);
      if (k === "ArrowDown" && !e.altKey) { e.preventDefault(); setActive(p, a + 1); }
      else if (k === "ArrowUp" && e.altKey) { e.preventDefault(); pick(p, a, onChange); }
      else if (k === "ArrowUp") { e.preventDefault(); setActive(p, a - 1); }
      else if (k === "Home") { e.preventDefault(); setActive(p, 0); }
      else if (k === "End") { e.preventDefault(); setActive(p, n - 1); }
      else if (k === "PageDown") { e.preventDefault(); setActive(p, a + 8); }
      else if (k === "PageUp") { e.preventDefault(); setActive(p, a - 8); }
      else if (k === "Enter" || k === " ") { e.preventDefault(); pick(p, a, onChange); }
      else if (k === "Escape") { e.preventDefault(); e.stopPropagation(); close(p); }
      else if (k === "Tab") pick(p, a, onChange);
      else if (letter) { e.preventDefault(); const i = seek(p, k); if (i >= 0) setActive(p, i); }
    });
    document.addEventListener("click", (e) => {
      document.querySelectorAll('.lb__btn[aria-expanded="true"]').forEach((b) => {
        const p = parts(b);
        if (!p.box.contains(e.target)) close(p);
      });
    });
  }

  P.listbox = { html: html, bind: bind };
})();
