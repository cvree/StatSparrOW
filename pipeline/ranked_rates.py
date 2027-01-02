#!/usr/bin/env python3
"""
ranked_rates.py — Blizzard's public hero statistics for ranked play.

Blizzard publishes pick, win and ban rates for every hero at
https://overwatch.blizzard.com/en-us/rates/ . The page embeds its data:
one <blz-data-table> whose `allrows` attribute holds a JSON list, one row
per hero:

    {"id": "ana", "cells": {"name": "Ana", "winrate": 46.7, "pickrate": 23.1,
     "banrate": 11.8}, "hero": {"role": "SUPPORT", "subrole": "tactician", ...}}

and its filters as plain <select>s (filter-rq-select, filter-tier-select,
...), so this reads the page's own option lists instead of guessing values.

What the site shows, always:
  * input  PC   ("Mouse & Keyboard"; never controller)
  * rq     2    ("Competitive - Role Queue"; 0 is Quick Play — checked on
                 every run against the page's own game-mode select)
and every tier x region x map the page offers (9 x 3 x 32 pages on 2026-12-07).

Output (all generated, never hand-edited):
  assets/data/ranked_rates.v1.js               window.OWCS_RANKED
      every tier x region on All Maps, plus the option lists (~25 KB; the
      Heroes page loads it with the page)
  assets/data/ranked_maps/<region>.v1.js       window.OWCS_RANKED_MAPS[region]
      every tier x map for one region (loaded only when a map is picked)

Rows are arrays aligned with `heroes` (our ids): [pick, win, ban] in
percent as Blizzard prints them; a hero the page does not list there is
null.

A run first fetches the 27 All Maps pages. When those match the committed
file (Blizzard refreshes about once a patch), it stops and writes nothing;
otherwise, or with --full, it fetches every map too.

It refuses to write (exit 1, nothing changed) when a page has no data
table, a column disappears, the page ignores a filter it was asked for,
the game-mode list no longer offers Competitive Role Queue, or most
heroes do not match ours. One new hero, or one Blizzard moved to another
subrole, does not stop it: the run publishes the rest, and the workflow
opens an issue naming the hero (--drift-file).

  python3 pipeline/ranked_rates.py              # daily run (see above)
  python3 pipeline/ranked_rates.py --full       # fetch every map now
  python3 pipeline/ranked_rates.py --dry-run    # fetch All Maps, print, write nothing
  python3 pipeline/ranked_rates.py --from-dir D # read saved pages (offline)
"""
from __future__ import annotations

import argparse
import html as htmllib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import hero_roles  # noqa: E402

OUT = ROOT / "assets" / "data" / "ranked_rates.v1.js"
MAPS_DIR = ROOT / "assets" / "data" / "ranked_maps"
SAMPLE = HERE / "sample_data.json"

BASE = "https://overwatch.blizzard.com/en-us/rates/"
INPUT = "PC"
RQ = "2"
RQ_LABEL = "Competitive - Role Queue"
VAR = "OWCS_RANKED"
MAPS_VAR = "OWCS_RANKED_MAPS"
SCHEMA = "ranked.v1"
COLS = ["pick", "win", "ban"]
CELL = {"pick": "pickrate", "win": "winrate", "ban": "banrate"}
UA = "Mozilla/5.0 (compatible; statsparrow-ranked/1.0)"
ALL_MAPS = "all-maps"

# Regions in the order the site lists them (the page lists them A-Z).
REGION_ORDER = ["Americas", "Europe", "Asia"]

# Blizzard's hero ids -> ours, where they differ (the rest are the same).
HERO_IDS = {
    "baptiste": "bap", "brigitte": "brig", "cassidy": "cass", "jetpack-cat": "jetcat",
    "junker-queen": "jq", "lifeweaver": "lw", "ramattra": "ram", "reinhardt": "rein",
    "roadhog": "hog", "soldier-76": "soldier", "symmetra": "sym", "torbjorn": "torb",
    "widowmaker": "widow", "wrecking-ball": "ball", "zenyatta": "zen",
}
# Blizzard's map slugs -> our map ids, where they differ. A map we do not
# know yet keeps Blizzard's slug and name.
MAP_IDS = {
    "antarctic-peninsula": "antarctic", "blizzard-world": "blizzworld", "circuit-royal": "circuit",
    "eichenwalde": "eich", "kings-row": "kingsrow", "lijiang-tower": "lijiang",
    "neon-junction": "neonjunction", "new-junk-city": "njc", "new-queen-street": "nqs",
    "route-66": "route66", "shambali-monastery": "shambali", "watchpoint-gibraltar": "gibraltar",
}


