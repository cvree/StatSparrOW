/* =====================================================================
   OWCS Comp Tracker — app/povfeed.js
   The home page's "Player POVs": ObsSojourn's newest uploads, one video
   per player per series, grouped by series, newest first. Each
   tile opens that player's POV on YouTube.

   Data: assets/data/pov_vods.v1.js (window.OWCS_POV_VODS), refreshed by
   pipeline/pov_feed.py from the channel's public feed. Titles read

       [ Player ] Tagline | Team A vs Team B | Event

   Only OWCS series are shown; the channel also posts collegiate and
   other events, which the "All on YouTube" link still reaches.

   Four filters over the list (owner, 2026-12-07): hero, player, team and
   tournament, combined. Their options are only what the videos hold; a
   video's heroes come from the spreadsheet's per-player listings
   (pipeline/pov_heroes.py, `heroes` on each video). Newest first, with
   the count of videos that match.
   ===================================================================== */
(function () {
  "use strict";
  const P = window.OWCS;
  const DATA = window.OWCS_POV_VODS;
  if (!P) return;
  const esc = P.esc;
  const PAGE = 4;                       /* series per page */
  const OWCS = /\bOWCS\b|World Finals|Midseason|Champions Clash/i;
  const TITLE = /^\s*\[\s*([^\]]+?)\s*\]\s*(.*?)\s*\|\s*(.+?)\s+vs\.?\s+(.+?)\s*\|\s*(.+?)\s*$/i;

  /* ----------------------------------------------------- team lookup */
  const norm = (s) => String(s || "").toLowerCase().replace(/^the\s+/, "").replace(/[^a-z0-9]/g, "");
  /* Looser key for titles typed by hand: "Risk" is "Team Risk", "Gatos
     Guappos" is "Gatos Guapos". Drops a leading/trailing "team",
     "esports" or "gaming" and doubled letters. */
  const loose = (s) => norm(s).replace(/^team|team$|esports$|gaming$/g, "").replace(/(.)\1+/g, "$1");
  let names = null;
  const looseNames = new Map();
  function teamId(name) {
    if (!names) {
      names = new Map();
      const T = window.OWCS_SHEET_TIERS;
      if (T && T.teams) Object.keys(T.teams).forEach((id) => {
        const row = T.teams[id];
        const nm = Array.isArray(row) ? row[0] : row && row.name;
        names.set(norm(nm), id);
        if (!looseNames.has(loose(nm))) looseNames.set(loose(nm), id);
      });
      ((P.pub && P.pub.teams) || []).forEach((t) => {
        if (t && t.id) {
          names.set(norm(t.name), t.id); if (t.code) names.set(norm(t.code), t.id);
          looseNames.set(loose(t.name), t.id);
        }
      });
    }
    return names.get(norm(name)) || (loose(name) && looseNames.get(loose(name))) || null;
  }

  /* ------------------------------------------------------- grouping */
  function series() {
    const vids = (DATA && DATA.videos) || [];
    const groups = new Map();
    vids.forEach((v) => {
      const m = TITLE.exec(v.title || "");
      if (!m) return;
      const ev = m[5];
      if (!OWCS.test(ev)) return;
      const key = norm(m[3]) + "|" + norm(m[4]) + "|" + norm(ev);
      let g = groups.get(key);
      if (!g) groups.set(key, g = { a: m[3], b: m[4], event: ev, latest: "", povs: [] });
      g.povs.push({ id: v.id, player: m[1], tag: m[2], published: v.published, duration: v.duration, series: v.series || null,
        heroes: (v.heroes || []).filter((h) => P.idx && P.idx.heroes && P.idx.heroes.has(h)) });
      if ((v.published || "") > g.latest) g.latest = v.published || "";
    });
    const out = Array.from(groups.values());
    out.forEach((g) => g.povs.sort((x, y) => x.player.localeCompare(y.player, undefined, { sensitivity: "base" })));
    /* Newest first (owner, 2026-12-07: the list says "Newest first"; it
       used to put the highest event level first). */
    out.forEach((g) => { g.level = level(g.event); });
    return out.sort((x, y) => (y.latest > x.latest ? 1 : y.latest < x.latest ? -1 : 0));
  }
  function level(ev) {
    const e = String(ev || "");
    if (/World Finals/i.test(e)) return 6;
    if (/Champions Clash|Midseason|Major/i.test(e)) return 5;
    if (/Grand Final/i.test(e)) return 4;
    if (/Playoff|Final|Third Place|Bracket/i.test(e)) return 3;
    if (/Group|Stage|Swiss|Regular/i.test(e)) return 2;
    return 1;
  }

  /* -------------------------------------------------------- drawing */
  const fmtLen = (s) => {
    if (!s) return "";
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
    return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(sec).padStart(2, "0");
  };
  const day = (iso) => {
    const d = iso ? new Date(iso) : null;
    return d && !isNaN(d) ? d.toLocaleDateString("en-US", { month: "short", day: "numeric" }) : "";
  };

  /* The team's own name once the title's spelling is recognised: the
     uploader types names by hand ("The Gatos Guappos"). */
  const teamName = (name) => {
    const id = teamId(name);
    if (!id) return name;
    const row = ((window.OWCS_SHEET_TIERS || {}).teams || {})[id];
    return (P.team && (P.team(id) || {}).name) || (Array.isArray(row) ? row[0] : row && row.name) || name;
  };

  function team(raw) {
    const id = teamId(raw);
    const name = teamName(raw);
    const inner = '<span class="pv-team__logo">' + P.teamMark(id ? id : { id: name, name: name }, 28) + "</span>" +
      '<span class="pv-team__name">' + esc(name) + "</span>";
    return id
      ? '<a class="pv-team" href="team.html?id=' + encodeURIComponent(id) + '">' + inner + "</a>"
      : '<span class="pv-team">' + inner + "</span>";
  }

  function pov(p) {
    const url = "https://www.youtube.com/watch?v=" + encodeURIComponent(p.id);
    return '<li><a class="pv-pov" href="' + esc(url) + '" target="_blank" rel="noopener" title="' +
      esc(p.player + " — " + p.tag + " (opens YouTube)") + '">' +
      '<span class="pv-pov__thumb"><img src="https://i.ytimg.com/vi/' + esc(p.id) + '/mqdefault.jpg" alt="" width="320" height="180" loading="lazy" decoding="async">' +
        (p.duration ? '<span class="pv-pov__len mono">' + fmtLen(p.duration) + "</span>" : "") + "</span>" +
      '<span class="pv-pov__player">' + esc(p.player) + "</span>" +
      '<span class="pv-pov__tag">' + esc(p.tag) + "</span>" +
      "</a></li>";
  }

  /* The day the series was PLAYED. A POV goes up hours to days after its
     series (the Asia final of Nov 22 was posted on Nov 25), so the upload
     day is not the match day. pipeline/pov_heroes.py names each video's
     series (`series`); its date comes from the series list. */
  function playedOn(g) {
    const T = window.OWCS_SHEET_TIERS;
    if (!T || !T.matches) return null;
    if (!T._byId) Object.defineProperty(T, "_byId", { value: new Map(T.matches.filter(Boolean).map((m) => [m.id, m])) });
    const ds = g.povs.map((p) => p.series && T._byId.get(p.series)).filter((m) => m && m.d).map((m) => m.d);
    return ds.length ? ds.sort().pop() : null;
  }
  const dayOf = (iso) => {
    const d = iso ? new Date(iso + "T12:00:00") : null;
    return d && !isNaN(d) ? d.toLocaleDateString("en-US", { month: "short", day: "numeric" }) : "";
  };

  function card(g) {
    const played = playedOn(g);
    const when = played ? dayOf(played) : (g.latest ? day(g.latest) : "");
    return '<article class="pv-series">' +
      '<header class="pv-series__head">' +
        team(g.a) + '<span class="pv-series__vs">vs</span>' + team(g.b) +
        '<span class="pv-series__ev dim small">' + esc(g.event) + (when ? " · " + esc(when) : "") + "</span>" +
      "</header>" +
      '<ul class="pv-povs">' + g.povs.map(pov).join("") + "</ul>" +
      "</article>";
  }

  /* ------------------------------------------------------- filters */
  const F = { hero: "", player: "", team: "", event: "" };
  const KEYS = [["hero", "All Heroes"], ["player", "All Players"], ["team", "All Teams"], ["event", "All Tournaments"]];
  const keyOf = { player: (x) => norm(x), team: (x) => teamId(x) || norm(x), event: (x) => norm(x) };
  const ci = (a, b) => a.localeCompare(b, undefined, { sensitivity: "base" });

  /* Every value the videos hold, for each menu. */
  function options(all) {
    const heroes = new Map(), players = new Map(), teams = new Map(), events = new Map();
    all.forEach((g) => {
      [g.a, g.b].forEach((t) => { const k = keyOf.team(t); if (!teams.has(k)) teams.set(k, teamName(t)); });
      if (!events.has(keyOf.event(g.event))) events.set(keyOf.event(g.event), g.event);
      g.povs.forEach((p) => {
        if (!players.has(keyOf.player(p.player))) players.set(keyOf.player(p.player), p.player);
        p.heroes.forEach((h) => heroes.set(h, P.hero(h).name));
      });
    });
    const sorted = (m) => Array.from(m.entries()).sort((x, y) => ci(x[1], y[1]));
    /* tournaments in list order: the newest first */
    return { hero: sorted(heroes), player: sorted(players), team: sorted(teams), event: Array.from(events.entries()) };
  }

  const keep = (g, p) => (!F.hero || p.heroes.indexOf(F.hero) >= 0) &&
    (!F.player || keyOf.player(p.player) === F.player) &&
    (!F.team || keyOf.team(g.a) === F.team || keyOf.team(g.b) === F.team) &&
    (!F.event || keyOf.event(g.event) === F.event);

  function filtered(all) {
    return all.map((g) => Object.assign({}, g, { povs: g.povs.filter((p) => keep(g, p)) })).filter((g) => g.povs.length);
  }

  function barHtml(all) {
    const o = options(all);
    return '<div class="pv-filters" role="group" aria-label="Filter player POVs">' + KEYS.map((k) => {
      const opts = o[k[0]];
      if (F[k[0]] && !opts.some((x) => x[0] === F[k[0]])) F[k[0]] = "";
      return '<label class="pv-filter"><span class="visually-hidden">' + esc(k[1].replace(/^All /, "")) + "</span>" +
        '<select class="pv-select" data-pv="' + k[0] + '"><option value="">' + esc(k[1]) + "</option>" +
        opts.map((x) => '<option value="' + esc(x[0]) + '"' + (F[k[0]] === x[0] ? " selected" : "") + ">" + esc(x[1]) + "</option>").join("") +
        "</select></label>";
    }).join("") + "</div>" +
      '<p class="pv-count" id="pov-count" aria-live="polite"></p><div id="pov-list"></div>';
  }

  let shown = PAGE;
  function renderList(all) {
    const list = document.getElementById("pov-list");
    if (!list) return;
    const rows = filtered(all);
    const n = rows.reduce((m, g) => m + g.povs.length, 0);
    const count = document.getElementById("pov-count");
    if (count) count.textContent = "Newest first · " + n + " video" + (n === 1 ? "" : "s");
    if (!rows.length) {
      list.innerHTML = '<div class="pv-empty">' + P.empty("◇", "No videos match", "Try fewer filters.") +
        '<button type="button" class="btn btn--ghost" data-pv-clear>Clear filters</button></div>';
      return;
    }
    const left = rows.length - Math.min(shown, rows.length);
    list.innerHTML = '<div class="pv-list">' + rows.slice(0, shown).map(card).join("") + "</div>" +
      (left > 0 ? '<div class="row u-mt-5"><button type="button" class="btn btn--ghost" id="pov-more">Show ' +
        Math.min(PAGE, left) + " more series</button></div>" : "");
  }

  function render() {
    const host = document.getElementById("pov");
    if (!host) return;
    const all = series();
    const ch = (DATA && DATA.channel) || {};
    /* the channel links live here, not in index.html, which names no
       third-party URL (pipeline/test_site.py) */
    const link = document.getElementById("pov-channel");
    if (link && ch.url && !link.firstChild) {
      link.outerHTML = '<a class="sec-link" href="' + esc(ch.url) + '" target="_blank" rel="noopener">All on YouTube →</a>';
      const lede = document.getElementById("pov-lede");
      if (lede) lede.innerHTML = "From " +
        '<a href="' + esc(ch.url) + '" target="_blank" rel="noopener">' + esc(ch.name || "ObsSojourn") + "</a>.";
    }
    if (!all.length) {
      host.innerHTML = P.empty("◇", "No player POVs yet",
        "ObsSojourn’s newest OWCS uploads appear here. " +
        (ch.url ? '<a href="' + esc(ch.url) + '" target="_blank" rel="noopener">See the channel →</a>' : ""));
      return;
    }
    host.innerHTML = barHtml(all);
    renderList(all);
    if (host.dataset.bound) return;
    host.dataset.bound = "1";
    host.addEventListener("change", (e) => {
      const k = e.target.dataset && e.target.dataset.pv;
      if (!k) return;
      F[k] = e.target.value;
      shown = PAGE;
      renderList(all);
    });
    host.addEventListener("click", (e) => {
      if (e.target.closest("#pov-more")) { shown += PAGE; renderList(all); return; }
      if (e.target.closest("[data-pv-clear]")) {
        Object.keys(F).forEach((k) => { F[k] = ""; });
        host.querySelectorAll("[data-pv]").forEach((s2) => { s2.value = ""; });
        shown = PAGE;
        renderList(all);
        const first = host.querySelector("[data-pv]");
        if (first) first.focus();
      }
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", render);
  else render();

  P.povFeed = { series: series, teamId: teamId, level: level, filtered: filtered, options: options, filters: F };
})();
