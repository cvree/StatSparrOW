/* =====================================================================
   StatSparrOW: app/patchchanges.js
   What the newest season changed on a hero, or a new hero's kit, from
   assets/data/patch_changes.v1.js. Used by the hero page and the Ranked
   hero dialog.

     P.patchChanges.html(heroId, tag)   the block under a <tag> heading
                                        (default h2), "" when there is
                                        nothing to say
   ===================================================================== */
(function () {
  "use strict";
  const P = window.OWCS;
  const C = window.OWCS_PATCH_CHANGES;
  if (!P) return;
  const esc = P.esc;
  const WORD = { up: "Stronger", down: "Weaker" }, MARK = { up: "▲", down: "▼" };

  function rows(list) {
    return '<ul class="pc-list">' + list.map((c) => '<li class="pc-row" data-dir="' + esc(c[0]) + '">' +
      '<span class="pc-row__mark">' + (WORD[c[0]] ? '<span aria-hidden="true">' + MARK[c[0]] + '</span><span class="visually-hidden">' +
        WORD[c[0]] + ": </span>" : '<span aria-hidden="true">•</span>') + "</span>" +
      '<span class="pc-row__what">' + esc(c[1]) + '</span><b class="pc-row__val">' + esc(c[2]) + "</b></li>").join("") + "</ul>";
  }
  function kit(title, list) {
    return '<div class="pc-kit"><h3 class="pc-kit__h">' + esc(title) + '</h3><dl class="pc-kit__l">' +
      list.map((x) => "<div><dt>" + esc(x[0]) + "</dt><dd>" + esc(x[1]) + "</dd></div>").join("") + "</dl></div>";
  }

  function html(id, tag) {
    if (!C) return "";
    const t = tag || "h2", add = (C.added || {})[id], list = (C.heroes || {})[id];
    if (!add && !list) return "";
    return '<section class="pc" id="patch-changes"><div class="pc__head"><' + t + ' class="pc__h">' +
      esc(add ? "New in " + C.season : C.season + " changes") + "</" + t + '><a class="sec-link" href="' + esc(C.url) +
      '" target="_blank" rel="noopener">Patch notes ↗</a></div>' +
      (add ? '<div class="pc-kits">' + kit("Abilities", add.abilities) + kit("Perks", add.perks) + "</div>" : "") +
      (list ? rows(list) : "") + "</section>";
  }

  P.patchChanges = { html: html, data: () => C || null };
})();
