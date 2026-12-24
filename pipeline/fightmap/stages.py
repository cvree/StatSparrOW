#!/usr/bin/env python3
"""
stages.py: from HUD readings to fights, and the stage of the game each was
fought in. Pure functions over hud.py's rows; no video.

A fight is a run of deaths with no gap longer than GAP seconds, the same
rule ScrimTime log tools use, so fights read off a VOD and fights from a
scrim log mean the same thing. Its stage is the state of the point when the
first player falls:

    first     the first fight of the round
    neutral   nobody holds the point yet
    held      a team holds it, under 70%
    seventy   a team holds it at 70% to 98%
    last      a team is at 99%
"""
from __future__ import annotations

GAP = 15.0
MIN_DEATHS = 2
STAGES = ("first", "neutral", "held", "seventy", "last")


def _vote(rows, i, get, span=4):
    """The commonest non-empty reading around row i."""
    seen = {}
    for r in rows[max(0, i - span):i + span + 1]:
        v = get(r)
        if v is not None:
            seen[v] = seen.get(v, 0) + 1
    return max(seen, key=seen.get) if seen else None


def rounds(rows: list[dict], gap: float = 25.0) -> list[list[dict]]:
    """Split at a change of point letter, or a long break with the capture
    percentages back near zero."""
    out, cur, letter = [], [], None
    for i, r in enumerate(rows):
        now = _vote(rows, i, lambda x: x.get("point"), 6)
        new = bool(cur) and now is not None and letter is not None and now != letter
        if cur and not new and r["t"] - cur[-1]["t"] > gap:
            before = max((p for x in cur[-10:] for p in (x.get("pct") or []) if p is not None), default=0)
            after = max((p for x in rows[i:i + 6] for p in (x.get("pct") or []) if p is not None), default=100)
            new = before > 40 and after < 10
        if new:
            out.append(cur)
            cur, letter = [], None        # the next letter names this round
        if now is not None:
            letter = now
        cur.append(r)
    # what is left under 40 s is a replay or the winner's screen
    return [r for r in out + ([cur] if cur else []) if r[-1]["t"] - r[0]["t"] >= 40]


def holder(rnd: list[dict], i: int, pa: list, pb: list, reach: float = 5.0) -> str | None:
    """Who holds the point at row i: the disc's colour, or, where overtime
    or an effect hides the disc, the side whose percentage is rising."""
    seen = _vote(rnd, i, lambda x: x.get("owner"), 3)
    if seen:
        return seen
    near = [k for k in range(len(rnd)) if abs(rnd[k]["t"] - rnd[i]["t"]) <= reach]
    up = {"a": pa[near[-1]] - pa[near[0]], "b": pb[near[-1]] - pb[near[0]]}
    side = max(up, key=up.get)
    return side if up[side] >= 2 else None


def percent(rows: list[dict], side: int) -> list[int | None]:
    """Capture % only rises in a round, by at most ~1 a second. Readings
    that break that are dropped, and gaps take the last good value."""
    seq = [(r["t"], (r.get("pct") or [None, None])[side]) for r in rows]
    good = [(t, v) for t, v in seq if v is not None]
    # longest chain of readings that could all be true
    best, prev = [1] * len(good), [-1] * len(good)
    for i in range(len(good)):
        for j in range(max(0, i - 60), i):
            dv, dt = good[i][1] - good[j][1], good[i][0] - good[j][0]
            if 0 <= dv <= 1.3 * dt + 2 and best[j] + 1 > best[i]:
                best[i], prev[i] = best[j] + 1, j
    keep, i = {}, max(range(len(good)), key=best.__getitem__) if good else -1
    while i >= 0:
        keep[good[i][0]] = good[i][1]
        i = prev[i]
    out, last = [], 0
    for t, _ in seq:
        last = keep.get(t, last)
        out.append(last)
    return out


def deaths(rows: list[dict], hold: int = 2, revive: float = 3.0) -> list[dict]:
    """One entry per player going from alive to dead. A state counts once
    `hold` readings in a row agree."""
    out = []
    for side in "ab":
        for slot in range(5):
            state, run, began, last_dead = False, 0, None, -99.0
            for r in rows:
                now = r["dead"][side][slot] == "X"
                if now == state:
                    run = 0
                    if state:
                        last_dead = r["t"]
                    continue
                run += 1
                began = r["t"] if run == 1 else began
                if run >= hold:
                    state, run = now, 0
                    if now and began - last_dead > revive:
                        out.append({"t": began, "side": side, "slot": slot})
    return sorted(out, key=lambda d: d["t"])


def fights(rows: list[dict], gap: float = GAP) -> list[dict]:
    out = []
    for n, rnd in enumerate(rounds(rows)):
        pa, pb = percent(rnd, 0), percent(rnd, 1)
        at = {r["t"]: i for i, r in enumerate(rnd)}
        letter = _vote(rnd, len(rnd) // 2, lambda x: x.get("point"), len(rnd))
        groups: list[list[dict]] = []
        for d in deaths(rnd):
            if groups and d["t"] - groups[-1][-1]["t"] <= gap:
                groups[-1].append(d)
            else:
                groups.append([d])
        groups = [g for g in groups if len(g) >= MIN_DEATHS]
        for k, g in enumerate(groups):
            i = at[g[0]["t"]]
            owner = holder(rnd, i, pa, pb)
            top = {"a": pa[i], "b": pb[i]}.get(owner, max(pa[i], pb[i]))
            lost = {s: sum(d["side"] == s for d in g) for s in "ab"}
            stage = ("first" if k == 0 else "last" if top >= 99 else
                     "neutral" if owner is None else "seventy" if top >= 70 else "held")
            out.append({"round": n + 1, "point": letter, "start": g[0]["t"], "end": g[-1]["t"],
                        "stage": stage, "owner": owner, "pct": [pa[i], pb[i]], "deaths": g,
                        "lost": [lost["a"], lost["b"]],
                        "won": None if lost["a"] == lost["b"] else "a" if lost["a"] < lost["b"] else "b"})
    return out
