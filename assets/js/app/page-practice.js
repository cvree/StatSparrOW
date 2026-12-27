/* =====================================================================
   OWCS Comp Tracker: app/page-practice.js (practice.html)
   Workshop codes, what each one practices, and the rank a level matches.
   Codes and rank cuts are in assets/data/practice_codes.v1.js. Levels stay
   in this browser (localStorage "owcs.practice").
   ===================================================================== */
(function () {
  "use strict";
  const P = window.OWCS, esc = P.esc, D = window.OWCS_PRACTICE;
  const $ = (id) => document.getElementById(id);
  const KEY = "owcs.practice";
  const TAGS = [["all", "All"], ["tracking", "Tracking"], ["flicks", "Flicks"], ["projectiles", "Projectiles"],
    ["abilities", "Abilities"], ["movement", "Movement"], ["duels", "1v1 and FFA"]];
  const TAG = new Map(TAGS);
  const rated = D.codes.filter((c) => c.rate), more = D.codes.filter((c) => !c.rate);
  const most = (c) => c.rate.max || 99;

  let levels = {};
  try { levels = JSON.parse(localStorage.getItem(KEY) || "{}") || {}; } catch (e) { /* not kept */ }
  let tag = new URL(location.href).searchParams.get("for");
  if (!TAG.has(tag)) tag = "all";

  /* A whole level within the code's scale, or null for none. */
  const level = (c) => {
    const n = Math.floor(Number(levels[c.code]));
    return n >= 1 ? Math.min(n, most(c)) : null;
  };
  const rankAt = (c, n) => c.rate.cuts.filter((x) => n >= x).length - 1;

  const codeBtn = (c) => '<button type="button" class="pw-code" data-code="' + esc(c.code) + '" aria-label="Copy code ' +
    esc(c.code) + '">' + esc(c.code) + "<small>Copy</small></button>";
  const about = (c) => '<div class="pw-about"><h3>' + esc(c.name) + "</h3><p>" + esc(c.what) + "</p>" +
    '<p class="pw-meta">' + c.tags.map((t) => esc(TAG.get(t))).join(", ") + " · by " + esc(c.by) + " · updated " +
    esc(new Date(c.updated + "-15T00:00:00Z").toLocaleDateString("en-US", { month: "short", year: "numeric", timeZone: "UTC" })) + "</p></div>";

  function ratedRow(c) {
    const r = c.rate, id = "pw-in-" + c.code;
    return '<article class="pw-row" data-row="' + esc(c.code) + '">' + codeBtn(c) + about(c) +
      '<div class="pw-enter"><label for="' + id + '">' + esc(r.label) + (r.mode ? "<small>" + esc(r.mode) + "</small>" : "") + "</label>" +
        '<div class="pw-step"><button type="button" data-by="-1" aria-label="One level lower">−</button>' +
        '<input id="' + id + '" type="number" inputmode="numeric" min="1" max="' + most(c) + '" step="1" placeholder="0" value="' + (level(c) || "") + '">' +
        '<button type="button" data-by="1" aria-label="One level higher">+</button></div></div>' +
      '<div class="pw-result" aria-live="polite"></div>' +
      '<ol class="pw-ladder" aria-label="Level for each rank">' + D.ranks.map((name, i) =>
        "<li><b>" + r.cuts[i] + "</b><span>" + esc(name) + "</span></li>").join("") + "</ol></article>";
  }
  const moreRow = (c) => '<li class="pw-item">' + codeBtn(c) + about(c) + '<span class="pw-heroes">' +
    (c.heroes || []).map((h) => P.heroFace(P.hero(h), 40)).join("") + "</span></li>";

  function paintRank(c) {
    const row = document.querySelector('[data-row="' + c.code + '"]');
    if (!row) return;
    const n = level(c), i = n ? rankAt(c, n) : -1, next = c.rate.cuts[i + 1];
    row.querySelector(".pw-result").innerHTML = n
      ? "<small>Estimated rank</small><b>" + esc(D.ranks[i]) + "</b>" +
        (next ? "<span>" + (next - n) + (next - n === 1 ? " level" : " levels") + " to " + esc(D.ranks[i + 1]) + "</span>" : "<span>Top rank</span>")
      : "";
    row.querySelectorAll(".pw-ladder li").forEach((li, k) => {
      li.classList.toggle("is-past", k < i);
      if (k === i) li.setAttribute("aria-current", "true"); else li.removeAttribute("aria-current");
    });
  }
  /* The average step over the codes with a level. */
  function paintOverall() {
    const got = rated.filter(level).map((c) => rankAt(c, level(c)));
    $("pw-overall").innerHTML = got.length
      ? "<small>Estimated rank, " + got.length + " of " + rated.length + " codes</small><b>" +
        esc(D.ranks[Math.round(got.reduce((a, b) => a + b, 0) / got.length)]) + "</b>"
      : "";
  }
  function setLevel(c, value) {
    levels[c.code] = value;
    const n = level(c);
    if (n) levels[c.code] = n; else delete levels[c.code];
    try { localStorage.setItem(KEY, JSON.stringify(levels)); } catch (e) { /* not kept */ }
    paintRank(c); paintOverall();
    return n;
  }

  function paint() {
    const on = (c) => tag === "all" || c.tags.indexOf(tag) >= 0;
    $("pw-filter").innerHTML = TAGS.map((t) => '<button type="button" data-tag="' + t[0] + '" aria-pressed="' + (t[0] === tag) + '">' +
      esc(t[1]) + "</button>").join("");
    const a = rated.filter(on), b = more.filter(on);
    $("pw-rated").hidden = !a.length;
    $("pw-more").hidden = !b.length;
    $("pw-rated-list").innerHTML = a.map(ratedRow).join("");
    $("pw-more-list").innerHTML = b.map(moreRow).join("");
    a.forEach(paintRank);
    paintOverall();
  }

  const byCode = (el) => rated.find((c) => c.code === el.closest("[data-row]").dataset.row);
  $("main").addEventListener("click", (e) => {
    const copy = e.target.closest("[data-code]"), step = e.target.closest("[data-by]"), pick = e.target.closest("[data-tag]");
    if (copy) P.copy(copy.dataset.code, copy.dataset.code + " copied");
    else if (step) {
      const c = byCode(step), input = step.parentNode.querySelector("input");
      input.value = setLevel(c, (level(c) || 0) + Number(step.dataset.by)) || "";
    } else if (pick) {
      tag = pick.dataset.tag;
      const u = new URL(location.href);
      if (tag === "all") u.searchParams.delete("for"); else u.searchParams.set("for", tag);
      history.replaceState(null, "", u);
      paint();
      document.querySelector('[data-tag="' + tag + '"]').focus();
    }
  });
  $("main").addEventListener("input", (e) => { if (e.target.closest(".pw-step")) setLevel(byCode(e.target), e.target.value); });
  $("main").addEventListener("change", (e) => {
    if (e.target.closest(".pw-step")) e.target.value = level(byCode(e.target)) || "";
  });
  paint();
})();
