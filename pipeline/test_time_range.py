#!/usr/bin/env python3
"""
test_time_range.py — the site-wide time range (assets/js/app/timerange.js).

The time window is the most-used control on the site, so its rules are
held here:

  * the default ("auto", with no button of its own: owner, 2026-12-25) is the shortest window with 60+
    maps in view, else the one with the most. Windows count back from today,
    which the tests pin with OWCS_TODAY;
  * no window without maps is offered: 24 hours, 7 days and 30 days are the
    buttons when they have maps, longer windows fill in when they do not,
    and an empty choice shows the default and says so;
  * presets resolve to the dates they say, and a relative window carries
    the window of equal length before it, for the rising / falling arrows;
    every offered window opens as itself from a link, anything else opens
    the default;
  * there is no whole-season or per-stage range any more: the control does
    not offer one, and an old ?t=season / ?t=stage:… link opens the default;
  * a page can put a region menu in the bar;
  * the URL wins over the remembered choice, the remembered choice over
    the default, and anything malformed falls back rather than breaking;
  * older links (tiers' ?range= / ?asof= / ?from=, home's ?w=, comps'
    ?cw=) still open the window they meant;
  * every page that counts comps or heroes loads the module before its own
    script and gives the bar a place directly in <main>, so it can stay
    pinned under the header.

The module runs in Node over the committed export with a minimal stand-in
for the page; skips that half (saying so) when `node` is not installed.
Run: python3 pipeline/test_time_range.py
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
NODE = shutil.which("node")
MODULE = os.path.join(ROOT, "assets", "js", "app", "timerange.js")
EXPORT = os.path.join(ROOT, "assets", "data", "sheet_tiers.v1.js")
PATCHES = os.path.join(ROOT, "assets", "data", "patches.v1.js")

DRIVER = r"""
const fs = require("fs"), vm = require("vm");
const [modPath, exportPath, patchesPath] = process.argv.slice(1);
let buf = ""; process.stdin.on("data", (d) => buf += d); process.stdin.on("end", () => {
  const cases = JSON.parse(buf);
  const out = {};
  /* `day`: how many days after the newest map "today" is (0 unless given). */
  const run = (name, query, stored, fn, day) => {
    const store = {};
    if (stored) store["owcs.range.v1"] = JSON.stringify(stored);
    const url = new URL("http://x/page.html" + (query || ""));
    const ctx = { console, URL, Date, JSON, Math, Number, String, Object, Array, Map, Set, RegExp };
    ctx.window = ctx;
    ctx.sessionStorage = { getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = v; } };
    ctx.document = { querySelectorAll: () => [], addEventListener: () => {}, getElementById: () => null };
    ctx.OWCS = { esc: (s) => String(s), fmtDate: (d) => d,
      qs: (k) => url.searchParams.get(k),
      setQs: (kv) => { Object.keys(kv).forEach((k) => { if (kv[k] == null || kv[k] === "") url.searchParams.delete(k); else url.searchParams.set(k, kv[k]); }); } };
    vm.createContext(ctx);
    vm.runInContext(fs.readFileSync(exportPath, "utf8"), ctx);
    ctx.OWCS_TODAY = new Date(Date.parse(ctx.OWCS_SHEET_TIERS.dates.max) + (day || 0) * 864e5).toISOString().slice(0, 10);
    if (!/^noPatch/.test(name)) vm.runInContext(fs.readFileSync(patchesPath, "utf8"), ctx);
    vm.runInContext(fs.readFileSync(modPath, "utf8"), ctx);
    out[name] = fn(ctx.OWCS.timeRange, ctx, url, store);
  };
  const pick = (r) => ({ key: r.key, from: r.from, to: r.to, days: r.days, prev: r.prev });
  run("default", "", null, (TR, ctx) => ({ r: pick(TR.resolve()), max: ctx.OWCS_SHEET_TIERS.dates.max, min: ctx.OWCS_SHEET_TIERS.dates.min,
    def: TR.DEFAULT }));
  run("region", "", null, (TR, ctx) => {
    const T = ctx.OWCS_SHEET_TIERS;
    /* A home region's games include the Asia championship / LAN games its teams played. */
    const HOME = ["na", "emea", "korea", "japan", "china", "pacific"];
    const home = (t) => ((T.teams || {})[t] || [])[1];
    const inR = (m, r) => m.r === r || (HOME.includes(r) && m.r && !HOME.includes(m.r) && (home(m.a) === r || home(m.b) === r));
    const latest = (r) => T.matches.filter((m) => m.d && inR(m, r)).reduce((d, m) => (!d || m.d > d ? m.d : d), null);
    const regions = [...new Set(T.matches.map((m) => m.r).filter(Boolean))];
    return regions.map((r) => ({ r, to: TR.resolve({ region: r }).to, latest: latest(r) }));
  });
  run("presets", "", null, (TR) => ["7", "30"].map((t) => { TR.set({ t }); return pick(TR.resolve()); }));
  run("url1", "?t=1", null, (TR) => TR.get().t);
  run("url14", "?t=14", null, (TR) => TR.get().t);
  run("url90", "?t=90", null, (TR) => TR.get().t);
  run("unknownUrl5", "?t=5", null, (TR) => TR.get().t);
  run("unknownUrlYear", "?t=365", null, (TR) => TR.get().t);
  run("noSeason", "?t=season", null, (TR) => { TR.set({ t: "season" }); return TR.get().t; });
  run("noStage", "?t=stage:stage-3", { t: "season" }, (TR) => TR.get().t);
  run("control", "", null, (TR) => {
    const el = { dataset: {}, classList: { add: () => {} }, setAttribute: () => {}, addEventListener: () => {},
      querySelector: () => null, innerHTML: "" };
    TR.mount(el, { regions: [["", "All regions"], ["na", "North America"], ["emea", "EMEA"]], region: "emea" });
    return el.innerHTML;
  });
  run("custom", "?t=custom&tf=2026-06-01&tt=2026-06-14", null, (TR) => pick(TR.resolve()));
  run("urlBeatsStore", "?t=7", { t: "30" }, (TR) => TR.get().t);
  run("storeBeatsDefault", "", { t: "30" }, (TR) => TR.get().t);
  run("badUrl", "?t=banana", { t: "nope" }, (TR) => TR.get().t);
  run("badCustom", "?t=custom&tf=2026-06-14&tt=2026-06-01", null, (TR) => TR.get().t);
  run("legacyRange", "?range=30", null, (TR) => TR.get().t);
  run("legacySeason", "?range=season", null, (TR) => TR.get().t);
  run("legacyStage", "?cs=stage-3", null, (TR) => TR.get().t);
  run("legacyAsof", "?range=30&asof=2026-06-30", null, (TR) => pick(TR.resolve()));
  run("legacyHome", "?w=season", null, (TR) => TR.get().t);
  run("legacyComps", "?cw=30", null, (TR) => TR.get().t);
  run("setWrites", "?range=60&asof=2026-06-30", null, (TR, ctx, url, store) => {
    TR.set({ t: "30" });
    return { search: url.search, stored: store["owcs.range.v1"] };
  });
  run("setDefaultClearsUrl", "?t=30", null, (TR, ctx, url) => { TR.set({ t: "auto" }); return url.search; });
  run("buildOpts", "", null, (TR) => TR.buildOpts());
  run("widen", "", null, (TR) => (TR.widenHtml().match(/data-t-widen="([^"]+)"/g) || []).map((m) => m.split('"')[1]));
  run("patch", "?t=patch", null, (TR, ctx) => {
    const r = TR.resolve();
    const el = { dataset: {}, classList: { add: () => {} }, setAttribute: () => {}, addEventListener: () => {},
      querySelector: () => null, innerHTML: "" };
    TR.mount(el, {});
    return { r: pick(r), patch: r.patch && r.patch.id, phrase: TR.phrase(), vs: TR.prevPhrase(),
      patches: ctx.OWCS_PATCHES.patches, max: ctx.OWCS_SHEET_TIERS.dates.max, html: el.innerHTML };
  });
  const bar = (TR, region) => {
    const res = { innerHTML: "" };
    const el = { dataset: {}, classList: { add: () => {} }, setAttribute: () => {}, addEventListener: () => {},
      querySelector: (q) => (q === "[data-tr-res]" ? res : null), innerHTML: "" };
    TR.mount(el, { region: region });
    return { html: el.innerHTML, res: res.innerHTML };
  };
  run("seasons", "", null, (TR, ctx) => {
    const T = ctx.OWCS_SHEET_TIERS, L = ctx.OWCS_PATCHES.patches, was = T.dates.max;
    L.length = 0;
    L.push({ id: "p3", date: TR.addDays(was, 2), season: "Season 6", name: "six" },
      { id: "p2", date: TR.addDays(was, -20), season: "Season 5", name: "five b" },
      { id: "p1", date: TR.addDays(was, -60), season: "Season 5", name: "five a" });
    const at = (a, b) => TR.pastSeason(TR.addDays(was, a), TR.addDays(was, b));
    const before = { latest: TR.latestPatch().id, bar: bar(TR, null).res, at: [at(-5, 0), at(-90, 0), at(-90, -80), at(3, 5)] };
    T.dates.max = TR.addDays(was, 3);      /* the first match on the new patch */
    return { before, after: TR.latestPatch().id, still: at(-5, 3) };
  }, 10);
  run("patchRemembered", "", { t: "patch" }, (TR) => TR.get().t);
  run("noPatchFile", "?t=patch", null, (TR) => {
    const el = { dataset: {}, classList: { add: () => {} }, setAttribute: () => {}, addEventListener: () => {},
      querySelector: () => null, innerHTML: "" };
    TR.mount(el, {});
    return { t: TR.get().t, vs: TR.prevPhrase(), offered: /value="patch"|data-t="patch"/.test(el.innerHTML) };
  });
  /* Auto against an independent count of the export, on match days, in
     a short and a long break, and past 90 days. */
  const DAYS = [1, 2, 3, 7, 14, 30, 60, 90];
  [0, 1, 4, 10, 18, 57, 120].forEach((day) => run("auto" + day, "", null, (TR, ctx) => {
    const T = ctx.OWCS_SHEET_TIERS;
    return { today: ctx.OWCS_TODAY, rows: [null, "na", "emea", "korea", "japan", "china", "pacific"].map((region) => {
      const HOME = ["na", "emea", "korea", "japan", "china", "pacific"];
      /* a map is a region's when either team is from there, wherever it was played */
      const home = (m, t) => ((T.teams || {})[t] || [])[1] || (HOME.indexOf(m.r) >= 0 ? m.r : null);
      const dates = T.maps.map((mp) => T.matches[mp.m]).filter((m) => m.d && (!region || home(m, m.a) === region || home(m, m.b) === region)).map((m) => m.d);
      const last = (n) => dates.filter((d) => d >= TR.addDays(ctx.OWCS_TODAY, -n)).length;
      const r = TR.resolve({ region }), b = bar(TR, region);
      return { region, r: Object.assign(pick(r), { use: r.use, old: r.old, first: r.first, label: r.label }),
        counts: DAYS.map((n) => [String(n), last(n)]), maps: TR.mapsIn(r.from, r.to, region), res: b.res,
        offered: (b.html.match(/<button type="button"[^>]* data-t="(\d+)"/g) || []).map((x) => x.match(/data-t="(\d+)"/)[1]),
        pressed: (b.html.match(/data-t="\d+" aria-pressed="true"/g) || []).map((x) => x.match(/\d+/)[0]),
        quick: TR.quickFor(region).quick };
    }) };
  }, day));
  run("empty", "?t=7", null, (TR) => { const r = TR.resolve(), b = bar(TR);
    return { t: TR.get().t, r: Object.assign(pick(r), { use: r.use, empty: r.empty }), phrase: TR.phrase(), html: b.html, res: b.res }; }, 18);
  run("emptyStored", "", { t: "1" }, (TR) => TR.resolve().empty, 18);
  run("clockBehind", "", null, (TR) => pick(TR.resolve()), -300);
  run("listeners", "", null, (TR) => { let seen = null; TR.onChange((r) => { seen = r.key; }); TR.set({ t: "30" }); return seen; });
  console.log(JSON.stringify(out));
});
"""


def add_days(iso: str, n: int) -> str:
    from datetime import date, timedelta
    return (date.fromisoformat(iso) + timedelta(days=n)).isoformat()


@unittest.skipUnless(NODE, "node is not installed")
class TimeRange(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = subprocess.run([NODE, "-e", DRIVER, MODULE, EXPORT, PATCHES], input="{}", capture_output=True,
                             text=True, encoding="utf-8", timeout=120)
        if out.returncode != 0:
            raise AssertionError(out.stderr)
        cls.o = json.loads(out.stdout)

    def autos(self):
        for day in (0, 1, 4, 10, 18, 57, 120):
            o = self.o["auto%d" % day]
            for row in o["rows"]:
                yield day, o["today"], row

    def test_auto_is_the_shortest_window_with_60_maps_else_the_fullest(self):
        self.assertEqual(self.o["default"]["def"], "auto")
        for day, today, row in self.autos():
            r, counts, why = row["r"], dict(row["counts"]), (day, row["region"], row["counts"], row["r"])
            self.assertEqual(r["key"], "auto", why)
            if not counts["90"]:
                self.assertTrue(r["old"], why)
                self.assertNotIn("Last", r["label"], why)
                self.assertGreater(row["maps"], 0, why)
                continue
            full = [t for t, n in row["counts"] if n >= 60]
            want = full[0] if full else next(t for t, n in row["counts"] if n == counts["90"])
            self.assertEqual(r["use"], want, why)
            self.assertEqual(row["maps"], counts[want], why)
            self.assertEqual(r["from"], add_days(today, -int(want)), why)

    def test_a_window_with_no_maps_is_never_offered(self):
        for day, _, row in self.autos():
            counts, why = dict(row["counts"]), (day, row["region"], row["counts"], row["offered"])
            self.assertEqual(sorted(row["offered"], key=int), [t for t, n in row["counts"] if n], why)
            self.assertLessEqual(len(row["quick"]), 4, why)
            self.assertEqual(row["pressed"], [] if row["r"]["old"] else [row["r"]["use"]], why)
            if not row["r"]["old"]:
                self.assertIn(row["r"]["use"], row["quick"], why)
            for t in ("7", "30"):
                if counts[t]:
                    self.assertIn(t, row["quick"], why)

    def test_the_bar_gives_the_match_days_and_the_age_of_the_last_one(self):
        for day, _, row in self.autos():
            self.assertIn(row["r"]["to"], row["res"])
            self.assertIn(row["r"]["first"], row["res"])
            if row["region"] is None:
                if day > 2:
                    self.assertIn("Last match %d days ago" % day, row["res"])
                else:
                    self.assertNotIn("ago", row["res"])

    def test_an_empty_choice_shows_autos_pick_and_says_so(self):
        e, auto = self.o["empty"], self.o["auto18"]["rows"][0]["r"]
        self.assertEqual((e["t"], e["r"]["empty"], e["r"]["use"]), ("7", "7", auto["use"]))
        self.assertEqual((e["r"]["from"], e["r"]["to"]), (auto["from"], auto["to"]))
        self.assertIn("No matches in the last 7 days", e["res"])
        self.assertEqual(e["phrase"], "the last %s days" % auto["use"])
        self.assertIn('data-t="%s" aria-pressed="true"' % auto["use"], e["html"])
        self.assertEqual(self.o["emptyStored"], "1")

    def test_a_slow_clock_still_reaches_the_newest_map(self):
        self.assertEqual(self.o["clockBehind"]["to"], self.o["default"]["max"])

    def test_a_region_ends_on_its_own_newest_map(self):
        for row in self.o["region"]:
            self.assertEqual(row["to"], row["latest"], row["r"])

    def test_presets_resolve_to_what_they_say(self):
        max_ = self.o["default"]["max"]
        self.assertEqual(len(self.o["presets"]), 2)
        for r, n in zip(self.o["presets"], (7, 30)):
            self.assertEqual((r["key"], r["to"], r["from"], r["days"]), (str(n), max_, add_days(max_, -n), n))
            self.assertEqual(r["prev"], {"from": add_days(max_, -2 * n), "to": add_days(max_, -n - 1), "days": n})

    def test_offered_windows_open_from_a_link_and_others_open_the_default(self):
        self.assertEqual(self.o["url1"], "1")
        self.assertEqual(self.o["url14"], "14")
        self.assertEqual(self.o["url90"], "90")
        # A window the control never offers opens Auto instead
        # of breaking.
        for k in ("unknownUrl5", "unknownUrlYear"):
            self.assertEqual(self.o[k], "auto", k)

    def test_no_season_or_stage_range(self):
        self.assertEqual(self.o["noSeason"], "auto")
        self.assertEqual(self.o["noStage"], "auto")
        html = self.o["control"]
        self.assertNotIn("season", html.lower())
        self.assertNotIn("stage", html.lower())

    def test_no_auto_button_and_custom_holds_the_rest(self):
        html = self.o["control"]
        quick = re.findall(r'<button type="button" data-t="([^"]+)"', html)
        # no Auto button (owner, 2026-12-25): the default presses its own
        self.assertNotIn("Auto", html)
        self.assertNotIn('data-t="auto"', html)
        self.assertLessEqual(len(quick), 4)
        self.assertEqual(len(re.findall(r'<button type="button" data-t="\d+" aria-pressed="true"', html)), 1)
        self.assertRegex(html, r'<button type="button" data-t-more[^>]*>Custom')
        sugg = re.search(r'<div class="trange__sugg">(.*?)</div>', html, re.S).group(1)
        more = re.findall(r'data-t="([^"]+)"', sugg)
        self.assertEqual(more[0], "patch")
        self.assertIn('class="trange__pick"', html)
        # On a phone it is one menu: the same buttons, then the
        # suggestions and "Pick dates…" under More.
        menu = re.search(r'<select class="input" data-t-select>.*?</select>', html, re.S).group(0)
        self.assertEqual(re.findall(r'<option value="([^"]+)"', menu), quick + more + ["custom"])
        self.assertIn('<optgroup label="More">', menu)

    def test_a_page_can_put_a_region_menu_in_the_bar(self):
        html = self.o["control"]
        reg = re.search(r'<select[^>]*data-t-region.*?</select>', html, re.S).group(0)
        self.assertIn('value="na"', reg)
        self.assertRegex(reg, r'value="emea" selected')

    def test_custom_dates(self):
        c = self.o["custom"]
        self.assertEqual((c["key"], c["from"], c["to"], c["days"]), ("custom", "2026-06-01", "2026-06-14", 14))
        self.assertEqual(c["prev"], {"from": "2026-05-18", "to": "2026-05-31", "days": 14})

    def test_url_then_memory_then_default(self):
        self.assertEqual(self.o["urlBeatsStore"], "7")
        self.assertEqual(self.o["storeBeatsDefault"], "30")
        self.assertEqual(self.o["badUrl"], "auto")
        self.assertEqual(self.o["badCustom"], "auto")

    def test_older_links_still_open_their_window(self):
        self.assertEqual(self.o["legacyRange"], "30")
        # season and stage links no longer have a window of their own
        self.assertEqual(self.o["legacySeason"], "auto")
        self.assertEqual(self.o["legacyStage"], "auto")
        a = self.o["legacyAsof"]
        self.assertEqual((a["key"], a["from"], a["to"]), ("custom", "2026-06-01", "2026-06-30"))
        self.assertEqual(self.o["legacyHome"], "auto")
        self.assertEqual(self.o["legacyComps"], "30")

    def test_a_change_is_written_to_the_url_and_remembered(self):
        w = self.o["setWrites"]
        self.assertEqual(w["search"], "?t=30")
        self.assertEqual(json.loads(w["stored"]), {"t": "30"})
        self.assertEqual(self.o["setDefaultClearsUrl"], "")
        self.assertEqual(self.o["listeners"], "30")

    def test_options_and_widening(self):
        b = self.o["buildOpts"]
        self.assertEqual(b["asOf"], self.o["default"]["max"])
        self.assertEqual(b["from"], self.o["default"]["r"]["from"])
        # wider windows only, and only ones that hold more maps
        self.assertTrue(set(self.o["widen"]) <= {"30", "90", "patch"}, self.o["widen"])


    def test_since_patch_day(self):
        o = self.o["patch"]
        # a patch no match has been played on yet waits: "Patch" stays on the one before
        played = [p for p in o["patches"] if (p.get("owcsFrom") or p["date"]) <= o["max"]]
        newest = max(played, key=lambda p: p.get("owcsFrom") or p["date"])
        start = newest.get("owcsFrom") or newest["date"]
        self.assertEqual(o["r"]["key"], "patch")
        self.assertEqual(o["patch"], newest["id"])
        self.assertEqual(o["r"]["from"], start)
        self.assertEqual(o["r"]["to"], o["max"])
        # the arrows compare against the patch before (or an equal window when there is none)
        self.assertEqual(o["r"]["prev"]["to"], add_days(start, -1))
        older = sorted((p.get("owcsFrom") or p["date"] for p in played), reverse=True)
        if len(older) > 1:
            self.assertEqual(o["r"]["prev"]["from"], older[1])
        self.assertIn(start, o["phrase"])
        self.assertEqual(o["vs"], "the previous patch")
        self.assertIn('data-t="patch"', o["html"])
        self.assertIn('<option value="patch" selected>', o["html"])
        self.assertEqual(self.o["patchRemembered"], "patch")

    def test_maps_from_before_the_newest_season_say_so(self):
        s = self.o["seasons"]
        self.assertEqual(s["before"]["latest"], "p2")
        self.assertIn(">Season 5<", s["before"]["bar"])
        self.assertEqual(s["before"]["at"], ["Season 5", "Season 5 and earlier", "Before Season 5", ""])
        # once the new season has a match, "Patch" moves on and the label goes
        self.assertEqual(s["after"], "p3")
        self.assertEqual(s["still"], "")

    def test_no_patch_on_record_means_no_patch_option(self):
        o = self.o["noPatchFile"]
        self.assertEqual(o["t"], "auto")
        self.assertEqual(o["vs"], "the previous window")
        self.assertFalse(o["offered"])


class EveryCompAndHeroPageHasTheBar(unittest.TestCase):
    PAGES = {  # page: (its own script, the bar's mount id)
        "index.html": ("page-home.js", "hm-range"),
        "stats.html": ("page-compbook.js", "cb-range"),
        "tiers.html": ("page-tiers.js", "tr-range"),
        "team.html": ("page-profiles.js", "pf-range"),
        "hero.html": ("page-profiles.js", "pf-range"),
        "draft.html": ("page-draft.js", "dl-range"),
        "versus.html": ("page-versus.js", "vs-range"),
    }

    def test_module_loads_before_the_page_and_the_bar_sits_in_main(self):
        for page, (script, mount) in self.PAGES.items():
            with open(os.path.join(ROOT, page), encoding="utf-8") as f:
                html = f.read()
            at_tr = html.find('src="assets/js/app/timerange.js"')
            at_page = html.find('src="assets/js/app/' + script + '"')
            self.assertGreater(at_tr, 0, page)
            self.assertGreater(at_page, at_tr, page)
            main = re.search(r'<main[^>]*>(.*?)</main>', html, re.S).group(1)
            # a direct child of <main>: not inside the page head or a panel,
            # or position: sticky stops at that parent's edge
            self.assertRegex(main, r'\n  <div id="' + mount + r'"></div>', page)

    def test_pages_read_the_shared_range_and_redraw_on_change(self):
        for script in ("page-home.js", "page-compbook.js", "page-tiers.js", "page-profiles.js", "page-draft.js", "page-versus.js"):
            with open(os.path.join(ROOT, "assets", "js", "app", script), encoding="utf-8") as f:
                js = f.read()
            self.assertIn("timeRange", js, script)
            self.assertIn("onChange(", js, script)

    def test_the_bar_is_pinned(self):
        with open(os.path.join(ROOT, "assets", "css", "owcs.css"), encoding="utf-8") as f:
            css = f.read()
        self.assertRegex(css, r"\.trange--sticky \{ position: sticky; top: var\(--header-h\);")


if __name__ == "__main__":
    unittest.main(verbosity=2)
