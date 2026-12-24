/* =====================================================================
   OWCS Comp Tracker — app/page-fights.js
   Fight maps (fights.html): where teams stand when they fight, on each
   point of a map, at each stage of the round. The data and the floor
   plans come from pipeline/fightmap/build.py.

   Every fight weighs the same: its positions share a weight of one, so a
   long fight does not drown out a short one.

   State: ?map=nepal&point=A&stage=first&team=<id>
   ===================================================================== */
(function () {
  "use strict";
  const P = window.OWCS;
  const D = window.OWCS_FIGHT_MAPS;
  if (!P || !D) return;
  const esc = P.esc;
  const $ = (id) => document.getElementById(id);

  const STAGES = [["all", "All"], ["first", "First fight"], ["held", "Point held"], ["seventy", "70%+"], ["last", "Overtime"]];
  const STAGE_NAME = { first: "First fight", neutral: "Open point", held: "Point held", seventy: "70%+", last: "Overtime" };
  const maps = Object.keys(D.maps);
  const state = {
    map: maps.indexOf(P.qs("map")) >= 0 ? P.qs("map") : maps[0],
    point: null,
    stage: STAGES.some((s) => s[0] === P.qs("stage")) ? P.qs("stage") : "all",
    team: P.qs("team") || "",
    focus: -1,
  };
  const M = () => D.maps[state.map];
  const points = () => Object.keys(M().points).sort();
  state.point = points().indexOf(P.qs("point")) >= 0 ? P.qs("point") : points()[0];

  const teamOf = (f, side) => side === null ? null : M().games[f.g].teams[side];
  const nameOf = (f, side) => {
    const g = M().games[f.g];
    const t = g.teams[side] && P.team(g.teams[side]);
    return t ? t.name : g.names[side] || "Unknown";
  };

  /* A team filter means "fights where this team held the point". Nobody
     holds it in a first fight, so there it means "this team played". */
  const mine = (f) => !state.team || (f.held === null ? M().games[f.g].teams.indexOf(state.team) >= 0
    : teamOf(f, f.held) === state.team);
  const shown = () => M().fights.filter((f) => f.p === state.point &&
    (state.stage === "all" || f.s === state.stage) && mine(f));

  /* -------------------------------------------------------- controls */
  function bar() {
    const seg = (key, items, label) => '<div class="seg" role="group" aria-label="' + label + '">' + items.map((x) =>
      '<button type="button" data-k="' + key + '" data-v="' + x[0] + '" aria-pressed="' + (state[key] === x[0]) + '">' +
      esc(x[1]) + "</button>").join("") + "</div>";
    const ids = new Set();
    M().games.forEach((g) => g.teams.forEach((t) => t && ids.add(t)));
    const teams = Array.from(ids).map((id) => [id, (P.team(id) || {}).name || id]).sort((a, b) => a[1].localeCompare(b[1]));
    $("fm-bar").innerHTML =
      (maps.length > 1 ? '<select class="input fm-sel" data-k="map" aria-label="Map">' + maps.map((m) =>
        '<option value="' + m + '"' + (m === state.map ? " selected" : "") + ">" + esc(P.mapInfo(m).name) + "</option>").join("") + "</select>"
        : '<strong class="fm-name">' + esc(P.mapInfo(state.map).name) + "</strong>") +
      seg("point", points().map((p) => [p, "Point " + p]), "Point") +
      seg("stage", STAGES, "Stage of the round") +
      '<select class="input fm-sel" data-k="team" aria-label="Point held by"><option value="">Held by any team</option>' + teams.map((t) =>
        '<option value="' + esc(t[0]) + '"' + (t[0] === state.team ? " selected" : "") + ">Held by " + esc(t[1]) + "</option>").join("") + "</select>";
  }

  /* ------------------------------------------------------------ heat */
  const N = 160;                 // grid the heat is worked out on
  const SPREAD = 3.6;            // radius of one position, in grid cells
  /* navy → lead blue → mint → ice */
  const RAMP = [[0, 7, 26, 45, 0], [.12, 20, 82, 160, 90], [.4, 33, 143, 254, 190], [.75, 46, 232, 189, 225], [1, 245, 249, 252, 245]];
  function colour(v) {
    let i = 1;
    while (i < RAMP.length - 1 && v > RAMP[i][0]) i++;
    const a = RAMP[i - 1], b = RAMP[i], k = Math.max(0, Math.min(1, (v - a[0]) / (b[0] - a[0])));
    return [1, 2, 3, 4].map((j) => a[j] + (b[j] - a[j]) * k);
  }
  function grid(fights) {
    const g = new Float32Array(N * N);
    const r = Math.ceil(SPREAD * 3);
    fights.forEach((f) => f.at.forEach((p) => {
      const x = p[0] / D.size * N, y = p[1] / D.size * N, w = 1 / f.at.length;
      for (let j = Math.max(0, Math.floor(y - r)); j < Math.min(N, y + r); j++) {
        for (let i = Math.max(0, Math.floor(x - r)); i < Math.min(N, x + r); i++) {
          g[j * N + i] += w * Math.exp(-((i - x) * (i - x) + (j - y) * (j - y)) / (2 * SPREAD * SPREAD));
        }
      }
    }));
    return g;
  }
  function paint(fights) {
    const cv = $("fm-heat");
    if (!cv) return;
    const g = grid(fights);
    let top = 0, at = 0;
    g.forEach((v, i) => { if (v > top) { top = v; at = i; } });
    const small = document.createElement("canvas");
    small.width = small.height = N;
    const cx = small.getContext("2d"), im = cx.createImageData(N, N);
    if (top) g.forEach((v, i) => { colour(v / top).forEach((c, k) => { im.data[i * 4 + k] = c; }); });
    cx.putImageData(im, 0, 0);
    const out = cv.getContext("2d");
    out.clearRect(0, 0, cv.width, cv.height);
    out.imageSmoothingQuality = "high";
    out.drawImage(small, 0, 0, cv.width, cv.height);
    const peak = $("fm-peak");
    const show = top > 0 && fights.length > 1;
    peak.hidden = !show;
    if (show) {
      peak.style.left = ((at % N) + .5) / N * 100 + "%";
      peak.style.top = (Math.floor(at / N) + .5) / N * 100 + "%";
    }
  }
  function dots() {
    const f = M().fights[state.focus];
    $("fm-dots").innerHTML = !f ? "" : f.at.map((p) =>
      '<circle cx="' + p[0] + '" cy="' + p[1] + '" r="9" class="fm-dot fm-dot--' + (p[2] ? "b" : "a") + '"/>').join("");
    document.querySelectorAll(".fm-row").forEach((el) => el.classList.toggle("is-on", +el.dataset.i === state.focus));
  }

  /* ------------------------------------------------------------ page */
  function render() {
    const fs = shown(), placed = fs.filter((f) => f.at.length);
    const pt = M().points[state.point];
    const name = P.mapInfo(state.map).name + " " + state.point;
    if (!placed.length) {
      P.mount("fm-map", P.empty("◎", "No fights here", "Pick another stage or team."));
    } else {
      $("fm-map").innerHTML = '<div class="fm-stage" role="img" aria-label="' + esc("Heat map of " + placed.length + " fights on " + name) + '">' +
        '<canvas id="fm-heat" width="800" height="800"></canvas>' +
        '<img src="' + esc(pt.img) + '" alt="" width="1000" height="1000" decoding="async">' +
        '<svg id="fm-dots" viewBox="0 0 ' + D.size + " " + D.size + '" aria-hidden="true"></svg>' +
        '<span id="fm-peak" class="fm-peak" hidden><i></i><b>Most fought</b></span></div>' +
        '<div class="fm-key"><span>Fewer fights</span><i></i><span>More</span></div>';
      paint(placed);
    }

    const held = fs.filter((f) => f.held !== null && f.won !== null);
    const kept = held.filter((f) => f.won === f.held).length;
    const stat = (v, k) => '<div class="fm-stat"><b>' + v + "</b><span>" + k + "</span></div>";
    $("fm-stats").innerHTML = '<div class="fm-stats">' +
      stat(fs.length, fs.length === 1 ? "fight" : "fights") +
      stat(placed.length, "on the map") +
      stat(held.length ? Math.round(kept / held.length * 100) + "%" : "—", "won by the team on point") + "</div>";

    $("fm-list").innerHTML = '<ol class="fm-list">' + fs.map((f) => {
      const i = M().fights.indexOf(f), g = M().games[f.g];
      const team = (s) => '<span class="fm-team' + (f.won === s ? " is-win" : "") + '">' +
        '<i class="fm-mark">' + (g.teams[s] ? P.teamMark(g.teams[s], 20) : "") + "</i><span>" + esc(nameOf(f, s)) +
        "</span><small>" + f.pct[s] + "%</small><em>" + f.lost[1 - s] + (f.lost[1 - s] === 1 ? " kill" : " kills") + "</em></span>";
      return '<li class="fm-row" data-i="' + i + '"><button type="button" class="fm-row__b" data-i="' + i + '"' + (f.at.length ? "" : " disabled") + ">" +
        '<span class="fm-row__s">' + STAGE_NAME[f.s] + "</span>" +
        '<span class="fm-row__t">' + team(0) + team(1) + "</span></button>" +
        '<a class="btn btn--quiet btn--sm" target="_blank" rel="noopener" href="https://www.twitch.tv/videos/' + esc(g.video) +
        "?t=" + Math.max(0, f.t - 8) + 's" aria-label="' + esc("Watch " + nameOf(f, 0) + " against " + nameOf(f, 1) + ", " + STAGE_NAME[f.s]) + '">▶ Watch</a></li>';
    }).join("") + "</ol>";
    dots();
  }
  function url() {
    const q = new URLSearchParams();
    if (maps.length > 1) q.set("map", state.map);
    q.set("point", state.point);
    if (state.stage !== "all") q.set("stage", state.stage);
    if (state.team) q.set("team", state.team);
    history.replaceState(null, "", "?" + q.toString());
  }
  function set(k, v) {
    state[k] = v;
    state.focus = -1;
    if (k === "map") state.point = points()[0];
    bar(); render(); url();
    const back = document.querySelector('#fm-bar button[data-k="' + k + '"][data-v="' + v + '"], #fm-bar select[data-k="' + k + '"]');
    if (back) back.focus({ preventScroll: true });
  }

  $("fm-bar").addEventListener("click", (e) => { const b = e.target.closest("button[data-k]"); if (b) set(b.dataset.k, b.dataset.v); });
  $("fm-bar").addEventListener("change", (e) => { if (e.target.dataset.k) set(e.target.dataset.k, e.target.value); });
  $("fm-list").addEventListener("click", (e) => {
    const b = e.target.closest(".fm-row__b");
    if (!b) return;
    state.focus = state.focus === +b.dataset.i ? -1 : +b.dataset.i;
    dots();
    /* On a phone the map is above the list, out of sight. */
    if (state.focus >= 0 && P.media("(max-width: 900px)").matches) $("fm-map").scrollIntoView({ block: "center" });
  });
  bar();
  render();
})();
