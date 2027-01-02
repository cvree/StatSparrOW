/* =====================================================================
   OWCS Comp Tracker — patches.v1.js  (hand-maintained)
   Overwatch balance patches, newest first. The site's time range offers
   "Since patch day" (assets/js/app/timerange.js): every map from the
   newest patch here on, with the rising / falling arrows comparing it
   against the patch before it — how the meta moved since the patch.

   When a balance patch drops, add one line at the top:
     date      the day it went live (YYYY-MM-DD, the live servers' day)
     owcsFrom  optional: the first OWCS match day played on it, when the
               tournament client stayed on the old patch for a while
               (the window then starts here instead of `date`)
     season    the season it belongs to. Until an OWCS match is played in the
               newest season, the time range labels its maps "Season 5" and
               "Patch" stays on the last patch that was played on.
     name      what people call it
     url       the patch notes

   Hotfixes that change no hero numbers do not get a line: they would
   reset the window without changing the meta. Nor do 6v6-only patches, since
   OWCS and Ranked here are 5v5 (2026-12-18 changed one 5v5 number, Junker
   Queen's Carnage; it is in patch_changes.v1.js).
   ===================================================================== */
window.OWCS_PATCHES = {
  patches: [
    { id: "2026-12-08", date: "2026-12-08", season: "Season 6", name: "Season 6 launch",
      url: "https://overwatch.blizzard.com/en-us/news/patch-notes/live/2026/12/" },
    { id: "2026-11-03", date: "2026-11-03", season: "Season 5", name: "Season 5 midseason",
      url: "https://overwatch.blizzard.com/en-us/news/patch-notes/live/2026/11/" },
    { id: "2026-10-06", date: "2026-10-06", season: "Season 5", name: "Season 5 launch",
      url: "https://overwatch.blizzard.com/en-us/news/patch-notes/live/2026/10/" },
  ],
};
