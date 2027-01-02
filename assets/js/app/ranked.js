/* =====================================================================
   StatSparrOW — app/ranked.js
   Ranked hero rates for the Heroes page's "Ranked" data choice: pick,
   win and ban rate per hero, by tier, region and map (PC, Competitive
   Role Queue only).

   Data: assets/data/ranked_rates.v1.js (window.OWCS_RANKED, All Maps for
   every tier and region) and, loaded the first time a map is picked,
   assets/data/ranked_maps/<region>.v1.js (window.OWCS_RANKED_MAPS[region]).
   Both are written by pipeline/ranked_rates.py.

     P.ranked.ok()                       data present
     P.ranked.rows(tier, region, map)    [{id, role, pick, win, ban}] as
                                         fractions; null while a map file
                                         loads; [] when there is none
     P.ranked.load(region)               Promise, the region's map file
     P.ranked.open(heroId, ctx)          the hero across tiers, in a dialog
   ===================================================================== */
(function () {
  "use strict";
  const P = window.OWCS;
  const D = window.OWCS_RANKED;
  if (!P) return;
  const esc = P.esc;
  const ok = () => !!(D && D.schema === "ranked.v1" && D.data && D.heroes);
  const key = (tier, place) => tier + "|" + place;
  const loads = {};

  function region(r) { return ((window.OWCS_RANKED_MAPS || {})[r]) || null; }

  function load(r) {
    if (region(r)) return Promise.resolve(region(r));
    if (loads[r]) return loads[r];
    loads[r] = new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = "assets/data/ranked_maps/" + encodeURIComponent(String(r).toLowerCase()) + ".v1.js";
      s.onload = () => (region(r) ? resolve(region(r)) : reject(new Error("empty")));
      s.onerror = () => { delete loads[r]; reject(new Error("load")); };
      document.head.appendChild(s);
    });
    return loads[r];
  }

  const frac = (v) => (v == null ? null : v / 100);
  function raw(tier, r, map) {
    if (!ok()) return [];
    if (!map) return D.data[key(tier, r)] || [];
    const reg = region(r);
    if (!reg) return null;
    return reg.data[key(tier, map)] || [];
  }
  function rows(tier, r, map) {
    const got = raw(tier, r, map);
    if (got == null) return null;
    const out = [];
    D.heroes.forEach((id, i) => {
      const v = got[i];
      if (!v) return;
      out.push({ id: id, role: P.hero(id).role, pick: frac(v[0]), win: frac(v[1]), ban: frac(v[2]) });
    });
    return out;
  }

  const tierName = (t) => ((D.tiers || []).find((x) => x[0] === t) || [t, t])[1];
  const regionName = (r) => ((D.regions || []).find((x) => x[0] === r) || [r, r])[1];
  const mapName = (m) => {
    if (!m) return "All maps";
    const info = P.mapInfo(m);
    if (info && info.name && info.name !== m && info.name !== "Unknown map") return info.name;
    const b = (D.maps || []).find((x) => x.id === m);
    return b ? b.name : m;
  };

  /* --------------------------------------------------------- the dialog */
  const pct = (v) => (v == null ? "—" : (v * 100).toFixed(1) + "%");
  const X_ICON = '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" ' +
    'stroke-width="2.2" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>';
  let dlg = null, box = null, from = null;

  function body(id, ctx) {
    const h = P.hero(id);
    const sub = P.subrole ? P.subrole(id) : "";
    const art = P.heroCard ? P.heroCard(id) || (P.heroArtwork && P.heroArtwork(id)) : null;
    const per = (D.tiers || []).map((t) => {
      const list = rows(t[0], ctx.region, ctx.map) || [];
      return { tier: t[0], label: t[1], row: list.find((x) => x.id === id) || null };
    }).filter((x) => x.row);
    const cur = per.find((x) => x.tier === ctx.tier);
    const stat = (v, k) => '<span class="hv-stat"><b>' + pct(v) + "</b><i>" + k + "</i></span>";
    const max = { pick: 0, ban: 0 };
    per.forEach((x) => { max.pick = Math.max(max.pick, x.row.pick || 0); max.ban = Math.max(max.ban, x.row.ban || 0); });
    const wins = per.map((x) => x.row.win).filter((v) => v != null);
    const lo = Math.min.apply(null, wins.concat([0.5])) - 0.01, hi = Math.max.apply(null, wins.concat([0.5])) + 0.01;
    const bar = (kind, v, w) => '<td class="hs-stat" data-kind="' + kind + '"><span class="hs-stat__v">' + pct(v) +
      '</span><span class="hs-bar" aria-hidden="true"><span style="width:' + w + '%"></span></span></td>';
    const width = (v, m) => (v == null || !m ? 0 : Math.max(2, Math.round((v / m) * 100)));
    const table = '<table class="hs-table rk-tiers"><caption class="visually-hidden">' + esc(h.name) + " by tier, " +
      esc(regionName(ctx.region) + ", " + mapName(ctx.map)) + "</caption>" +
      '<thead><tr><th scope="col">Tier</th><th scope="col">Pick rate</th><th scope="col">Win rate</th><th scope="col">Ban rate</th></tr></thead><tbody>' +
      per.map((x) => '<tr' + (x.tier === ctx.tier ? ' class="is-cur" aria-current="true"' : "") + '><th scope="row">' + esc(x.label) + "</th>" +
        bar("pick", x.row.pick, width(x.row.pick, max.pick)) +
        bar("win", x.row.win, x.row.win == null ? 0 : Math.max(2, Math.round(((x.row.win - lo) / (hi - lo)) * 100))) +
        bar("ban", x.row.ban, width(x.row.ban, max.ban)) + "</tr>").join("") + "</tbody></table>";
    return '<div class="mv__bar"><button type="button" class="sv__x mv__x" data-rk-close aria-label="Close">' + X_ICON + "</button></div>" +
      '<header class="mv__head hv__head" style="--role-h:' + P.roleHue(h.role) + (art ? ";background-image:url('" + esc(art) + "')" : "") + '">' +
        '<span class="hv__role">' + (P.roleIcon ? P.roleIcon(h.role, 14) : "") + esc(h.role || "") + (sub ? " · " + esc(sub) : "") + "</span>" +
        '<h2 class="mv__title" id="rk-title">' + esc(h.name) + "</h2>" +
        (cur ? '<p class="hv__stats">' + stat(cur.row.pick, "pick") + stat(cur.row.win, "win") + stat(cur.row.ban, "ban") + "</p>" : "") +
        '<p class="mv__sub">' + esc(tierName(ctx.tier) + " · " + regionName(ctx.region) + " · " + mapName(ctx.map)) + "</p>" +
      "</header>" +
      '<div class="mv__body hv__body">' +
        (per.length ? '<section class="mv-sec"><h3 class="mv-sec__h">By tier</h3>' + table + "</section>"
          : '<p class="dim">No ranked rates for ' + esc(h.name) + " here.</p>") +
        (P.patchChanges ? P.patchChanges.html(id, "h3") : "") +
      "</div>";
  }

  function close() {
    if (!dlg || !dlg.open) return;
    dlg.close();
    if (from && from.isConnected) from.focus({ preventScroll: true });
    from = null;
  }

  function open(id, ctx) {
    if (!ok() || !P.idx || !P.idx.heroes || !P.idx.heroes.has(id)) return false;
    if (!dlg) {
      dlg = document.createElement("dialog");
      dlg.className = "sv mv hv rk";
      dlg.setAttribute("aria-labelledby", "rk-title");
      dlg.innerHTML = '<div class="sv__box mv__box hv__box rk__box" tabindex="-1"></div>';
      box = dlg.firstChild;
      document.body.appendChild(dlg);
      dlg.addEventListener("click", (e) => { if (e.target === dlg || e.target.closest("[data-rk-close]")) close(); });
      dlg.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
    }
    from = ctx.from || document.activeElement;
    box.innerHTML = body(id, ctx);
    box.scrollTop = 0;
    if (!dlg.open) dlg.showModal();
    box.focus({ preventScroll: true });
    return true;
  }

  P.ranked = { ok: ok, rows: rows, load: load, loaded: (r) => !!region(r), open: open, close: close,
    tierName: tierName, regionName: regionName, mapName: mapName, data: () => D };
})();
