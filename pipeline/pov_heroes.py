#!/usr/bin/env python3
"""
pov_heroes.py — which heroes each player POV shows.

A POV title names the player, the two teams and the event:

    [ Proper ] Shuriken Showdown | Zeta Division vs Crazy Raccoon | OWCS World Finals

but not the hero. The community spreadsheet import records, map by map,
which heroes each player played (assets/data/external_sheet/detail-*.js,
teams.a/b.players[].heroes). This finds the series the POV is from (the
same two teams, at the event the title names, the latest such series)
and lists the heroes that player played in it, most maps first. The Meta
page's POV filters read that list (assets/js/app/povfeed.js); the
series id goes on the video too (`series`), so the page dates the POV by
the day the series was played, not the day it was posted.

A POV whose series or player is not in the spreadsheet yet gets no
heroes; the next run tries again (pov-feed runs every three hours, after
the sheet sync has had its chance).

  python3 pipeline/pov_heroes.py     # rewrite pov_vods.v1.js with heroes
"""
from __future__ import annotations

import glob
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "assets" / "data"
TITLE = re.compile(r"^\s*\[\s*([^\]]+?)\s*\]\s*(.*?)\s*\|\s*(.+?)\s+vs\.?\s+(.+?)\s*\|\s*(.+?)\s*$", re.I)
OWCS = re.compile(r"\bOWCS\b|World Finals|Midseason|Champions Clash", re.I)

REGIONS = [("north america", r"\bNA\b|North America"), ("emea", r"\bEMEA\b"), ("korea", r"\bKorea\b"),
           ("japan", r"\bJapan\b"), ("china", r"\bChina\b"), ("pacific", r"\bPacific\b"), ("asia", r"\bAsia\b")]
EVENTS = [r"World Finals", r"Midseason", r"Champions Clash", r"Pre-Season|Bootcamp"]
PLAYOFF = r"Playoff|Final|Third Place|Semifinal|Quarterfinal|Upper|Lower|Bracket"
FORMATS = [r"Third Place", r"Grand Final", r"Semifinal", r"Quarterfinal", r"Group", r"Round Robin", r"Seeding", r"Swiss"]


def _load(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    m = re.search(r"=\s*(\{.*\})\s*;?\s*$", text, re.S)
    return json.loads(m.group(1)) if m else {}


def _details() -> dict:
    out = {}
    for f in sorted(glob.glob(str(DATA / "external_sheet" / "detail-*.js"))):
        text = Path(f).read_text(encoding="utf-8")
        m = re.search(r"Object\.assign\(\(window\.OWCS_EXTERNAL_DETAIL[^,]*,\s*(\{.*\})\);?\s*$", text, re.S)
        if m:
            out.update(json.loads(m.group(1)))
    return out


def norm(s) -> str:
    return re.sub(r"[^a-z0-9]", "", re.sub(r"^the\s+", "", str(s or "").lower()))


def loose(s) -> str:
    """'Risk' is 'Team Risk', 'Gatos Guappos' is 'Gatos Guapos' (as povfeed.js)."""
    return re.sub(r"(.)\1+", r"\1", re.sub(r"^team|team$|esports$|gaming$", "", norm(s)))


class Book:
    """The spreadsheet's teams, series and per-map player listings."""

    def __init__(self, tiers: dict, series: list, details: dict):
        self.names: dict[str, str] = {}
        self.loose: dict[str, str] = {}
        for tid, row in (tiers.get("teams") or {}).items():
            nm = row[0] if isinstance(row, list) else (row or {}).get("name")
            self.names[norm(nm)] = tid
            self.loose.setdefault(loose(nm), tid)
        self.series = series
        self.details = details

    @classmethod
    def from_repo(cls) -> "Book":
        tiers = _load(DATA / "sheet_tiers.v1.js")
        series = _load(DATA / "external_series.v1.js").get("series") or []
        return cls(tiers, series, _details())

    def team(self, name: str) -> str | None:
        return self.names.get(norm(name)) or (loose(name) and self.loose.get(loose(name))) or None

    def find_series(self, a: str, b: str, event: str) -> dict | None:
        """The series between teams a and b that `event` names."""
        pair = {a, b}
        best, best_key = None, None
        reg = next((name for name, rx in REGIONS if re.search(rx, event, re.I)), None)
        big = next((rx for rx in EVENTS if re.search(rx, event, re.I)), None)
        stage = re.search(r"Stage\s*(\d)", event, re.I)
        fmt = next((rx for rx in FORMATS if re.search(rx, event, re.I)), None)
        for s in self.series:
            if {s.get("teamA"), s.get("teamB")} != pair:
                continue
            raw = (s.get("stageRaw") or "") + " " + (s.get("event") or "")
            if big and not re.search(big, raw, re.I):
                continue
            if not big and reg and not raw.lower().startswith(reg):
                continue
            score = 0
            if stage:
                score += 10 if re.search(r"Stage\s*%s\b" % stage.group(1), raw, re.I) else -10
            f = s.get("format") or ""
            if fmt:
                score += 5 if re.search(fmt, f, re.I) else 0
            elif re.search(r"Playoff", event, re.I):
                score += 5 if re.search(PLAYOFF, f, re.I) else 0
            num = re.search(r"Stage\s*(\d)", raw)
            key = (score, int(num.group(1)) if num else 9, s.get("week") or 0, s.get("day") or 0, s.get("game") or 0)
            if best_key is None or key > best_key:
                best, best_key = s, key
        return best

    def heroes(self, series: dict, player: str) -> list[str]:
        """Heroes `player` played in `series`, most maps first."""
        count: dict[str, int] = {}
        first: dict[str, int] = {}
        want = norm(player)
        for mp in series.get("maps") or []:
            d = self.details.get(mp.get("id")) or {}
            for side in (d.get("teams") or {}).values():
                for pl in side.get("players") or []:
                    if norm(pl.get("playerRaw")) != want and norm((pl.get("player") or "")[2:]) != want:
                        continue
                    for h in pl.get("heroes") or []:
                        hid = h.get("hero")
                        if hid:
                            count[hid] = count.get(hid, 0) + 1
                            first.setdefault(hid, len(first))
        return sorted(count, key=lambda h: (-count[h], first[h]))


def attach(videos: list[dict], book: Book | None = None) -> int:
    """Set v["heroes"] on every OWCS POV the spreadsheet covers. Returns how many."""
    book = book or Book.from_repo()
    n = 0
    for v in videos:
        m = TITLE.match(v.get("title") or "")
        if not m or not OWCS.search(m.group(5)):
            v.pop("heroes", None)
            continue
        a, b = book.team(m.group(3)), book.team(m.group(4))
        s = book.find_series(a, b, m.group(5)) if a and b else None
        hs = book.heroes(s, m.group(1)) if s else []
        if hs:
            v["heroes"] = hs
            n += 1
        else:
            v.pop("heroes", None)
        # The series it is from, so the page can say the day it was PLAYED
        # (a POV is posted hours to days later; fact check, 2026-12-07).
        if s and s.get("id"):
            v["series"] = s["id"]
        else:
            v.pop("series", None)
    return n


def main() -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import pov_feed
    path = pov_feed.OUT
    text = path.read_text(encoding="utf-8")
    m = re.search(r"window\.%s\s*=\s*(\{.*\});?\s*$" % pov_feed.VAR, text, re.S)
    doc = json.loads(m.group(1))
    n = attach(doc["videos"])
    path.write_text(pov_feed.render(doc["videos"], doc["updated"]), encoding="utf-8")
    print("pov_heroes: heroes for %d of %d videos" % (n, len(doc["videos"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
