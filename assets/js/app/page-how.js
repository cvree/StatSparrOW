/* =====================================================================
   OWCS Comp Tracker — app/page-how.js
   How it works (owner, 2026-12-07: "utterly minimise, no jargon"). The
   page is three short steps and a thank-you; this file only adds the
   link to the original spreadsheet and the admin copy button.
   ===================================================================== */
(function () {
  "use strict";
  const P = window.OWCS;
  const esc = P.esc;

  document.addEventListener("DOMContentLoaded", () => {
    const live = document.getElementById("credit-live");
    const src = window.OWCS_EXTERNAL_SUMMARY && window.OWCS_EXTERNAL_SUMMARY.source;
    if (live && src && src.viewUrl) {
      live.innerHTML = '<a href="' + esc(src.viewUrl) + '" target="_blank" rel="noopener">Open the spreadsheet ↗</a>';
    }
    document.addEventListener("click", (e) => {
      const c = e.target.closest("[data-copy]");
      if (c) P.copy(c.dataset.copy, "Copied");
    });
  });
})();
