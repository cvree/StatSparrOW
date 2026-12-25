/* =====================================================================
   OWCS Comp Tracker — app/page-fights.js
   Fight maps (fights.html): where teams stand when they fight, on each
   point of a map, at each stage of the round. The data and the floor
   plans come from pipeline/fightmap/build.py.

   Every fight weighs the same: its positions share a weight of one, so a
   long fight does not drown out a short one.

   Opening a fight plays its VOD beside the map (fightvideo.js), and a
   marker follows the player on screen.

   State: ?map=nepal&point=A&stage=first&team=<id>&fight=<n>
   ===================================================================== */
(function () {
  "use strict";
  const P = window.OWCS;
  const D = window.OWCS_FIGHT_MAPS;
  if (!P || !D) return;
  const esc = P.esc;
  const $ = (id) => document.getElementById(id);

  /* The rail runs left to right the way a round does. Widths are shares of
     it; from/to are the holder's percent, or how far the payload has come,
     which places each fight's tick. */
  const RAILS = {
    control: { won: "Holders won", stages: [
      { id: "first", name: "First fight", w: 1.1 },
      { id: "held", name: "Point held", w: 2.6, from: 0, to: 70 },
      { id: "seventy", name: "70%+", w: 1.5, from: 70, to: 99 },
      { id: "last", name: "Overtime", w: 1.1 },
    ] },
    escort: { won: "Attack won", stages: [
      { id: "first", name: "First fight", w: 1.1 },
      { id: "leg1", name: "Checkpoint 1", w: 1.7, leg: 0 },
      { id: "leg2", name: "Checkpoint 2", w: 1.7, leg: 1 },
      { id: "leg3", name: "Final stretch", w: 1.5, leg: 2 },
      { id: "over", name: "Overtime", w: 1.1 },
    ] },
  };
  const maps = Object.keys(D.maps);
  const state = {
    map: maps.indexOf(P.qs("map")) >= 0 ? P.qs("map") : maps[0],
    point: null,
    stage: "all",
    team: P.qs("team") || "",
    focus: -1,
  };
  const M = () => D.maps[state.map];
  const escort = () => M().kind === "escort";
  const RAIL = () => RAILS[escort() ? "escort" : "control"];
  /* Each stage with the stretch it covers. */
  const STAGES = () => RAIL().stages.map((x) => {
    if (x.leg == null) return x;
    const at = [0].concat(M().checkpoints, 100);
    return Object.assign({ from: at[x.leg], to: at[x.leg + 1] }, x);
  });
  const stageName = (id) => (id === "neutral" ? "Open point" : (RAIL().stages.find((x) => x.id === id) || {}).name || "");
  if (STAGES().some((x) => x.id === P.qs("stage"))) state.stage = P.qs("stage");
  /* A point shows once its fights are on the plan. */
  const pointsOf = (m) => Object.keys(D.maps[m].points).sort().filter((k) => D.maps[m].fights.some((f) => f.p === k && f.at.length));
  const points = () => pointsOf(state.map);
  state.point = points().indexOf(P.qs("point")) >= 0 ? P.qs("point") : points()[0];
  const plan = () => M().points[state.point];

  const teamId = (f, side) => M().games[f.g].teams[side];
  const nameOf = (f, side) => {
    const g = M().games[f.g];
    const t = g.teams[side] && P.team(g.teams[side]);
    return t ? t.name : g.names[side] || "Unknown";
  };
  const mark = (f, side, px) => (teamId(f, side) ? P.teamMark(teamId(f, side), px) : "");
  const plays = (f) => !state.team || M().games[f.g].teams.indexOf(state.team) >= 0;
  const here = () => M().fights.filter((f) => f.p === state.point && plays(f));
  const shown = () => here().filter((f) => state.stage === "all" || f.s === state.stage);
  const plural = (n, one) => n + " " + one + (n === 1 ? "" : "s");

  /* ------------------------------------------------------ floor plan */
  /* On a phone the plan stands on its side, so it fills the screen. */
  const tall = () => P.media("(max-width: 700px)");
  const line = (q, close) => "M" + q.map((p) => p[0] + " " + p[1]).join("L") + (close ? "Z" : "");
  const lines = (qs, close) => qs.map((q) => line(q, close)).join("");
  function treads(s) {
    let d = "";
    if (s[4] === "h") for (let y = s[1]; y <= s[3]; y += 7) d += "M" + s[0] + " " + y + "H" + s[2];
    else for (let x = s[0]; x <= s[2]; x += 7) d += "M" + x + " " + s[1] + "V" + s[3];
    return d;
  }
  function floor(p) {
    return '<path class="fm-base" d="' + line(p.outer, true) + '" transform="translate(0 14)"/>' +
      '<path class="fm-floor" fill-rule="evenodd" d="' + line(p.outer, true) + lines(p.holes, true) + '"/>' +
      '<path class="fm-room" d="' + lines(p.rooms, true) + '"/>';
  }
  function walls(p) {
    const b = p.point, k = 22, way = p.route || [];
    const corner = (x, y, dx, dy) => "M" + (x + dx * k) + " " + y + "H" + x + "V" + (y + dy * k);
    return '<path class="fm-stair" d="' + p.stairs.map(treads).join("") + '"/>' +
      '<path class="fm-ledge" d="' + lines(p.ledges) + '"/>' +
      '<path class="fm-wall" d="' + lines(p.rooms, true) + lines(p.walls) + '"/>' +
      '<path class="fm-door" d="' + lines(p.doors) + '"/>' +
      '<path class="fm-edge" d="' + line(p.outer, true) + lines(p.holes, true) + '"/>' +
      p.props.map((q) => '<circle class="fm-prop" cx="' + q[0] + '" cy="' + q[1] + '" r="9"/>').join("") +
      p.packs.map((q) => '<path class="fm-pack" d="M' + (q[0] - 7) + " " + q[1] + "h14M" + q[0] + " " + (q[1] - 7) + 'v14"/>').join("") +
      '<path class="fm-spawn" d="' + lines(p.spawns) + '"/>' +
      (way.length ? '<path class="fm-way" d="' + line(way) + '"/>' : "") +
      (p.stops || []).map((q) => '<path class="fm-stop" d="M' + q[0] + " " + (q[1] - 15) + "l15 15l-15 15l-15 -15Z" + '"/>').join("") +
      (b ? '<path class="fm-obj" d="' + corner(b[0], b[1], 1, 1) + corner(b[2], b[1], -1, 1) + corner(b[0], b[3], 1, -1) + corner(b[2], b[3], -1, -1) + '"/>' : "");
  }

  /* ------------------------------------------------------------ heat */
  const CELL = 5;                // plan units per heat cell
  const SPREAD = 4.4;            // radius of one position, in cells
  /* clear → lead blue → mint → ice */
  const RAMP = [[0, 33, 143, 254, 0], [.06, 33, 143, 254, 40], [.3, 33, 143, 254, 190], [.62, 46, 232, 189, 225], [1, 245, 249, 252, 250]];
  function colour(v) {
    let i = 1;
    while (i < RAMP.length - 1 && v > RAMP[i][0]) i++;
    const a = RAMP[i - 1], b = RAMP[i], k = Math.max(0, Math.min(1, (v - a[0]) / (b[0] - a[0])));
    return [1, 2, 3, 4].map((j) => a[j] + (b[j] - a[j]) * k);
  }
  function heat(fights) {
    const w = Math.ceil(plan().size[0] / CELL), h = Math.ceil(plan().size[1] / CELL);
    const g = new Float32Array(w * h), r = Math.ceil(SPREAD * 3);
    fights.forEach((f) => f.at.forEach((p) => {
      const x = p[0] / CELL, y = p[1] / CELL, one = 1 / f.at.length;
      for (let j = Math.max(0, Math.floor(y - r)); j < Math.min(h, y + r); j++) {
        for (let i = Math.max(0, Math.floor(x - r)); i < Math.min(w, x + r); i++) {
          g[j * w + i] += one * Math.exp(-((i - x) * (i - x) + (j - y) * (j - y)) / (2 * SPREAD * SPREAD));
        }
      }
    }));
    const top = g.reduce((a, v) => (v > a ? v : a), 0);
    if (!top) return "";
    const cv = document.createElement("canvas");
    cv.width = w; cv.height = h;
    const cx = cv.getContext("2d"), im = cx.createImageData(w, h);
    g.forEach((v, i) => { colour(v / top).forEach((c, k) => { im.data[i * 4 + k] = c; }); });
    cx.putImageData(im, 0, 0);
    return '<image class="fm-heat" clip-path="url(#fm-clip)" width="' + w * CELL + '" height="' + h * CELL + '" preserveAspectRatio="none" href="' + cv.toDataURL() + '"/>';
  }

  /* ----------------------------------------------------------- track */
  /* One line per stretch on the same player: the broadcast cuts between
     players, and a cut is not a run. */
  function track(f) {
    const runs = [];
    f.at.forEach((p, i) => {
      const q = f.at[i - 1];
      const joined = q && q[2] === p[2] && p[3] - q[3] <= 1.1 && Math.hypot(p[0] - q[0], p[1] - q[1]) < 110;
      if (joined) runs[runs.length - 1].push(p); else runs.push([p]);
    });
    return runs;
  }
  function spot(f, t) {
    let hit = null;
    track(f).forEach((run) => {
      const end = run[run.length - 1], a = run[0][3], b = end[3];
      if (t < a - .3) return;
      if (t > b + .3) { hit = [end[0], end[1], end[2], true]; return; }     // last seen here
      let i = 1;
      while (i < run.length - 1 && run[i][3] < t) i++;
      const q = run[i - 1], p = run[i] || q;
      const k = p === q ? 0 : Math.max(0, Math.min(1, (t - q[3]) / (p[3] - q[3])));
      hit = [q[0] + (p[0] - q[0]) * k, q[1] + (p[1] - q[1]) * k, q[2]];
    });
    return hit;
  }
  function trail(f) {
    return track(f).map((run) => '<path class="fm-run fm-run--' + (run[0][2] ? "b" : "a") + '" d="' +
      (run.length > 1 ? line(run) : "M" + run[0][0] + " " + run[0][1] + "h.1") + '"/>').join("") +
      '<g id="fm-you" class="fm-you" hidden><circle r="21"/><circle r="9"/></g>';
  }
  function onTime(t) {
    const f = M().fights[state.focus], you = $("fm-you");
    if (!f || !you) return;
    const at = spot(f, t);
    you.toggleAttribute("hidden", !at);
    if (!at) return;
    you.setAttribute("transform", "translate(" + at[0].toFixed(1) + " " + at[1].toFixed(1) + ")");
    you.setAttribute("class", "fm-you fm-you--" + (at[2] ? "b" : "a") + (at[3] ? " is-past" : ""));
  }

  /* ------------------------------------------------------------- map */
  function draw() {
    const p = plan(), f = M().fights[state.focus], up = tall() && !f;
    const placed = shown().filter((x) => x.at.length);
    let box = [-16, 8, p.size[0] + 32, p.size[1] + 6];
    if (f) {
      /* Close in on this fight, never tighter than the point itself. */
      const xs = f.at.map((q) => q[0]), ys = f.at.map((q) => q[1]);
      const x0 = Math.min.apply(null, xs), x1 = Math.max.apply(null, xs), y0 = Math.min.apply(null, ys), y1 = Math.max.apply(null, ys);
      const w = Math.max(440, x1 - x0 + 160, (y1 - y0 + 160) * 16 / 9), h = w * 9 / 16;
      box = [(x0 + x1 - w) / 2, (y0 + y1 - h) / 2, w, h];
    }
    const turn = up ? ' transform="matrix(0 1 -1 0 ' + p.size[1] + ' 0)"' : "";
    if (up) box = [-14, -14, p.size[1] + 22, p.size[0] + 28];
    $("fm-map").innerHTML = '<svg class="fm-svg" viewBox="' + box.map((v) => v.toFixed(0)).join(" ") + '" role="img" aria-label="' +
      esc(f ? "Player positions in this fight" : "Heat map of " + plural(placed.length, "fight") + " on " + (p.name || P.mapInfo(state.map).name)) + '">' +
      '<defs><clipPath id="fm-clip"><path clip-rule="evenodd" d="' + line(p.outer, true) + lines(p.holes, true) + '"/></clipPath></defs>' +
      "<g" + turn + ">" + floor(p) + (f ? "" : heat(placed)) + walls(p) + (f ? trail(f) : "") + "</g></svg>";
    $("fm-over").innerHTML = f ? "" : (p.name ? "<h2>" + esc(p.name) + "</h2>" : "") +
      (placed.length ? '<p class="fm-key"><span>Fewer fights</span><i></i><span>More</span></p>' : "");
  }

  /* -------------------------------------------------------- controls */
  function pointTabs() {
    $("fm-title").textContent = P.mapInfo(state.map).name;
    const tabs = [].concat.apply([], maps.map((m) => pointsOf(m).map((k) => [m, k])));
    $("fm-points").hidden = tabs.length < 2;
    $("fm-points").innerHTML = tabs.map(([m, k]) => {
      const p = D.maps[m].points[k], n = D.maps[m].fights.filter((f) => f.p === k).length;
      const on = m === state.map && k === state.point;
      return '<button type="button" class="fm-point" data-k="point" data-v="' + m + "/" + k + '" aria-pressed="' + on + '">' +
        '<svg viewBox="0 0 ' + p.size.join(" ") + '" aria-hidden="true"><path fill-rule="evenodd" d="' + line(p.outer, true) + lines(p.holes, true) + '"/></svg>' +
        "<span><b>" + esc(P.mapInfo(m).name) + "</b><small>" + (p.name ? esc(p.name) + ", " : "") + plural(n, "fight") + "</small></span></button>";
    }).join("");
  }
  function rail() {
    const fs = here();
    const kept = (list) => {
      const held = list.filter((f) => f.held !== null && f.won !== null);
      return held.length ? Math.round(held.filter((f) => f.won === f.held).length / held.length * 100) + "%" : "";
    };
    $("fm-rail").innerHTML = '<button type="button" class="fm-all" data-k="stage" data-v="all" aria-pressed="' + (state.stage === "all") +
      '"><b>All</b><small>' + plural(fs.length, "fight") + "</small></button>" + STAGES().map((s) => {
      const mine = fs.filter((f) => f.s === s.id);
      const ticks = mine.map((f, i) => {
        const x = s.to ? (Math.max(f.pct[0], f.pct[1], s.from) - s.from) / (s.to - s.from) : (i + .5) / mine.length;
        if (s.to && f.held !== null) return '<i style="left:' + ((f.pct[f.held] - s.from) / (s.to - s.from) * 100).toFixed(1) + '%"></i>';
        return '<i style="left:' + (x * 100).toFixed(1) + '%"></i>';
      }).join("");
      return '<button type="button" class="fm-leg" style="flex-grow:' + s.w + '" data-k="stage" data-v="' + s.id + '" aria-pressed="' + (state.stage === s.id) +
        '"' + (mine.length ? "" : " disabled") + '><span class="fm-ticks" aria-hidden="true">' + ticks + "</span><b>" + s.name + "</b><small>" + plural(mine.length, "fight") +
        (s.to && kept(mine) ? "<em>" + RAIL().won + " " + kept(mine) + "</em>" : "") + "</small></button>";
    }).join("");
  }
  function teams() {
    const ids = new Set();
    M().games.forEach((g) => g.teams.forEach((t) => t && ids.add(t)));
    const list = Array.from(ids).map((id) => [id, (P.team(id) || {}).name || id]).sort((a, b) => a[1].localeCompare(b[1]));
    $("fm-teams").innerHTML = '<button type="button" class="fm-chip" data-k="team" data-v="" aria-pressed="' + !state.team + '">All teams</button>' +
      list.map((t) => '<button type="button" class="fm-chip" data-k="team" data-v="' + esc(t[0]) + '" aria-pressed="' + (t[0] === state.team) + '">' +
        '<i class="fm-mark">' + P.teamMark(t[0], 24) + "</i><span>" + esc(t[1]) + "</span></button>").join("");
  }

  /* ---------------------------------------------------------- fights */
  function side(f, s) {
    const kills = f.lost[1 - s];
    return '<span class="fm-team' + (f.won === s ? " is-win" : "") + '"><i class="fm-mark">' + mark(f, s, 24) + "</i><span>" + esc(nameOf(f, s)) +
      '</span><em><b>' + kills + "</b> " + (kills === 1 ? "kill" : "kills") + "</em>" +
      (f.pct[s] == null ? "" : '<u aria-label="' + f.pct[s] + (escort() ? "% of the way" : "% of the point") + '"><s style="width:' + f.pct[s] + '%"></s></u>') + "</span>";
  }
  function list() {
    const fs = shown();
    $("fm-h").textContent = fs.length ? "Watch a fight" : "";
    $("fm-list").innerHTML = !fs.length ? P.empty("◎", "No fights here", "Pick another stage or team.") :
      '<ol class="fm-list">' + fs.map((f) => {
        const i = M().fights.indexOf(f);
        return '<li><button type="button" class="fm-fight" data-i="' + i + '" aria-pressed="' + (i === state.focus) + '">' +
          (state.stage === "all" ? '<span class="fm-fight__s">' + stageName(f.s) + "</span>" : "") + side(f, 0) + side(f, 1) + "</button></li>";
      }).join("") + "</ol>";
  }
  function step(by) {
    const fs = shown(), i = fs.indexOf(M().fights[state.focus]);
    return fs[i + by] ? M().fights.indexOf(fs[i + by]) : -1;
  }
  function now() {
    const f = M().fights[state.focus], box = $("fm-now");
    box.hidden = !f;
    $("fm-board").classList.toggle("is-replay", !!f);
    $("fm-board").classList.toggle("is-bare", !!f && !f.at.length);
    $("fm-replay").hidden = !f;
    if (!f) { box.innerHTML = ""; return; }
    const nav = (by, name) => '<button type="button" class="btn btn--quiet" data-go="' + step(by) + '"' + (step(by) < 0 ? " disabled" : "") + ">" + name + "</button>";
    box.innerHTML = '<div class="fm-now__t"><span class="fm-fight__s">' + stageName(f.s) + "</span>" + side(f, 0) + side(f, 1) + "</div>" +
      '<div class="fm-now__b">' + nav(-1, "Previous") + nav(1, "Next") + '<button type="button" class="btn" data-go="-1">Back to heat map</button></div>';
  }
  function open(i) {
    state.focus = i;
    now(); draw(); url();
    document.querySelectorAll(".fm-fight").forEach((el) => el.setAttribute("aria-pressed", String(+el.dataset.i === i)));
    const f = M().fights[i];
    if (!f) { P.fightVideo.close(); return; }
    onTime(f.at.length ? f.at[0][3] : f.t);
    P.fightVideo.open($("fm-video"), {
      video: M().games[f.g].video, start: Math.max(0, f.t - 8), end: f.t + f.d + 4,
      label: nameOf(f, 0) + " against " + nameOf(f, 1), onTime: onTime,
    });
    $("fm-board").scrollIntoView({ block: "start" });
  }

  /* ------------------------------------------------------------ page */
  function render() { pointTabs(); rail(); teams(); now(); draw(); list(); }
  function url() {
    const q = new URLSearchParams();
    if (maps.length > 1) q.set("map", state.map);
    q.set("point", state.point);
    if (state.stage !== "all") q.set("stage", state.stage);
    if (state.team) q.set("team", state.team);
    if (state.focus >= 0) q.set("fight", state.focus);
    history.replaceState(null, "", "?" + q.toString());
  }
  document.querySelector("main").addEventListener("click", (e) => {
    const go = e.target.closest("[data-go]"), fight = e.target.closest(".fm-fight"), b = e.target.closest("button[data-k]");
    if (go) return open(+go.dataset.go);
    if (fight) return open(+fight.dataset.i);
    if (!b) return;
    const k = b.dataset.k, v = b.dataset.v;
    if (k === "point") {
      const was = state.map;
      [state.map, state.point] = v.split("/");
      /* Another map has other stages and other teams. */
      if (state.map !== was) { state.stage = "all"; if (!here().length) state.team = ""; }
    } else state[k] = v;
    if (state.focus >= 0) { state.focus = -1; P.fightVideo.close(); }
    render(); url();
    const back = document.querySelector('button[data-k="' + k + '"][data-v="' + v + '"]');
    if (back) back.focus({ preventScroll: true });
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && state.focus >= 0) open(-1); });
  let was = tall();
  window.addEventListener("resize", () => { if (tall() !== was) { was = tall(); draw(); } });
  render();
  const first = parseInt(P.qs("fight"), 10);
  if (M().fights[first] && M().fights[first].p === state.point) open(first);
})();