class RatesError(Exception):
    """The page is not what this reader expects: write nothing."""


# ------------------------------------------------------------------ parse
def _attr(tag: str, name: str) -> str | None:
    m = re.search(r'\s%s="([^"]*)"' % re.escape(name), tag)
    return htmllib.unescape(m.group(1)) if m else None


def parse_selects(page: str) -> dict[str, list[dict]]:
    """{select id: [{value, label, group}]} for the page's filter menus."""
    out = {}
    for m in re.finditer(r'<select[^>]*\sid="([^"]+)"[^>]*>(.*?)</select>', page, re.S):
        opts, group = [], None
        for g in re.finditer(r'<optgroup[^>]*\slabel="([^"]*)"|<option[^>]*\svalue="([^"]*)"[^>]*>([^<]*)', m.group(2)):
            if g.group(1) is not None:
                group = htmllib.unescape(g.group(1)).strip()
            else:
                label = htmllib.unescape(g.group(3)).replace(" ", " ").strip()
                opts.append({"value": htmllib.unescape(g.group(2)), "label": label, "group": group})
        out[m.group(1)] = opts
    return out


def parse_table(page: str) -> tuple[list[dict], dict]:
    """(rows, selected filters) from the page's <blz-data-table>."""
    m = re.search(r"<blz-data-table\b[^>]*>", page, re.S)
    if not m:
        raise RatesError("no <blz-data-table> on the page")
    tag = m.group(0)
    raw = _attr(tag, "allrows") or _attr(tag, "rows")
    if raw is None:
        raise RatesError("the data table has no rows attribute")
    try:
        rows = json.loads(raw)
    except json.JSONDecodeError as e:
        raise RatesError("the data table's rows are not JSON: %s" % e) from e
    cols = json.loads(_attr(tag, "columns") or "[]")
    have = {c.get("id") for c in cols}
    for c in CELL.values():
        if c not in have:
            raise RatesError("the table has no %r column (columns: %s)" % (c, sorted(have)))
    sel = {}
    sm = re.search(r'\sdata-selected="([^"]*)"', page)
    if sm:
        try:
            sel = json.loads(htmllib.unescape(sm.group(1)))
        except json.JSONDecodeError:
            sel = {}
    return rows, sel


def check_modes(selects: dict) -> None:
    """Competitive Role Queue must be rq=2, read off the page's own menu."""
    modes = {o["value"]: o["label"] for o in selects.get("filter-rq-select", [])}
    if modes.get(RQ, "").lower() != RQ_LABEL.lower():
        raise RatesError("game mode %s is %r on the page, not %r (modes: %s)" % (RQ, modes.get(RQ), RQ_LABEL, modes))
    inputs = {o["value"]: o["label"] for o in selects.get("filter-input-select", [])}
    if INPUT not in inputs:
        raise RatesError("input %r is no longer offered (inputs: %s)" % (INPUT, inputs))


def options(selects: dict) -> dict:
    """The tiers, regions and maps the page offers, in the site's order."""
    tiers = [[o["value"], o["label"]] for o in selects.get("filter-tier-select", [])]
    regs = {o["value"]: o["label"] for o in selects.get("filter-region-select", [])}
    regions = [[r, regs[r]] for r in REGION_ORDER if r in regs] + \
        [[r, regs[r]] for r in sorted(regs) if r not in REGION_ORDER]
    maps = [{"id": MAP_IDS.get(o["value"], o["value"]), "blz": o["value"], "name": o["label"], "mode": o["group"] or ""}
            for o in selects.get("filter-map-select", []) if o["value"] != ALL_MAPS]
    if not tiers or not regions or not maps:
        raise RatesError("the page lists no tiers, regions or maps")
    return {"tiers": tiers, "regions": regions, "maps": maps}


def our_heroes() -> dict[str, dict]:
    with open(SAMPLE, encoding="utf-8") as f:
        return {h["id"]: h for h in json.load(f)["heroes"]}


def hero_id(blz_id: str) -> str:
    return HERO_IDS.get(blz_id, blz_id)


