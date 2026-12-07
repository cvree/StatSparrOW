/* =====================================================================
   OWCS Comp Tracker — app/mapcomps.js
   One map's comps in a dialog over the Comps page (owner, 2026-12-07:
   "when someone clicks on one of these maps ... pop up view. Fun to
   interact with and easy to understand the highest level most recent
   comps. Do not make the user leave the page").

     P.mapComps.open(mapId, { asOf, from, region, label, from_el })
     P.mapComps.attach(getOpts)

   Three parts, all in the page's time range and region:
     Heroes      every hero seen in a line-up here; tap one or more to
                 keep only the games and comps that have them all
     Latest      the games on this map, both comps side by side, the
                 winner lit; Newest first, or Biggest matches first
                 (event x bracket weight, app/tierstats.js importance)
     Comps       the comps run here (app/compbook.js), Most run or
                 Winning most; tap a comp to see its latest games

   The open map lives in the URL hash (#cmap=<id>) so Back closes it and
   a link can open it. Nothing in it leaves the page: a game opens its
   series in the series dialog (app/seriesview.js) when that is loaded.
   ===================================================================== */
(function () {
  "use strict";
  const P = window.OWCS;
  const T = window.OWCS_SHEET_TIERS;
  const S = P && P.tierStats;
  const U = P && P.tierUI;
  const CB = P && P.compBook;
  if (!P || !T || !S || !U || !CB) return;
  const esc = P.esc;
  const pct = U.pct;
  const HASH = "#cmap=";
  const GAMES_FIRST = 4, GAMES_STEP = 6, COMPS_FIRST = 6, WIN_MIN = 3;

  let dlg = null, box = null, from = null, openKey = null, ctx = null, source = null;

  const X_ICON = '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" ' +
    'stroke-width="2.2" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>';
  const plural = (k, w) => k + " " + w + (k === 1 ? "" : "s");
  const name = (id) => U.teamName(id);
  const hasAll = (comp, picks) => !picks.length || (comp && picks.every((h) => comp.indexOf(h) >= 0));

  /* ------------------------------------------------------------- data */
  function gather(key, o) {
    const W = T.weights || {};
    const f = { asOf: o.asOf || (T.dates || {}).max, from: o.from || null, region: o.region || null, team: null, teams: T.teams || {} };
    const games = [];
    (T.maps || []).forEach((mp) => {
      if (mp.map !== key) return;
      const m = (T.matches || [])[mp.m];
      if (!m || !S.inScope(m, f)) return;
      const full = (s) => mp[s] && mp[s].c && mp[s].c.length === 5 && S.sideIn(m[s], m, f.region, f.teams);
      games.push({ mp: mp, m: m, imp: S.importance(m, W), a: full("a") ? mp.a.c : null, b: full("b") ? mp.b.c : null });
    });
    const book = CB.build(T, { asOf: o.asOf || null, from: o.from || null, region: o.region || null, map: key, minMaps: 1, sort: "played" });
    /* Heroes seen in any recorded line-up here, most seen first. */
    const seen = new Map();
    book.all.forEach((c) => c.heroes.forEach((h) => seen.set(h, (seen.get(h) || 0) + c.n)));
    return { games: games, comps: book.all, seen: seen, total: games.length };
  }

  /* ---------------------------------------------------------- drawing */
  const seg = (k, val, opts) => '<div class="seg mc-seg" role="group">' + opts.map((x) =>
    '<button type="button" data-mc-' + k + '="' + x[0] + '" aria-pressed="' + (val === x[0]) + '">' + esc(x[1]) + "</button>").join("") + "</div>";

  function head(key, D) {
    const art = P.mapArt ? P.mapArt(key) : null;
    const info = P.mapInfo(key) || {};
    const o = ctx.opts;
    const where = [o.label, o.region ? (U.REGION_SHORT[o.region] || o.region) : ""].filter(Boolean).join(" · ");
    const stat = (v, k) => '<span class="hv-stat"><b>' + v + "</b><i>" + k + "</i></span>";
    const top = D.comps.slice().sort((a, b) => b.n - a.n)[0];
    return '<div class="mv__bar"><button type="button" class="sv__x mv__x" data-mc-close aria-label="Close">' + X_ICON + "</button></div>" +
      '<header class="mv__head mc__head"' + (art ? " style=\"background-image:url('" + esc(art) + "')\"" : "") + ">" +
      '<span class="hm-map__mode">' + (P.modeIcon ? P.modeIcon(info.mode, 18) : "") + esc(info.mode || "") + "</span>" +
      '<h2 class="mv__title" id="mc-title">' + esc(U.mapName(key)) + "</h2>" +
      '<p class="hv__stats">' + stat(D.total, "played") + stat(D.comps.length, D.comps.length === 1 ? "comp" : "comps") +
        (top && top.n > 1 ? stat("×" + top.n, "top comp") : "") + "</p>" +
      (where ? '<p class="mv__sub">' + esc(where) + "</p>" : "") +
      "</header>";
  }

  function heroPicker(D) {
    if (!D.seen.size) return "";
    const picks = ctx.picks;
    const byRole = U.ROLE_ORDER.map((role) => {
      const ids = Array.from(D.seen.keys()).filter((h) => P.hero(h).role === role)
        .sort((a, b) => D.seen.get(b) - D.seen.get(a) || P.hero(a).name.localeCompare(P.hero(b).name));
      if (!ids.length) return "";
      return '<div class="mc-heroes__role" data-role="' + esc(role) + '"><span class="mc-heroes__k">' + esc(role) + "</span>" +
        '<span class="mc-heroes__list">' + ids.map((h) => {
          const x = P.hero(h);
          const on = picks.indexOf(h) >= 0;
          return '<button type="button" class="mc-hero" data-mc-hero="' + esc(h) + '" aria-pressed="' + on + '" title="' +
            esc(x.name + ": in " + plural(D.seen.get(h), "line-up")) + '">' + P.heroFace(x, 34) + "</button>";
        }).join("") + "</span></div>";
    }).join("");
    return '<section class="mc-sec mc-heroes"><h3 class="mv-sec__h">Pick heroes' +
      (picks.length ? ' <button type="button" class="mc-clear" data-mc-clear>Clear ' + picks.length + " ✕</button>" : "") + "</h3>" +
      '<div class="mc-heroes__grid">' + byRole + "</div></section>";
  }

  function side(g, s) {
    const m = g.m, mp = g.mp, comp = g[s];
    const won = mp.w === s, lost = mp.w && !won;
    const bans = ((mp[s] || {}).bn || []).map((h) => '<span class="sv-ban" title="' + esc(P.hero(h).name) + ' banned">' +
      P.heroFace(P.hero(h), 24) + "</span>").join("");
    const hit = (h) => ctx.picks.indexOf(h) >= 0;
    return '<div class="mc-side"' + (won ? " data-won" : lost ? " data-lost" : "") + ">" +
      '<span class="mc-side__team"><span class="mc-side__mark">' + P.teamMark(m[s], 22) + "</span>" +
        '<span class="mc-side__name">' + esc(name(m[s])) + "</span>" + (won ? '<span class="mc-win">Win</span>' : "") + "</span>" +
      (comp ? '<span class="faces mc-side__faces">' + U.byRole(comp).map((id) => {
        const h = P.hero(id);
        return '<span class="faces__one"' + (hit(id) ? " data-hit" : "") + ' title="' + esc(h.name) + '" data-role="' + esc(h.role || "") +
          '" style="--px:36px">' + P.heroFace(h, 36) + "</span>";
      }).join("") + "</span>" : '<span class="dim small mc-side__none">No line-up recorded</span>') +
      '<span class="mc-side__bans">' + bans + "</span></div>";
  }

  function gamesSection(D) {
    const picks = ctx.picks;
    let list = D.games.filter((g) => (g.a || g.b) && (hasAll(g.a, picks) || hasAll(g.b, picks)));
    const newest = (x, y) => String(y.m.d).localeCompare(String(x.m.d)) || (y.mp.m - x.mp.m) || ((y.mp.o || 0) - (x.mp.o || 0));
    list = list.sort(ctx.gsort === "big" ? (x, y) => y.imp - x.imp || newest(x, y) : newest);
    const shown = list.slice(0, ctx.gshown);
    const row = (g, i) => '<li class="mc-game" style="--i:' + i + '">' +
      '<div class="mc-game__top"><span class="mc-game__ev">' + esc(U.matchLabel(g.m)) + "</span>" +
        '<span class="mc-game__when">' + esc(U.fmtDate(g.m.d)) + "</span></div>" +
      side(g, "a") + side(g, "b") +
      (P.seriesView ? '<button type="button" class="mc-game__open" data-mc-series="' + g.mp.m + '" data-focus="' + esc(g.mp.id) + '">Whole series →</button>' : "") +
      "</li>";
    const body = list.length
      ? '<ol class="mc-games">' + shown.map(row).join("") + "</ol>" +
        (list.length > shown.length ? '<button type="button" class="btn btn--ghost btn--sm mv-more" data-mc-more="games">Show ' +
          Math.min(GAMES_STEP, list.length - shown.length) + " more</button>" : "")
      : '<p class="dim small">' + (picks.length ? "No game here had all of those heroes on one side." : "No line-ups recorded on this map in this range.") + "</p>";
    return '<section class="mc-sec"><div class="mc-sec__hd"><h3 class="mv-sec__h">Latest games' +
      ' <span class="mv-sec__note">' + plural(list.length, "game") + "</span></h3>" +
      seg("gsort", ctx.gsort, [["new", "Newest"], ["big", "Biggest matches"]]) + "</div>" + body + "</section>";
  }

  function compsSection(D) {
    const picks = ctx.picks;
    let list = D.comps.filter((c) => hasAll(c.heroes, picks));
    if (ctx.csort === "win") list = list.filter((c) => c.n >= WIN_MIN).sort((a, b) => b.adjWin - a.adjWin || b.n - a.n);
    else list = list.sort((a, b) => b.n - a.n || b.adjWin - a.adjWin || a.key.localeCompare(b.key));
    const shown = ctx.allComps ? list : list.slice(0, COMPS_FIRST);
    const topN = list.reduce((mx, c) => Math.max(mx, c.n), 1);
    const row = (c, i) => {
      const open = ctx.openComp === c.key;
      const w = c.decided ? Math.round(c.adjWin * 100) : null;
      const teams = c.teams.slice(0, 3).map((t) => esc(name(t.id))).join(", ");
      const games = open ? '<ol class="mc-comp__games">' + c.games.slice(0, 4).map((g) =>
        '<li><b class="mc-res" data-res="' + (g.res === 1 ? "w" : g.res === 0 ? "l" : "") + '">' + (g.res === 1 ? "W" : g.res === 0 ? "L" : "–") + "</b>" +
        "<span>" + esc(name(g.team)) + ' <span class="dim">vs</span> ' + esc(name(g.opp)) + "</span>" +
        '<span class="dim small">' + esc([U.matchLabel((T.matches || [])[g.match]), U.fmtDate(g.d)].filter(Boolean).join(" · ")) + "</span>" +
        (g.oppComp ? '<span class="mc-comp__opp" title="What the other team ran">' + U.faces(U.byRole(g.oppComp), 22) + "</span>" : "<span></span>") +
        "</li>").join("") + "</ol>" : "";
      return '<li class="mc-comp" style="--i:' + i + '"' + (open ? " data-open" : "") + ">" +
        '<button type="button" class="mc-comp__btn" data-mc-comp="' + esc(c.key) + '" aria-expanded="' + open + '">' +
          '<span class="mc-comp__rank">' + (i + 1) + "</span>" +
          '<span class="mc-comp__faces">' + U.faces(U.byRole(c.heroes), 40) + "</span>" +
          '<span class="mc-comp__n"><b>×' + c.n + "</b>" +
            '<span class="mc-comp__used" aria-hidden="true"><span style="width:' + (c.n / topN * 100).toFixed(1) + '%"></span></span></span>' +
          '<span class="mc-comp__rec"><b>' + c.wins + "–" + c.losses + "</b>" +
            (w != null ? '<i data-dir="' + (w > 52 ? "up" : w < 48 ? "down" : "flat") + '" title="Win rate adjusted for opponent strength and stage">' + pct(c.adjWin) + "</i>" : "") + "</span>" +
          '<span class="mc-comp__who small">' + teams + (c.last ? ' <span class="dim">· ' + esc(U.fmtDate(c.last)) + "</span>" : "") + "</span>" +
          '<span class="mc-comp__chev" aria-hidden="true">▾</span>' +
        "</button>" + games + "</li>";
    };
    const empty = picks.length ? "No comp here had all of those heroes."
      : ctx.csort === "win" ? "No comp was run " + WIN_MIN + "+ times here in this range." : "No line-ups recorded on this map in this range.";
    return '<section class="mc-sec"><div class="mc-sec__hd"><h3 class="mv-sec__h">Comps run here' +
      ' <span class="mv-sec__note">' + plural(list.length, "comp") + "</span></h3>" +
      seg("csort", ctx.csort, [["played", "Most run"], ["win", "Winning most"]]) + "</div>" +
      (list.length ? '<ol class="mc-comps">' + shown.map(row).join("") + "</ol>" +
        (list.length > COMPS_FIRST ? '<button type="button" class="btn btn--ghost btn--sm mv-more" data-mc-more="comps">' +
          (ctx.allComps ? "Show the top " + COMPS_FIRST + " only" : "Show all " + list.length + " comps") + "</button>" : "")
        : '<p class="dim small">' + empty + "</p>") + "</section>";
  }

  function render() {
    const D = ctx.data;
    return head(ctx.key, D) +
      '<div class="mv__body mc__body">' + heroPicker(D) + gamesSection(D) + compsSection(D) + "</div>";
  }

  function redraw() {
    const top = box.scrollTop;
    box.innerHTML = render();
    box.scrollTop = top;
  }

  /* ------------------------------------------------------------ dialog */
  function ensure() {
    if (dlg) return;
    dlg = document.createElement("dialog");
    dlg.className = "sv mv mc";
    dlg.setAttribute("aria-labelledby", "mc-title");
    dlg.innerHTML = '<div class="sv__box mv__box mc__box" tabindex="-1"></div>';
    box = dlg.firstChild;
    document.body.appendChild(dlg);
    dlg.addEventListener("click", (e) => {
      if (e.target === dlg || e.target.closest("[data-mc-close]")) { requestClose(); return; }
      const t = e.target.closest("[data-mc-hero],[data-mc-clear],[data-mc-gsort],[data-mc-csort],[data-mc-more],[data-mc-comp],[data-mc-series]");
      if (!t) return;
      const d = t.dataset;
      if (d.mcSeries != null) {
        if (P.seriesView) P.seriesView.open(Number(d.mcSeries), { from: t, focus: d.focus });
        return;
      }
      if (d.mcHero) {
        const i = ctx.picks.indexOf(d.mcHero);
        if (i >= 0) ctx.picks.splice(i, 1); else ctx.picks.push(d.mcHero);
        ctx.gshown = GAMES_FIRST; ctx.openComp = null;
      } else if (d.mcClear != null) { ctx.picks = []; ctx.gshown = GAMES_FIRST; }
      else if (d.mcGsort) { ctx.gsort = d.mcGsort; ctx.gshown = GAMES_FIRST; }
      else if (d.mcCsort) { ctx.csort = d.mcCsort; ctx.openComp = null; }
      else if (d.mcMore === "games") ctx.gshown += GAMES_STEP;
      else if (d.mcMore === "comps") ctx.allComps = !ctx.allComps;
      else if (d.mcComp) ctx.openComp = ctx.openComp === d.mcComp ? null : d.mcComp;
      const focusSel = d.mcHero ? '[data-mc-hero="' + d.mcHero + '"]' : d.mcComp ? '[data-mc-comp="' + d.mcComp + '"]'
        : d.mcGsort ? '[data-mc-gsort="' + d.mcGsort + '"]' : d.mcCsort ? '[data-mc-csort="' + d.mcCsort + '"]' : null;
      redraw();
      const back = focusSel && box.querySelector(focusSel);
      if (back) back.focus({ preventScroll: true });
    });
    dlg.addEventListener("cancel", (e) => { e.preventDefault(); requestClose(); });
    window.addEventListener("popstate", () => {
      const k = keyFromHash();
      if (!k && dlg.open) shut();
      else if (k && k !== openKey && source) show(k, source());
    });
  }

  const keyFromHash = () => (location.hash.indexOf(HASH) === 0 ? decodeURIComponent(location.hash.slice(HASH.length)) : null);

  function show(key, opts) {
    opts = opts || {};
    if (!key || !P.mapInfo(key)) return false;
    const data = gather(key, opts);
    if (!data.total) return false;
    ensure();
    if (opts.el) from = opts.el;
    openKey = key;
    ctx = { key: key, opts: opts, data: data, picks: [], gsort: "new", csort: "played",
      gshown: GAMES_FIRST, allComps: false, openComp: null };
    box.innerHTML = render();
    box.scrollTop = 0;
    if (!dlg.open) dlg.showModal();
    box.focus({ preventScroll: true });
    return true;
  }

  function shut() {
    if (!dlg || !dlg.open) return;
    openKey = null;
    dlg.close();
    if (from && from.isConnected) from.focus({ preventScroll: true });
    from = null;
  }

  function requestClose() {
    if (history.state && history.state.mc) history.back();      /* popstate shuts it */
    else {
      shut();
      if (keyFromHash()) history.replaceState(history.state, "", location.pathname + location.search);
    }
  }

  function open(key, opts) {
    if (!show(key, opts)) return false;
    const h = HASH + encodeURIComponent(key);
    if (location.hash === h) return true;
    if (history.state && history.state.mc) history.replaceState({ mc: key }, "", h);
    else history.pushState({ mc: key }, "", h);
    return true;
  }

  /* The page says where its window comes from, so a shared #cmap= link
     (or Forward) opens the map straight away. */
  function attach(getOpts) {
    source = getOpts;
    const k = keyFromHash();
    if (k && !show(k, getOpts())) history.replaceState(history.state, "", location.pathname + location.search);
  }

  P.mapComps = { open: open, attach: attach };
})();
