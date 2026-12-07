#!/usr/bin/env python3
"""Offline tests for pipeline/pov_feed.py (no network)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pov_feed as F  # noqa: E402

FAILS = []


def check(name, ok):
    print(("ok   " if ok else "FAIL ") + name)
    if not ok:
        FAILS.append(name)


XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns="http://www.w3.org/2005/Atom">
 <title>ObsSojourn</title>
 <entry>
  <yt:videoId>AAAAAAAAAAA</yt:videoId>
  <title>[ Proper ] Duplication Dynamo | Zeta Division vs Team Falcons | OWCS World Finals</title>
  <published>2026-12-03T22:00:14+00:00</published>
 </entry>
 <entry>
  <yt:videoId>not-an-id</yt:videoId>
  <title>bad id is skipped</title>
  <published>2026-12-03T22:00:14+00:00</published>
 </entry>
</feed>"""

got = F.parse_feed(XML)
check("parses one valid entry", len(got) == 1 and got[0]["id"] == "AAAAAAAAAAA")
check("normalises the time to UTC Z", got[0]["published"] == "2026-12-03T22:00:14Z")

old = [{"id": "BBBBBBBBBBB", "title": "old", "published": "2026-11-01T00:00:00Z", "duration": 600},
       {"id": "AAAAAAAAAAA", "title": "x", "published": "2026-12-03T22:00:14Z", "duration": 4529}]
merged = F.merge(old, got)
check("newest first", [v["id"] for v in merged] == ["AAAAAAAAAAA", "BBBBBBBBBBB"])
check("keeps a known duration the feed lacks", merged[0]["duration"] == 4529)
check("caps the list", len(F.merge(old, got, keep=1)) == 1)

js = F.render(merged, "2026-12-04T00:00:00Z")
check("renders the window global", js.startswith("/*") and "window.OWCS_POV_VODS = {" in js)

# ---- heroes per POV, from the spreadsheet (pipeline/pov_heroes.py)
import pov_heroes as H  # noqa: E402

tiers = {"teams": {"zeta": ["Zeta Division"], "falcons": ["Team Falcons"], "risk": ["Team Risk"]}}
series = [
    {"teamA": "zeta", "teamB": "falcons", "stageRaw": "Korea - Stage 3", "event": "OWCS Korea", "format": "Round Robin [Bo5]",
     "week": 1, "day": 1, "game": 1, "maps": [{"id": "m-old"}]},
    {"teamA": "falcons", "teamB": "zeta", "stageRaw": "Asia - Stage 3", "event": "OWCS Asia", "format": "Group Stage [Bo5]",
     "week": 1, "day": 1, "game": 2, "maps": [{"id": "m-grp"}]},
    {"teamA": "zeta", "teamB": "falcons", "stageRaw": "Asia - Stage 3", "event": "OWCS Asia", "format": "Third Place [Bo7]",
     "week": 2, "day": 3, "game": 1, "maps": [{"id": "m1"}, {"id": "m2"}]},
]
pl = lambda raw, *hs: {"playerRaw": raw, "player": "p-" + raw.lower(), "heroes": [{"hero": h, "n": i + 1} for i, h in enumerate(hs)]}
details = {
    "m-old": {"teams": {"a": {"players": [pl("Proper", "genji")]}}},
    "m-grp": {"teams": {"b": {"players": [pl("Proper", "sym")]}}},
    "m1": {"teams": {"a": {"players": [pl("Proper", "tracer", "echo")]}, "b": {"players": [pl("Hanbin", "jq")]}}},
    "m2": {"teams": {"a": {"players": [pl("proper", "echo")]}}},
}
book = H.Book(tiers, series, details)
check("a team is found by a looser name", book.team("Risk") == "risk" and book.team("The Zeta Division") == "zeta")
s3 = book.find_series("zeta", "falcons", "OWCS Asia Third Place")
check("the event picks the series (Third Place, not the group or Korea)", s3 is series[2])
check("a group-stage title picks the group series", book.find_series("zeta", "falcons", "OWCS Asia Stage 3 Group Stage") is series[1])
check("a region the teams never met in finds nothing", book.find_series("zeta", "falcons", "OWCS EMEA Stage 3") is None)
check("heroes most maps first, any letter case", book.heroes(s3, "Proper") == ["echo", "tracer"])
vids = [{"id": "AAAAAAAAAAA", "title": "[ Proper ] Duplication Dynamo | Zeta Division vs Team Falcons | OWCS Asia Third Place"},
        {"id": "BBBBBBBBBBB", "title": "[ Nobody ] X | Zeta Division vs Team Falcons | OWCS Asia Third Place", "heroes": ["ana"]},
        {"id": "CCCCCCCCCCC", "title": "[ Zeb ] Spear | Fisher College vs Briar Cliff | Collegiate Grand Finals"}]
check("attach counts the POVs it could name", H.attach(vids, book) == 1)
check("and stores their heroes", vids[0]["heroes"] == ["echo", "tracer"])
check("a player not in the sheet loses stale heroes", "heroes" not in vids[1])
check("non-OWCS uploads get none", "heroes" not in vids[2])

committed = F.read_existing()
check("the committed file reads back", len(committed) > 0 and all(F.VIDEO_ID.match(v["id"]) for v in committed))
hero_ids = {h["id"] for h in __import__("json").loads((Path(__file__).resolve().parent / "sample_data.json").read_text(encoding="utf-8"))["heroes"]}
check("committed POV heroes are known hero ids", all(set(v.get("heroes") or []) <= hero_ids for v in committed))
owcs_povs = [v for v in committed if H.TITLE.match(v["title"]) and H.OWCS.search(H.TITLE.match(v["title"]).group(5))]
check("the join still finds heroes for OWCS POVs", not owcs_povs or any(v.get("heroes") for v in owcs_povs))

if FAILS:
    print("%d failed" % len(FAILS))
    sys.exit(1)
print("all passed")