def check_heroes(rows: list[dict], known: dict[str, dict]) -> list[str]:
    """What the site has to update, in words: heroes it does not know and
    subroles Blizzard moved. Neither makes another hero's rates wrong, so
    neither stops the run (Hudson alone stopped it from 2026-12-08 to
    2027-01-02); an unknown hero is left out until it is added."""
    out = ["%s is new: add it to sample_data.json, SUBROLES and, if our id differs, HERO_IDS" % r.get("id")
           for r in rows if hero_id(r.get("id", "")) not in known]
    for r in rows:
        if hero_id(r.get("id", "")) not in known:
            continue
        ours = hero_roles.subrole(hero_id(r["id"]))
        theirs = ((r.get("hero") or {}).get("subrole") or "").capitalize()
        if theirs and ours != theirs:
            out.append("%s: Blizzard says %s, SUBROLES says %s; update pipeline/hero_roles.py and run "
                       "hero_roles.py --write-js" % (r["id"], theirs, ours))
    if rows and len(out) * 2 > len(rows):
        raise RatesError("most heroes do not match ours, so the page has changed: " + "; ".join(out[:5]))
    return out


def num(v):
    if v is None or isinstance(v, bool):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return round(x, 1) if 0 <= x <= 100 else None


def table_rows(rows: list[dict], order: list[str]) -> list:
    """Rows aligned with `order` (our ids): [pick, win, ban] or null."""
    by = {hero_id(r["id"]): r.get("cells") or {} for r in rows}
    out = []
    for h in order:
        c = by.get(h)
        if c is None:
            out.append(None)
            continue
        vals = [num(c.get(CELL[k])) for k in COLS]
        out.append(vals if any(v is not None for v in vals) else None)
    return out


# ------------------------------------------------------------------ fetch
def url_for(tier: str, region: str, map_slug: str = ALL_MAPS) -> str:
    q = {"input": INPUT, "map": map_slug, "region": region, "role": "All", "rq": RQ, "tier": tier}
    return BASE + "?" + urllib.parse.urlencode(q)


class Fetcher:
    """Polite: one request at a time, a pause between them, a few retries."""

    def __init__(self, delay: float = 0.8, tries: int = 4, from_dir: Path | None = None):
        self.delay, self.tries, self.from_dir = delay, tries, from_dir
        self.n = 0
        self.drift: list[str] = []   # what check_heroes found, once each

    def get(self, tier: str, region: str, map_slug: str = ALL_MAPS) -> str:
        if self.from_dir:
            p = self.from_dir / ("%s_%s_%s.html" % (tier, region, map_slug))
            if not p.exists():
                p = self.from_dir / "default.html"
            return p.read_text(encoding="utf-8")
        url = url_for(tier, region, map_slug)
        last = None
        for i in range(self.tries):
            if self.n:
                time.sleep(self.delay * (1 + i * 2))
            self.n += 1
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US"})
                with urllib.request.urlopen(req, timeout=40) as r:
                    return r.read().decode("utf-8")
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                last = e
        raise RatesError("could not fetch %s: %s" % (url, last))


def read_page(fx: Fetcher, tier: str, region: str, map_slug: str, known: dict) -> list[dict]:
    page = fx.get(tier, region, map_slug)
    rows, sel = parse_table(page)
    if not fx.from_dir:
        want = {"input": INPUT, "rq": RQ, "tier": tier, "region": region, "map": map_slug}
        off = {k: (sel.get(k), v) for k, v in want.items() if str(sel.get(k)) != v}
        if off:
            raise RatesError("the page ignored filters %s for %s" % (off, url_for(tier, region, map_slug)))
    for line in check_heroes(rows, known):
        if line not in fx.drift:
            fx.drift.append(line)
            print("::warning::ranked: " + line)
    return rows


# ------------------------------------------------------------------ write
def render_main(doc: dict) -> str:
    return ("/* GENERATED by pipeline/ranked_rates.py: ranked hero pick, win and ban\n"
            "   rates (PC, Competitive Role Queue), every tier and region, all maps.\n"
            "   Do not hand-edit. */\n"
            "window.%s = %s;\n" % (VAR, json.dumps(doc, separators=(",", ":"), ensure_ascii=False)))


def render_region(region: str, doc: dict) -> str:
    return ("/* GENERATED by pipeline/ranked_rates.py: ranked rates by map, %s. Do not hand-edit. */\n"
            "window.%s = window.%s || {};\n"
            "window.%s[%s] = %s;\n" % (region, MAPS_VAR, MAPS_VAR, MAPS_VAR, json.dumps(region),
                                       json.dumps(doc, separators=(",", ":"), ensure_ascii=False)))


