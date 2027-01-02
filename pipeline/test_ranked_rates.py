#!/usr/bin/env python3
"""Offline tests for pipeline/ranked_rates.py (no network): the reader of
Blizzard's hero statistics page, against a saved copy of the page
(pipeline/fixtures/blizzard_rates/default.html), and the committed
assets/data/ranked_rates.v1.js and ranked_maps/*.v1.js."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hero_roles  # noqa: E402
import ranked_rates as R  # noqa: E402

FIX = HERE / "fixtures" / "blizzard_rates"
PAGE = (FIX / "default.html").read_text(encoding="utf-8")
FAILS = []


def check(name, ok):
    print(("ok   " if ok else "FAIL ") + name)
    if not ok:
        FAILS.append(name)


def raises(fn):
    try:
        fn()
    except R.RatesError:
        return True
    return False


# ------------------------------------------------------------ the page
sel = R.parse_selects(PAGE)
modes = {o["value"]: o["label"] for o in sel["filter-rq-select"]}
check("game modes read off the page", modes == {"0": "Quick Play - Role Queue", "2": "Competitive - Role Queue"})
check("rq=2 is Competitive Role Queue", modes[R.RQ] == R.RQ_LABEL)
check("PC is Mouse & Keyboard", {o["value"]: o["label"] for o in sel["filter-input-select"]}.get("PC") == "Mouse & Keyboard")
check("mode check passes on the real page", not raises(lambda: R.check_modes(sel)))
swapped = json.loads(json.dumps(sel))
for o in swapped["filter-rq-select"]:
    o["label"] = "Quick Play - Role Queue"
check("mode check fails when rq=2 stops being Competitive", raises(lambda: R.check_modes(swapped)))

opt = R.options(sel)
check("nine tiers, All first, Grandmaster and Champion last",
      len(opt["tiers"]) == 9 and opt["tiers"][0][0] == "All" and opt["tiers"][-1] == ["Grandmaster", "Grandmaster and Champion"])
check("regions in the site's order", [r[0] for r in opt["regions"]] == ["Americas", "Europe", "Asia"])
check("every map (31 on 2026-12-07), each with its mode", len(opt["maps"]) >= 30 and all(m["mode"] for m in opt["maps"]))
check("All Maps is not one of the maps", all(m["blz"] != R.ALL_MAPS for m in opt["maps"]))
catalog = json.loads((HERE / "sample_data.json").read_text(encoding="utf-8"))
our_maps = {m["id"] for m in catalog["maps"]}
unmapped = [m["blz"] for m in opt["maps"] if m["id"] not in our_maps]
check("every Blizzard map maps to one of ours (unmapped: %s)" % unmapped, not unmapped)
check("map ids are unique", len({m["id"] for m in opt["maps"]}) == len(opt["maps"]))

rows, selected = R.parse_table(PAGE)
check("54 heroes in the data table", len(rows) == 54)
check("the page echoes the filters it used", selected.get("rq") == "2" and selected.get("input") == "PC" and selected.get("tier") == "Grandmaster")
known = R.our_heroes()
check("every Blizzard hero id maps to one of ours", all(R.hero_id(r["id"]) in known for r in rows))
check("HERO_IDS only names heroes we have", set(R.HERO_IDS.values()) <= set(known))
check("hero check finds nothing on the real page", R.check_heroes(rows, known) == [])
check("Blizzard's subroles match SUBROLES",
      all(hero_roles.subrole(R.hero_id(r["id"])) == r["hero"]["subrole"].capitalize() for r in rows))
newcomer = rows + [{"id": "someone-new", "cells": {}, "hero": {}}]
check("an unknown hero is named, not fatal", [d.split()[0] for d in R.check_heroes(newcomer, known)] == ["someone-new"])
check("its row is left out and the others stay", R.table_rows(newcomer, ["ana"]) == R.table_rows(rows, ["ana"]))
check("a page of strangers still fails", raises(lambda: R.check_heroes([dict(r, id="x-" + r["id"]) for r in rows], known)))
moved = json.loads(json.dumps(rows))
moved[0]["hero"]["subrole"] = "bruiser"
check("a moved subrole is named, not fatal", len(R.check_heroes(moved, known)) == 1)
check("a page without the table fails", raises(lambda: R.parse_table("<html></html>")))
check("a missing ban column fails", raises(lambda: R.parse_table(PAGE.replace('banrate', 'nothing'))))

order = ["ana", "tracer", "nobody"]
got = R.table_rows(rows, order)
ana = next(r for r in rows if r["id"] == "ana")["cells"]
check("rows align with our hero order", got[0] == [ana["pickrate"], ana["winrate"], ana["banrate"]])
check("a hero the page does not list is null", got[2] is None)
check("numbers outside 0-100 are dropped", R.num(140) is None and R.num(-1) is None and R.num("x") is None and R.num(0) == 0)
url = R.url_for("Grandmaster", "Europe", "busan")
check("URLs always ask for PC and Competitive Role Queue", "input=PC" in url and "rq=2" in url and "map=busan" in url)

# ------------------------------------------------------- a whole run
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    R.OUT, R.MAPS_DIR = tmp / "ranked_rates.v1.js", tmp / "ranked_maps"
    logs = []
    fx = R.Fetcher(from_dir=FIX)
    check("an offline run succeeds", R.run(fx, log=logs.append) == 0)
    doc = R.read_js(R.OUT, R.VAR)
    check("it writes the main file", doc is not None and doc["schema"] == R.SCHEMA)
    check("with every tier x region", doc and len(doc["data"]) == 27)
    check("and one file per region", sorted(p.name for p in R.MAPS_DIR.glob("*.v1.js")) == ["americas.v1.js", "asia.v1.js", "europe.v1.js"])
    check("Grandmaster is the default tier", doc and doc["defaultTier"] == "Grandmaster")
    logs.clear()
    R.run(R.Fetcher(from_dir=FIX), log=logs.append)
    check("an unchanged All Maps writes nothing", any("unchanged" in l for l in logs))
    R.OUT, R.MAPS_DIR = HERE.parent / "assets" / "data" / "ranked_rates.v1.js", HERE.parent / "assets" / "data" / "ranked_maps"

# ---------------------------------------------- the committed files
doc = R.read_js(R.OUT, R.VAR)
check("assets/data/ranked_rates.v1.js reads back", doc is not None)
if doc:
    check("schema and source", doc["schema"] == R.SCHEMA and doc["source"]["input"] == "PC" and doc["source"]["rq"] == "2")
    check("every hero is ours", set(doc["heroes"]) <= set(known))
    check("columns are pick, win, ban", doc["cols"] == ["pick", "win", "ban"])
    tiers = [t[0] for t in doc["tiers"]]
    regions = [r[0] for r in doc["regions"]]
    check("every tier x region has rows",
          all(R.key(t, r) in doc["data"] and len(doc["data"][R.key(t, r)]) == len(doc["heroes"]) for t in tiers for r in regions))
    vals = [v for rows_ in doc["data"].values() for row in rows_ if row for v in row if v is not None]
    check("rates are percentages", vals and all(0 <= v <= 100 for v in vals))
    check("nothing mentions a controller or Quick Play", "Console" not in json.dumps(doc) and "Quick Play" not in json.dumps(doc))
    for r in regions:
        md = R.read_region(r)
        check("%s map file has every tier x map" % r,
              md is not None and all(R.key(t, m["id"]) in md["data"] for t in tiers for m in doc["maps"])
              and md["heroes"] == doc["heroes"])

if FAILS:
    print("\nFAILED: %d check(s)" % len(FAILS))
    sys.exit(1)
print("\nALL PASS")
