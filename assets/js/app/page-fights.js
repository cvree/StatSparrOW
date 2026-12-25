/* =====================================================================
   OWCS Comp Tracker — app/page-fights.js
   Fight maps (fights.html): where each hero stands on a point, how far
   from the objective, in which comp and at which stage of the round. The
   data and the floor plans come from pipeline/fightmap/build.py.

   A position is one half second of one player's own view. The heat, the
   distances and a comp's usual spots all come from the same filtered set,
   so they always agree.

   Opening a round plays its VOD beside the map (fightvideo.js). The player
   on screen moves with it; everyone else stays where they were last seen
   and fades.

   State: ?map=nepal&point=A&stage=held&hero=kiriko (or role=, comp=)
          &side=hold (attack, defend)&team=<id>&round=<n>&t=<seconds>
   ===================================================================== */
(function () {
  "use strict";
  const P = window.OWCS;
  const D = window.OWCS_FIGHT_MAPS;
  if (!P || !D) return;
  const esc = P.esc;
  const $ = (id) => document.getElementById(id);
  const ROLES = ["Tank", "Damage", "Support"];
  const ENOUGH = 12;            // positions a hero needs before a distance is drawn
  const LEAD = 6;               // seconds of play shown before a fight
  const BRIDGE = 4, RUN = 9;    // seconds a gap may last, and metres a second, to draw a player across it
  const FADE = 12;              // seconds a player stays on the map after the camera leaves

  /* The rail runs left to right the way a round does. Widths are shares of
     it; from/to are the holder's percent, or how far the payload has come,
     which places each fight's tick. */
  const RAILS = {
    control: { sides: [["hold", "Holding"], ["attack", "Attacking"]], stages: [
      { id: "first", name: "First fight", w: 1.1 },
      { id: "held", name: "Point held", w: 2.6, from: 0, to: 70 },
      { id: "seventy", name: "70%+", w: 1.5, from: 70, to: 99 },
      { id: "last", name: "Overtime", w: 1.1 },
    ] },
    escort: { sides: [["attack", "Attack"], ["defend", "Defense"]], stages: [
      { id: "first", name: "First fight", w: 1.1 },
      { id: "leg1", name: "Checkpoint 1", w: 1.7, leg: 0 },
      { id: "leg2", name: "Checkpoint 2", w: 1.7, leg: 1 },
      { id: "leg3", name: "Final stretch", w: 1.5, leg: 2 },
      { id: "over", name: "Overtime", w: 1.1 },
    ] },
  };
  RAILS.hybrid = { sides: RAILS.escort.sides, stages: [
    { id: "first", name: "First fight", w: 1.1 },
    { id: "point", name: "First point", w: 1.7 },
    { id: "leg1", name: "Checkpoint", w: 1.7, leg: 0 },
    { id: "leg2", name: "Final stretch", w: 1.5, leg: 1 },
    { id: "over", name: "Overtime", w: 1.1 },
  ] };
  const maps = Object.keys(D.maps);
  const pick = (key, ok) => (ok(P.qs(key)) ? P.qs(key) : "");
  const state = { map: pick("map", (v) => maps.indexOf(v) >= 0) || maps[0], point: "", stage: "all", hero: P.qs("hero") || "",
    role: pick("role", (v) => ROLES.indexOf(v) >= 0), comp: P.qs("comp") || "", side: "",
    team: P.qs("team") || "", tab: P.qs("comp") ? "comps" : "heroes", round: -1 };
  const M = () => D.maps[state.map];
  const RAIL = () => RAILS[M().kind];
  const STAGES = () => RAIL().stages.map((x) => {
    if (x.leg == null) return x;
    const at = [0].concat(M().checkpoints, 100);
    return Object.assign({ from: at[x.leg], to: at[x.leg + 1] }, x);
  });
  const stageName = (id) => (id === "neutral" ? "Open point" : (RAIL().stages.find((x) => x.id === id) || {}).name || "");
  if (STAGES().some((x) => x.id === P.qs("stage"))) state.stage = P.qs("stage");
  const pointsOf = (m) => Object.keys(D.maps[m].points).sort();
  state.point = pointsOf(state.map).indexOf(P.qs("point")) >= 0 ? P.qs("point") : pointsOf(state.map)[0];
  const plan = () => M().points[state.point];

  if (RAIL().sides.some((x) => x[0] === P.qs("side"))) state.side = P.qs("side");

  const plural = (n, one) => n + " " + one + (n === 1 ? "" : "s");
  const game = (r) => M().games[r.g];
  const nameOf = (r, side) => {
    const g = game(r), t = g.teams[side] && P.team(g.teams[side]);
    return t ? t.name : g.names[side] || "Unknown";
  };
  const mark = (r, side, px) => (game(r).teams[side] ? P.teamMark(game(r).teams[side], px) : "");
  const names = (comp) => comp.split("-").map((id) => P.hero(id).name).join(", ");
  const roleOf = (id) => P.hero(id).role;
  const byRole = (a, b) => ROLES.indexOf(roleOf(a)) - ROLES.indexOf(roleOf(b)) || (a < b ? -1 : 1);

  /* -------------------------------------------------------- positions */
  const last = (list, t) => { let hit = null; for (const x of list) { if (x[0] > t) break; hit = x; } return hit; };
  function heroAt(r, slot, t) {
    let h = null;
    r.heroes.forEach((x) => { if (x[1] === slot && x[0] <= t) h = x[2]; });
    return h;
  }
  const keyOf = (five) => (five.every(Boolean) ? five.slice().sort(byRole).join("-") : "");
  /* Control: who holds the point. Escort: whoever pushes. */
  const holder = (r, t) => (r.push === undefined ? (last(r.score, t) || r.score[0])[1] : r.push);
  /* How far the payload has come at t, in percent, and where that is. */
  const pushed = (r, t) => (last(r.score, t) || r.score[0])[1];
  function onRoad(p, pc) {
    const k = Math.max(0, Math.min(1, pc / 100)) * (p.route.length - 1), i = Math.min(p.route.length - 2, Math.floor(k)), a = p.route[i], b = p.route[i + 1];
    return [a[0] + (b[0] - a[0]) * (k - i), a[1] + (b[1] - a[1]) * (k - i)];
  }
  /* Metres from the objective: the point, or the payload where it is then. */
  function away(p, r, t, x, y) {
    const b = p.point;
    if (p.route && (!b || (r.open != null && t >= r.open))) { const q = onRoad(p, pushed(r, t)); return Math.hypot(q[0] - x, q[1] - y) / p.metre; }
    return Math.hypot(Math.max(0, b[0] - x, x - b[2]), Math.max(0, b[1] - y, y - b[3])) / p.metre;
  }
  /* Every position of a map once, with all that a filter can ask about it. */
  const cache = {};
  function positions() {
    if (cache[state.map]) return cache[state.map];
    const out = [];
    M().rounds.forEach((r, n) => r.at.forEach((q) => {
      const side = q[2] < 10 ? (q[2] < 5 ? 0 : 1) : q[2] - 10, held = holder(r, q[3]);
      const five = [0, 1, 2, 3, 4].map((i) => heroAt(r, side * 5 + i, q[3]));
      out.push({ x: q[0], y: q[1], t: q[3], n: n, p: r.p, stage: M().stages[q[4]], hero: q[2] < 10 ? five[q[2] % 5] : null,
        team: game(r).teams[side], side: held === null ? "" : RAIL().sides[held === side ? 0 : 1][0],
        comp: keyOf(five), far: away(M().points[r.p], r, q[3], q[0], q[1]) });
    }));
    return (cache[state.map] = out);
  }
  /* free: the one filter to leave out, for the list that sets it. */
  function shown(free) {
    return positions().filter((a) => a.p === state.point && (free === "stage" || state.stage === "all" || a.stage === state.stage) &&
      (!state.side || a.side === state.side) && (!state.team || a.team === state.team) &&
      (free === "who" || ((!state.hero || a.hero === state.hero) && (!state.role || (a.hero && roleOf(a.hero) === state.role)) &&
        (!state.comp || a.comp === state.comp))));
  }
  const fights = () => M().fights.filter((f) => {
    const r = M().rounds[f.r];
    return r.p === state.point && (!state.team || game(r).teams.indexOf(state.team) >= 0);
  });
  const quarter = (list, q) => { const s = list.slice().sort((a, b) => a - b), i = (s.length - 1) * q, k = Math.floor(i); return s[k] + ((s[k + 1] === undefined ? s[k] : s[k + 1]) - s[k]) * (i - k); };

  /* ------------------------------------------------------ floor plan */
  /* On a phone the plan stands on its side, so it fills the screen. Beside
     a video it lies flat, so both fit. */
  const tall = () => state.round < 0 && P.media("(max-width: 700px)") && plan().size[0] > plan().size[1] * 1.2;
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
  function density(at) {
    const w = Math.ceil(plan().size[0] / CELL), h = Math.ceil(plan().size[1] / CELL);
    const g = new Float32Array(w * h), r = Math.ceil(SPREAD * 3);
    at.forEach((p) => {
      const x = p.x / CELL, y = p.y / CELL;
      for (let j = Math.max(0, Math.floor(y - r)); j < Math.min(h, y + r); j++) {
        for (let i = Math.max(0, Math.floor(x - r)); i < Math.min(w, x + r); i++) {
          g[j * w + i] += Math.exp(-((i - x) * (i - x) + (j - y) * (j - y)) / (2 * SPREAD * SPREAD));
        }
      }
    });
    let top = 0, at0 = 0;
    g.forEach((v, i) => { if (v > top) { top = v; at0 = i; } });
    return { g: g, w: w, h: h, top: top, x: (at0 % w + .5) * CELL, y: (Math.floor(at0 / w) + .5) * CELL };
  }
  function heat(at) {
    const d = density(at);
    if (!d.top) return "";
    const cv = document.createElement("canvas");
    cv.width = d.w; cv.height = d.h;
    const cx = cv.getContext("2d"), im = cx.createImageData(d.w, d.h);
    d.g.forEach((v, i) => { colour(v / d.top).forEach((c, k) => { im.data[i * 4 + k] = c; }); });
    cx.putImageData(im, 0, 0);
    return '<image class="fm-heat" clip-path="url(#fm-clip)" width="' + d.w * CELL + '" height="' + d.h * CELL + '" preserveAspectRatio="none" href="' + cv.toDataURL() + '"/>';
  }

  /* ----------------------------------------------- portraits on the map */
  const face = (id) => P.sheetIcon("heroes", id) || "assets/img/heroes/official/" + encodeURIComponent(id) + "/icon.webp";
  /* Drawn at 0,0; turned back upright where the plan stands on its side. */
  function token(id, cls, attrs) {
    return '<g class="fm-tok ' + cls + '"' + (attrs || "") + ">" + (!id ? '<circle class="fm-tok__d" r="12"/>' :
      "<g" + (tall() ? ' transform="rotate(-90)"' : "") + '><circle class="fm-tok__b" r="25"/><image href="' + esc(face(id)) +
      '" x="-22" y="-22" width="44" height="44" clip-path="url(#fm-face)" preserveAspectRatio="xMidYMid slice"/><circle class="fm-tok__r" r="24"/></g>') + "</g>";
  }
  function usual(at) {
    const spots = state.comp.split("-").map((id) => {
      const mine = at.filter((a) => a.hero === id);
      return mine.length < 4 ? null : Object.assign({ id: id }, density(mine));
    }).filter(Boolean);
    for (let k = 0; k < 40; k++) {
      spots.forEach((a, i) => spots.slice(i + 1).forEach((b) => {
        const dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 1, push = (54 - d) / 2;
        if (push <= 0) return;
        a.x -= dx / d * push; b.x += (dx || 1) / d * push; a.y -= dy / d * push; b.y += dy / d * push;
      }));
    }
    return spots.map((s) => token(s.id, "fm-tok--spot", ' transform="translate(' + s.x.toFixed(0) + " " + s.y.toFixed(0) + ')"')).join("");
  }
  /* The band around the point where this hero spends the middle half of
     the time. */
  function band(at) {
    const p = plan(), b = p.point, far = at.map((a) => a.far);
    if (!b || !state.hero || far.length < ENOUGH || (p.route && state.stage !== "point")) return "";
    const ring = (m) => {
      const o = m * p.metre;
      return "M" + (b[0] - o) + " " + b[1] + "V" + b[3] + "A" + o + " " + o + " 0 0 0 " + b[0] + " " + (b[3] + o) + "H" + b[2] +
        "A" + o + " " + o + " 0 0 0 " + (b[2] + o) + " " + b[3] + "V" + b[1] + "A" + o + " " + o + " 0 0 0 " + b[2] + " " + (b[1] - o) + "H" + b[0] +
        "A" + o + " " + o + " 0 0 0 " + (b[0] - o) + " " + b[1] + "Z";
    };
    const lo = quarter(far, .25), hi = Math.max(lo + .5, quarter(far, .75));
    return '<path class="fm-band" clip-path="url(#fm-clip)" fill-rule="evenodd" d="' + ring(lo) + ring(hi) + '"/>';
  }

  /* ------------------------------------------------------------- map */
  /* The part of the plan to show. A long map closes in on the stretch
     picked, and in a round on the payload. */
  let view = null;
  function frame(p, r, t) {
    const all = [0, 0, p.size[0], p.size[1]], leg = STAGES().find((x) => x.id === state.stage);
    if (!p.route) return all;
    const spot = p.point && (r ? r.open == null || t < r.open : leg && (leg.id === "first" || leg.id === "point"));
    let x0, x1, y0, y1;
    if (r) {
      const q = spot ? [(p.point[0] + p.point[2]) / 2, (p.point[1] + p.point[3]) / 2] : onRoad(p, pushed(r, t)), w = 760, h = 520;
      if (view && Math.abs(q[0] - view[0] - w / 2) < w * .2 && Math.abs(q[1] - view[1] - h / 2) < h * .2) return view;
      x0 = q[0] - w / 2; x1 = x0 + w; y0 = q[1] - h / 2; y1 = y0 + h;
    } else {
      if (!leg || leg.id === "over") return all;
      const part = p.route.filter((q, i) => { const k = i / (p.route.length - 1) * 100; return spot ? !i : k >= (leg.from || 0) - 2 && k <= (leg.to || M().checkpoints[0]) + 2; });
      const here = positions().filter((a) => a.stage === leg.id), xs = part.map((q) => q[0]), ys = part.map((q) => q[1]);
      const span = (road, at) => [Math.min(Math.min.apply(null, road), quarter(at, .03)) - 70, Math.max(Math.max.apply(null, road), quarter(at, .97)) + 70];
      if (!here.length) return all;
      [x0, x1] = span(xs, here.map((a) => a.x)); [y0, y1] = span(ys, here.map((a) => a.y));
      const wide = (y1 - y0) * 1.5 - (x1 - x0);
      if (wide > 0) { x0 -= wide / 2; x1 += wide / 2; }
    }
    const w = Math.min(x1 - x0, all[2]), h = Math.min(y1 - y0, all[3]);
    return [Math.max(0, Math.min(all[2] - w, x0)), Math.max(0, Math.min(all[3] - h, y0)), w, h];
  }
  function aim(t) {
    const p = plan(), up = tall();
    view = frame(p, M().rounds[state.round], t);
    const whole = view[2] === p.size[0] && view[3] === p.size[1], v = view;
    return (up ? (whole ? [-14, -14, p.size[1] + 22, p.size[0] + 28] : [p.size[1] - v[1] - v[3], v[0], v[3], v[2]])
      : whole ? [-16, 8, p.size[0] + 32, p.size[1] + 6] : v).map((x) => Math.round(x)).join(" ");
  }
  function draw() {
    const p = plan(), r = M().rounds[state.round], up = tall();
    const at = r ? positions().filter((a) => a.n === state.round) : shown();
    const turn = up ? ' transform="matrix(0 1 -1 0 ' + p.size[1] + ' 0)"' : "";
    const who = state.hero ? P.hero(state.hero).name : state.role || (state.comp ? names(state.comp) : "All heroes");
    $("fm-map").innerHTML = '<svg class="fm-svg" viewBox="' + aim(0) + '" role="img" aria-label="' +
      esc(r ? "Players in this round" : who + " on " + (p.name || P.mapInfo(state.map).name)) + '">' +
      '<defs><clipPath id="fm-clip"><path clip-rule="evenodd" d="' + line(p.outer, true) + lines(p.holes, true) + '"/></clipPath>' +
      '<clipPath id="fm-face"><circle r="22"/></clipPath></defs>' +
      "<g" + turn + ">" + floor(p) + (r ? '<g opacity=".3">' + heat(at) + "</g>" : heat(at)) + walls(p) + (r ? "" : band(at)) + (state.comp && !r ? usual(at) : "") +
      (r ? (p.route ? '<g id="fm-load" class="fm-load"><path d="M-17 -11H17V11H-17Z"/></g>' : "") + '<g id="fm-trail"></g><g id="fm-toks"></g>' : "") + "</g></svg>";
    $("fm-over").innerHTML = r ? "" : (p.name ? "<h2>" + esc(p.name) + "</h2>" : "") + "<p>" + (state.comp ? '<span class="fm-over__c">' + state.comp.split("-").map((id) => '<img src="' + esc(face(id)) + '" alt="' + esc(P.hero(id).name) + '" width="30" height="30">').join("") + "</span>" : esc(who)) + (state.stage === "all" ? "" : (state.comp ? "" : ", ") + stageName(state.stage).toLowerCase()) +
      (at.length ? "" : "<br>Not seen here") + "</p>";
  }

  /* -------------------------------------------------------- controls */
  function pointTabs() {
    $("fm-title").textContent = P.mapInfo(state.map).name;
    const tabs = [].concat.apply([], maps.map((m) => pointsOf(m).map((k) => [m, k])));
    $("fm-points").hidden = tabs.length < 2;
    $("fm-points").innerHTML = tabs.map(([m, k]) => {
      const p = D.maps[m].points[k];
      return '<button type="button" class="fm-point" data-k="point" data-v="' + m + "/" + k + '" aria-pressed="' + (m === state.map && k === state.point) + '">' +
        '<svg viewBox="0 0 ' + p.size.join(" ") + '" aria-hidden="true"><path fill-rule="evenodd" d="' + line(p.outer, true) + lines(p.holes, true) + '"/></svg>' +
        "<span><b>" + esc(P.mapInfo(m).name) + "</b><small>" + esc(p.name || { escort: "Escort", hybrid: "Hybrid" }[D.maps[m].kind]) + "</small></span></button>";
    }).join("");
  }
  function filters() {
    const seg = [["", "Both sides"]].concat(RAIL().sides);
    const ids = new Set();
    M().rounds.forEach((r) => r.p === state.point && game(r).teams.forEach((t) => t && ids.add(t)));
    const list = Array.from(ids).map((id) => [id, (P.team(id) || {}).name || id]).sort((a, b) => a[1].localeCompare(b[1]));
    if (state.team && !ids.has(state.team)) state.team = "";
    $("fm-side").innerHTML = seg.map((s) => '<button type="button" data-k="side" data-v="' + s[0] + '" aria-pressed="' + (state.side === s[0]) + '">' + s[1] + "</button>").join("");
    $("fm-team").innerHTML = '<option value="">All teams</option>' + list.map((t) => '<option value="' + esc(t[0]) + '"' + (t[0] === state.team ? " selected" : "") + ">" + esc(t[1]) + "</option>").join("");
  }
  function rail() {
    const fs = fights();
    $("fm-rail").innerHTML = '<button type="button" class="fm-all" data-k="stage" data-v="all" aria-pressed="' + (state.stage === "all") +
      '"><b>All</b><small>' + plural(fs.length, "fight") + "</small></button>" + STAGES().map((s) => {
      const mine = fs.filter((f) => f.s === s.id);
      const ticks = mine.map((f, i) => {
        const now = f.held === null ? Math.max(f.pct[0], f.pct[1]) : f.pct[f.held];
        return '<i style="left:' + ((s.to ? Math.max(0, now - s.from) / (s.to - s.from) : (i + .5) / mine.length) * 100).toFixed(1) + '%"></i>';
      }).join("");
      return '<button type="button" class="fm-leg" style="flex-grow:' + s.w + '" data-k="stage" data-v="' + s.id + '" aria-pressed="' + (state.stage === s.id) +
        '"' + (mine.length ? "" : " disabled") + '><span class="fm-ticks" aria-hidden="true">' + ticks + "</span><b>" + s.name + "</b><small>" + plural(mine.length, "fight") + "</small></button>";
    }).join("");
  }

  /* Heroes by role, each with how far from the point it plays. */
  function heroes() {
    const at = shown("who"), of = {};
    at.forEach((a) => { if (a.hero) (of[a.hero] = of[a.hero] || []).push(a.far); });
    if (state.hero && !of[state.hero]) of[state.hero] = [];
    const rows = Object.keys(of).filter((id) => of[id].length >= ENOUGH || id === state.hero).map((id) => (of[id].length < ENOUGH ? { id: id } :
      { id: id, lo: quarter(of[id], .25), mid: quarter(of[id], .5), hi: quarter(of[id], .75) }));
    const end = Math.max(10, Math.ceil(Math.max.apply(null, rows.map((r) => r.hi || 0).concat(0)) / 10) * 10);
    const pc = (v) => (v / end * 100).toFixed(1) + "%";
    return '<div class="fm-axis" aria-hidden="true"><span>' + ({ control: "Metres from the point", escort: "Metres from the payload", hybrid: "Metres from the objective" })[M().kind] + "</span><i>0</i><i>" + end / 2 + "</i><i>" + end + "</i></div>" +
      ROLES.map((role) => {
        const mine = rows.filter((r) => roleOf(r.id) === role).sort((a, b) => (a.mid == null) - (b.mid == null) || a.mid - b.mid);
        return !mine.length ? "" : '<button type="button" class="fm-role" data-k="role" data-v="' + role + '" aria-pressed="' + (state.role === role) + '">' + P.roleIcon(role, 16) + role + "</button>" +
          mine.map((r) => '<button type="button" class="fm-hero" data-k="hero" data-v="' + r.id + '" aria-pressed="' + (state.hero === r.id) + '">' +
            '<img src="' + esc(face(r.id)) + '" alt="" width="32" height="32"><b>' + esc(P.hero(r.id).name) + "</b>" +
            (r.mid == null ? "<span></span><em></em>" : '<span class="fm-far" aria-hidden="true"><i style="left:' + pc(r.lo) + ";width:" + pc(Math.max(end / 60, r.hi - r.lo)) + '"></i><u style="left:' + pc(r.mid) + '"></u></span>' +
              "<em>" + (r.mid < .5 ? "On it" : Math.round(r.mid) + " m") + "</em>") + "</button>").join("");
      }).join("");
  }
  function comps() {
    const of = {};
    fights().forEach((f) => [0, 1].forEach((s) => {
      const key = keyOf(f.comp.slice(s * 5, s * 5 + 5)), r = M().rounds[f.r];
      if (!key || (state.team && game(r).teams[s] !== state.team) || (state.stage !== "all" && f.s !== state.stage)) return;
      if (state.side && (f.held === null || (f.held === s) !== (state.side === RAIL().sides[0][0]))) return;
      const c = of[key] = of[key] || { key: key, n: 0, won: 0 };
      c.n++; if (f.won === s) c.won++;
    }));
    if (state.comp && !of[state.comp]) of[state.comp] = { key: state.comp, n: 0, won: 0 };
    const list = Object.values(of).sort((a, b) => b.n - a.n || b.won - a.won).slice(0, 12);
    return !list.length ? P.empty("◎", "No comps here", "Pick another stage or team.") : list.map((c) =>
      '<button type="button" class="fm-comp" data-k="comp" data-v="' + c.key + '" aria-pressed="' + (state.comp === c.key) + '"><span>' +
      c.key.split("-").map((id) => '<img src="' + esc(face(id)) + '" alt="' + esc(P.hero(id).name) + '" title="' + esc(P.hero(id).name) + '" width="44" height="44">').join("") +
      "</span><small>" + plural(c.n, "fight") + (c.n ? "<em>Won " + c.won + "</em>" : "") + "</small></button>").join("");
  }
  function panel() {
    $("fm-tabs").innerHTML = [["heroes", "Heroes"], ["comps", "Comps"]].map((t) => '<button type="button" data-k="tab" data-v="' + t[0] + '" aria-pressed="' + (state.tab === t[0]) + '">' + t[1] + "</button>").join("");
    $("fm-who").innerHTML = state.tab === "comps" ? comps() : heroes();
  }

  /* ---------------------------------------------------------- rounds */
  const slices = (r) => r.score.map((s, i) => [s[0], (r.score[i + 1] || [r.d])[0], s[1]]).reduce((a, s) => {
    const q = a[a.length - 1];
    if (q && q[2] === s[2]) q[1] = s[1]; else a.push(s);
    return a;
  }, []);
  /* Escort: how far the payload had come, rising over the round. */
  const climb = (r) => '<svg class="fm-climb fm-climb--' + "ab"[r.push] + '" viewBox="0 0 ' + r.d + ' 100" preserveAspectRatio="none"><path d="M0 100' +
    r.score.map((s, i) => "L" + s[0] + " " + (100 - (i ? r.score[i - 1][1] : 0)) + "L" + s[0] + " " + (100 - s[1])).join("") + "L" + r.d + " " + (100 - r.score[r.score.length - 1][1]) + "V100Z" + '"/></svg>';
  const strip = (r) => (r.push !== undefined ? climb(r) : slices(r).map((s) => (s[2] === null ? "" : '<i class="fm-own fm-own--' + "ab"[s[2]] + '" style="left:' + (s[0] / r.d * 100).toFixed(2) + "%;width:" + ((s[1] - s[0]) / r.d * 100).toFixed(2) + '%"></i>')).join(""));
  const mine = (n) => M().fights.filter((f) => f.r === n);
  /* A side's score at t; on Escort only the side that pushes has one. */
  const scoreOf = (r, side, t) => { const s = last(r.score, t) || r.score[0]; return (r.push === undefined ? s[2 + side] : side === r.push ? Math.round(s[1]) : "") + (r.push === undefined || side === r.push ? "%" : ""); };
  const wins = (r) => { if (r.push !== undefined) return null; const s = r.score[r.score.length - 1]; return s[2] === s[3] ? s[1] : s[2] > s[3] ? 0 : 1; };
  function rounds() {
    const keep = M().rounds.map((r, n) => n).filter((n) => {
      const r = M().rounds[n];
      return r.p === state.point && (!state.team || game(r).teams.indexOf(state.team) >= 0) &&
        (!state.hero || r.heroes.some((h) => h[2] === state.hero)) &&
        (!state.comp || mine(n).some((f) => [0, 5].some((s) => keyOf(f.comp.slice(s, s + 5)) === state.comp)));
    });
    $("fm-h").textContent = keep.length ? "Watch a round" : "";
    $("fm-list").innerHTML = !keep.length ? P.empty("◎", "No rounds here", "Pick another hero, comp or team.") : '<ol class="fm-list">' + keep.map((n) => {
      const r = M().rounds[n], won = wins(r);
      const side = (s) => '<span class="fm-team' + (won === s ? " is-win" : "") + '"><i class="fm-mark">' + mark(r, s, 24) + "</i><span>" + esc(nameOf(r, s)) + "</span><em>" + scoreOf(r, s, r.d) + "</em></span>";
      return '<li><button type="button" class="fm-fight" data-r="' + n + '" aria-pressed="' + (n === state.round) + '">' + side(r.push || 0) + side(1 - (r.push || 0)) +
        '<span class="fm-strip" aria-hidden="true">' + strip(r) + mine(n).map((f) => '<b style="left:' + (f.t / r.d * 100).toFixed(2) + '%"></b>').join("") + "</span><small>" + plural(mine(n).length, "fight") + "</small></button></li>";
    }).join("") + "</ol>";
  }

  /* ---------------------------------------------------------- replay */
  const isDead = (r, slot, t) => r.dead.some((d) => d[2] === slot && d[0] <= t && t <= d[1] + .5);
  function deck() {
    const r = M().rounds[state.round], box = $("fm-now");
    box.hidden = $("fm-replay").hidden = !r;
    $("fm-board").classList.toggle("is-replay", !!r);
    if (!r) { box.innerHTML = ""; return; }
    const team = (s) => '<div class="fm-five fm-five--' + "ab"[s] + '"><span class="fm-five__n"><i class="fm-mark">' + mark(r, s, 24) + "</i><b>" + esc(nameOf(r, s)) + '</b><em id="fm-pct' + s + '"></em></span><span class="fm-five__h">' +
      [0, 1, 2, 3, 4].map((i) => '<span class="fm-pl" data-slot="' + (s * 5 + i) + '"><img alt="" width="44" height="44"><small>' + esc(game(r).players[s * 5 + i]) + "</small></span>").join("") + "</span></div>";
    box.innerHTML = '<div class="fm-fives">' + team(0) + '<p id="fm-say" class="fm-say"></p>' + team(1) + "</div>" +
      '<div class="fm-line"><input id="fm-scrub" type="range" min="0" max="' + r.d + '" step="0.5" value="0" aria-label="Round time">' +
      '<span class="fm-strip" aria-hidden="true">' + strip(r) + '<u id="fm-head"></u></span>' +
      '<span class="fm-marks">' + mine(state.round).map((f) => '<button type="button" data-t="' + Math.max(0, f.t - LEAD) + '" style="left:' + (f.t / r.d * 100).toFixed(2) + "%;width:" + Math.max(1.2, f.d / r.d * 100).toFixed(2) + '%" aria-label="' +
        esc(stageName(f.s) + ", " + (f.won === null ? "even" : nameOf(r, f.won) + " won")) + '" title="' + esc(stageName(f.s)) + '"><i class="fm-own--' + (f.won === null ? "n" : "ab"[f.won]) + '"></i></button>').join("") + "</span></div>" +
      '<div class="fm-now__b"><button type="button" class="btn btn--quiet" data-hop="-1">Previous fight</button><button type="button" class="btn btn--quiet" data-hop="1">Next fight</button><button type="button" class="btn" data-close>Back to heat map</button></div>';
  }
  let clock = 0, saw = "";
  /* Where a player is at t: between two readings, or where last seen. */
  function spotOf(r, slot, t) {
    let q = null, n = null;
    for (const a of r.at) { if (a[2] !== slot) continue; if (a[3] <= t) q = a; else { n = a; break; } }
    if (!q) return null;
    if (n && n[3] - q[3] <= BRIDGE && Math.hypot(n[0] - q[0], n[1] - q[1]) < RUN * plan().metre * (n[3] - q[3])) {
      const k = (t - q[3]) / (n[3] - q[3]);
      return { x: q[0] + (n[0] - q[0]) * k, y: q[1] + (n[1] - q[1]) * k, age: 0 };
    }
    return t - q[3] > FADE ? null : { x: q[0], y: q[1], age: Math.max(0, t - q[3] - .5) };
  }
  function onTime(sec) {
    const r = M().rounds[state.round];
    if (!r) return;
    const t = clock = Math.max(0, Math.min(r.d, sec - r.t)), p = plan();
    const near = r.at.filter((a) => Math.abs(a[3] - t) <= .6).pop();
    const f = mine(state.round).find((x) => t >= x.t - 1 && t <= x.t + x.d + 2);
    [0, 1].forEach((i) => { $("fm-pct" + i).textContent = scoreOf(r, i, t); });
    $("fm-say").textContent = f ? stageName(f.s) : holder(r, t) === null ? "Open point" : "";
    if (p.route) {
      const q = onRoad(p, pushed(r, t)), n = onRoad(p, pushed(r, t) + 1), b = onRoad(p, pushed(r, t) - 1), was = view;
      $("fm-load").setAttribute("transform", "translate(" + q[0].toFixed(1) + " " + q[1].toFixed(1) + ") rotate(" + (Math.atan2(n[1] - b[1], n[0] - b[0]) * 180 / Math.PI).toFixed(0) + ")");
      $("fm-load").setAttribute("opacity", r.open === undefined || (r.open !== null && t >= r.open) ? 1 : 0);
      const box = aim(t);
      if (view !== was) document.querySelector(".fm-svg").setAttribute("viewBox", box);
    }
    if (document.activeElement !== $("fm-scrub") || !$("fm-scrub").matches(":active")) $("fm-scrub").value = t;
    $("fm-head").style.left = (t / r.d * 100).toFixed(2) + "%";
    document.querySelectorAll(".fm-pl").forEach((el) => {
      const slot = +el.dataset.slot, id = heroAt(r, slot, t), img = el.firstChild;
      if (id && img.dataset.id !== id) { img.dataset.id = id; img.src = face(id); img.title = P.hero(id).name; }
      el.classList.toggle("is-dead", isDead(r, slot, t));
      el.classList.toggle("is-on", !!near && near[2] === slot);
    });
    /* Portraits: made once per hero on the map, then only moved. */
    const live = [];
    for (let slot = 0; slot < 12; slot++) {
      const at = spotOf(r, slot, t);
      if (at && (slot < 10 ? !isDead(r, slot, t) : at.age < 1)) live.push(Object.assign(at, { slot: slot, id: slot < 10 ? heroAt(r, slot, t) : null, side: slot < 10 ? (slot < 5 ? "a" : "b") : "ab"[slot - 10] }));
    }
    live.sort((a, b) => b.age - a.age);
    const key = live.map((a) => a.slot + ":" + a.id).join();
    if (key !== saw || !$("fm-toks").childNodes.length) { saw = key; $("fm-toks").innerHTML = live.map((a) => token(a.id, "fm-tok--" + a.side)).join(""); }
    live.forEach((a, i) => {
      const el = $("fm-toks").childNodes[i];
      el.setAttribute("transform", "translate(" + a.x.toFixed(1) + " " + a.y.toFixed(1) + ")" + (a.age ? " scale(.82)" : ""));
      el.style.opacity = a.age ? Math.max(.25, .85 - a.age / FADE * .6).toFixed(2) : 1;
    });
    /* The last few steps of whoever is on screen. */
    const on = live[live.length - 1];
    const steps = !on || on.age ? [] : r.at.filter((a) => a[2] === on.slot && a[3] <= t && a[3] > t - 6);
    let from = 0;
    steps.forEach((a, i) => { if (i && a[3] - steps[i - 1][3] > 1.1) from = i; });
    $("fm-trail").innerHTML = steps.length ? '<path class="fm-run fm-run--' + on.side + '" d="' + line(steps.slice(from).concat([[on.x.toFixed(1), on.y.toFixed(1)]])) + '"/>' : "";
  }
  function go(t) {
    const r = M().rounds[state.round];
    P.fightVideo.seek(r.t + t);
    onTime(r.t + t);
  }
  function open(n, t) {
    const r = M().rounds[n], was = state.round;
    state.round = r ? n : -1;
    saw = ""; view = null;
    deck(); draw(); url();
    document.querySelectorAll(".fm-fight").forEach((el) => el.setAttribute("aria-pressed", String(+el.dataset.r === n)));
    if (!r) {
      P.fightVideo.close();
      const back = document.querySelector('.fm-fight[data-r="' + was + '"]');
      if (back) back.focus({ preventScroll: true });
      return;
    }
    if (t === undefined) t = mine(n).length ? Math.max(0, mine(n)[0].t - LEAD) : 0;
    onTime(r.t + t);
    P.fightVideo.open($("fm-video"), { video: game(r).video, start: r.t + t, end: r.t + r.d, label: nameOf(r, 0) + " against " + nameOf(r, 1), onTime: onTime });
    $("fm-board").scrollIntoView({ block: "start" });
  }

  /* ------------------------------------------------------------ page */
  function render() { pointTabs(); filters(); rail(); panel(); deck(); draw(); rounds(); }
  function url() {
    const q = new URLSearchParams();
    if (maps.length > 1) q.set("map", state.map);
    if (pointsOf(state.map).length > 1) q.set("point", state.point);
    if (state.stage !== "all") q.set("stage", state.stage);
    ["hero", "role", "comp", "side", "team"].forEach((k) => { if (state[k]) q.set(k, state[k]); });
    if (state.round >= 0) { q.set("round", state.round); q.set("t", Math.round(clock)); }
    history.replaceState(null, "", q.toString() ? "?" + q.toString() : location.pathname);
  }
  function set(k, v) {
    if (k === "point") {
      const was = state.map;
      [state.map, state.point] = v.split("/");
      if (state.map !== was) {
        state.stage = "all"; state.side = "";
        if (state.hero && !positions().some((a) => a.hero === state.hero)) state.hero = "";
        if (state.comp && !positions().some((a) => a.comp === state.comp)) state.comp = "";
      }
    } else if (k === "hero" || k === "role" || k === "comp") {
      const on = state[k] === v;                       // a second press lets go
      state.hero = state.role = state.comp = "";
      if (!on) state[k] = v;
    } else state[k] = v;
    if (state.round >= 0 && k !== "tab") { state.round = -1; P.fightVideo.close(); }
    render(); url();
  }
  document.querySelector("main").addEventListener("click", (e) => {
    const at = (q) => e.target.closest(q);
    if (at("[data-close]")) return open(-1);
    if (at("[data-t]")) return go(+at("[data-t]").dataset.t);
    if (at("[data-hop]")) {
      const by = +at("[data-hop]").dataset.hop, starts = mine(state.round).map((f) => Math.max(0, f.t - LEAD));
      const to = by > 0 ? starts.find((t) => t > clock + 1) : starts.filter((t) => t < clock - 3).pop();
      return to === undefined ? undefined : go(to);
    }
    if (at(".fm-fight")) return open(+at(".fm-fight").dataset.r);
    const b = at("button[data-k]");
    if (!b) return;
    const k = b.dataset.k, v = b.dataset.v;
    set(k, v);
    const back = document.querySelector('button[data-k="' + k + '"][data-v="' + v + '"]');
    if (back) back.focus({ preventScroll: true });
  });
  $("fm-team").addEventListener("change", (e) => set("team", e.target.value));
  document.addEventListener("input", (e) => { if (e.target.id === "fm-scrub") onTime(M().rounds[state.round].t + +e.target.value); });
  document.addEventListener("change", (e) => { if (e.target.id === "fm-scrub") go(+e.target.value); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && state.round >= 0) open(-1); });
  let was = tall();
  window.addEventListener("resize", () => { if (tall() !== was) { was = tall(); saw = ""; draw(); if (state.round >= 0) onTime(M().rounds[state.round].t + clock); } });
  render();
  const first = parseInt(P.qs("round"), 10);
  if (M().rounds[first] && M().rounds[first].p === state.point) open(first, Math.max(0, parseInt(P.qs("t"), 10) || 0));
})();