def read_js(path: Path, var: str) -> dict | None:
    if not path.exists():
        return None
    m = re.search(r"window\.%s\s*=\s*(\{.*\});\s*$" % re.escape(var), path.read_text(encoding="utf-8"), re.S)
    try:
        return json.loads(m.group(1)) if m else None
    except json.JSONDecodeError:
        return None


def read_region(region: str) -> dict | None:
    """A region's map file, as written by render_region."""
    path = region_file(region)
    if not path.exists():
        return None
    m = re.search(r"window\.%s\[%s\]\s*=\s*(\{.*\});\s*$" % (MAPS_VAR, re.escape(json.dumps(region))),
                  path.read_text(encoding="utf-8"), re.S)
    try:
        return json.loads(m.group(1)) if m else None
    except json.JSONDecodeError:
        return None


def region_file(region: str) -> Path:
    return MAPS_DIR / ("%s.v1.js" % region.lower())


def key(tier: str, place: str) -> str:
    return tier + "|" + place


def run(fx: Fetcher, full: bool = False, write: bool = True, log=print) -> int:
    known = our_heroes()
    first = fx.get("All", "Americas", ALL_MAPS)
    selects = parse_selects(first)
    check_modes(selects)
    opt = options(selects)
    order = sorted(known, key=lambda h: (known[h]["role"], known[h]["name"].lower()))
    tiers = [t[0] for t in opt["tiers"]]
    regions = [r[0] for r in opt["regions"]]

    data = {}
    for t in tiers:
        for r in regions:
            data[key(t, r)] = table_rows(read_page(fx, t, r, ALL_MAPS, known), order)
    log("ranked: %d all-maps pages read" % len(data))

    old = read_js(OUT, VAR)
    same = bool(old) and old.get("data") == data and old.get("heroes") == order and \
        all(region_file(r).exists() for r in regions)
    if same and not full:
        log("ranked: All Maps unchanged since %s; nothing to write." % old.get("fetched"))
        return 0

    by_region = {}
    if write or full:
        for r in regions:
            per = {}
            for t in tiers:
                for mp in opt["maps"]:
                    per[key(t, mp["id"])] = table_rows(read_page(fx, t, r, mp["blz"], known), order)
            by_region[r] = per
            log("ranked: %s, %d map pages read" % (r, len(per)))

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    doc = {
        "schema": SCHEMA, "fetched": now,
        "source": {"url": BASE, "input": INPUT, "rq": RQ, "mode": RQ_LABEL},
        "cols": COLS, "heroes": order,
        "tiers": opt["tiers"], "regions": opt["regions"], "maps": opt["maps"],
        "defaultTier": "Grandmaster" if "Grandmaster" in tiers else tiers[-1],
        "data": data,
    }
    if not write:
        log(json.dumps({k: doc[k] for k in ("tiers", "regions")}, ensure_ascii=False))
        log("ranked: dry run, nothing written")
        return 0
    MAPS_DIR.mkdir(parents=True, exist_ok=True)
    for r, per in by_region.items():
        region_file(r).write_text(render_region(r, {"fetched": now, "heroes": order, "data": per}), encoding="utf-8")
    OUT.write_text(render_main(doc), encoding="utf-8")
    log("ranked: wrote %s and %d region files" % (OUT.name, len(by_region)))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--full", action="store_true", help="fetch every map even if All Maps is unchanged")
    ap.add_argument("--dry-run", action="store_true", help="fetch All Maps only, print, write nothing")
    ap.add_argument("--from-dir", type=Path, help="read saved pages from this directory instead of fetching")
    ap.add_argument("--delay", type=float, default=0.8, help="seconds between requests (default 0.8)")
    ap.add_argument("--drift-file", type=Path, help="write the heroes the site has to update here, one per line")
    a = ap.parse_args(argv)
    fx = Fetcher(delay=a.delay, from_dir=a.from_dir)
    try:
        rc = run(fx, full=a.full, write=not a.dry_run)
        if a.drift_file:
            a.drift_file.write_text("".join("- %s\n" % d for d in fx.drift), encoding="utf-8")
        return rc
    except RatesError as e:
        print("ranked: FAILED — %s. Nothing was written; the last good data stays live." % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
