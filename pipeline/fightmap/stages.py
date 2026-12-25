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

On an Escort map the stage is the stretch the payload is on:

    first     the first fight of the round
    leg1      before the first checkpoint
    leg2      between the checkpoints
    leg3      on the way to the end
    over      the attackers' clock has run out

A Hybrid map is the same with the capture point first:

    point     until the first point falls, then leg1 and on
"""
from __future__ import annotations

GAP = 15.0
MIN_DEATHS = 2
STAGES = ("first", "neutral", "held", "seventy", "last")
ESCORT = ("first", "leg1", "leg2", "leg3", "over")
HYBRID = ("first", "point", "leg1", "leg2", "over")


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


def state(owner: str | None, a: int, b: int) -> str:
    """The stage of a control round, from who holds the point and how far."""
    top = {"a": a, "b": b}.get(owner, max(a, b))
    return "last" if top >= 99 else "neutral" if owner is None else "seventy" if top >= 70 else "held"


def control(rows: list[dict], gap: float = GAP) -> list[dict]:
    """Each round of a Control map, second by second: its point, its rows, and
    for each row who holds the point, both percentages and the stage. The
    first fight's stage runs until that fight is over."""
    out = []
    for rnd in rounds(rows):
        pa, pb = percent(rnd, 0), percent(rnd, 1)
        who = [holder(rnd, i, pa, pb) for i in range(len(rnd))]
        gs = groups(rnd, gap)
        opened = gs[0][-1]["t"] if gs else rnd[-1]["t"]
        out.append({"point": _vote(rnd, len(rnd) // 2, lambda x: x.get("point"), len(rnd)), "rows": rnd,
                    "at": [(w, a, b, "first" if r["t"] <= opened else state(w, a, b))
                           for r, w, a, b in zip(rnd, who, pa, pb)]})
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


def groups(rnd: list[dict], gap: float = GAP) -> list[list[dict]]:
    """A round's deaths, gathered into fights."""
    out: list[list[dict]] = []
    for d in deaths(rnd):
        if out and d["t"] - out[-1][-1]["t"] <= gap:
            out[-1].append(d)
        else:
            out.append([d])
    return [g for g in out if len(g) >= MIN_DEATHS]


def tally(g: list[dict]) -> dict:
    lost = {s: sum(d["side"] == s for d in g) for s in "ab"}
    return {"start": g[0]["t"], "end": g[-1]["t"], "deaths": g, "lost": [lost["a"], lost["b"]],
            "won": None if lost["a"] == lost["b"] else "a" if lost["a"] < lost["b"] else "b"}


def _mid(rows, i, key, span=6):
    """The median reading around row i."""
    seen = sorted(r[key] for r in rows[max(0, i - span):i + span + 1] if r.get(key) is not None)
    return seen[len(seen) // 2] if seen else None


def runs(rows: list[dict], gap: float = 15.0) -> list[list[dict]]:
    """An Escort map's rounds: one side pushes from the start. Play stops
    between rounds, and then the other side pushes or the payload is back at
    the start. In overtime a flash hides the track, which reads as zero, so a
    zero without a stop in play is a missing reading, not a new round."""
    out, cur, side, far = [], [], None, 0.0
    for i, r in enumerate(rows):
        now = _vote(rows, i, lambda x: x.get("attack"), 6)
        stop = bool(cur) and r["t"] - cur[-1]["t"] > gap
        if cur and ((now and side and now != side) or (stop and far > 0.12 and (_mid(rows, i + 6, "track") or 0) < far - 0.12)):
            out.append(cur)
            cur, side, far = [], None, 0.0
        side = now or side
        at = r.get("track")
        if at is not None and at < 0.02 and far > 0.06:
            r = {**r, "track": None}
        far = max(far, _mid(rows, i, "track") or 0.0)
        cur.append(r)
    return [r for r in out + ([cur] if cur else []) if r[-1]["t"] - r[0]["t"] >= 40]


def left_on_clock(rnd: list[dict]) -> list[float | None]:
    """Seconds left at each row. The clock runs with the video and jumps up at
    a checkpoint, so a reading counts when others near it agree on when the
    clock would run out; rows between them are filled in."""
    seen = [(r["t"], r["clock"] + r["t"]) for r in rnd if r.get("clock") is not None and r["clock"] > 0]
    good = [(t, z) for t, z in seen if sum(abs(z - z2) < 2.5 for t2, z2 in seen if abs(t2 - t) < 30) >= 4]
    out = []
    for r in rnd:
        past = [z for t, z in good if t <= r["t"]]
        out.append(max(0.0, past[-1] - r["t"]) if past else None)
    return out


def track(rnd: list[dict]) -> list[float]:
    """How far the payload has come at each row, 0 to 1. It rolls forward by
    at most 2.5% a second and back by 1%, so readings that break that are
    dropped, and a row without a reading keeps the last one."""
    good = [(r["t"], r["track"]) for r in rnd if r.get("track") is not None]
    best, prev = [1] * len(good), [-1] * len(good)
    for i, (t, v) in enumerate(good):
        for j in range(max(0, i - 80), i):
            dt, dv = t - good[j][0], v - good[j][1]
            if -.01 * dt - .01 <= dv <= .025 * dt + .01 and best[j] + 1 > best[i]:
                best[i], prev[i] = best[j] + 1, j
    keep, i = {}, max(range(len(good)), key=best.__getitem__) if good else -1
    while i >= 0:
        keep[good[i][0]] = good[i][1]
        i = prev[i]
    held, last = [], 0.0
    for r in rnd:
        last = keep.get(r["t"], last)
        held.append({"track": last})
    return [_mid(held, i, "track", 2) for i in range(len(held))]


def escort(rows: list[dict], checkpoints: list[float], gap: float = GAP, capture: float = 0.0) -> list[dict]:
    """Each round of an Escort map, second by second: who pushes, its rows, and
    for each row the payload's percent and the stage. On a Hybrid map the
    track starts with the capture point, which takes up `capture` of it."""
    # a broadcast can open on a replay of the map before: play has a clock
    start = next((r["t"] for r in rows if (r.get("clock") or 0) > 60), 0) - 60
    out = []
    for rnd in runs([r for r in rows if r["t"] >= start]):
        # highlights shown after the round put the payload back: play ends there
        far = track(rnd)
        end = next((i for i in range(4, len(far)) if far[i] < far[i - 4] - .12), len(rnd))
        rnd = rnd[:end]
        clock, far, gs = left_on_clock(rnd), track(rnd), groups(rnd, gap)
        opened = gs[0][-1]["t"] if gs else rnd[-1]["t"]
        held = [bool(capture) and x < capture * 0.8 for x in far]
        far = [max(0.0, (x - capture) / (1 - capture)) for x in far]
        out.append({"point": "A", "attack": _vote(rnd, len(rnd) // 2, lambda x: x.get("attack"), len(rnd)), "rows": rnd, "groups": gs,
                    "at": [(round(x * 100, 1), "first" if r["t"] <= opened else "over" if c is not None and c <= 0
                            else "point" if h else f"leg{1 + sum(x >= k for k in checkpoints)}") for r, x, c, h in zip(rnd, far, clock, held)]})
    return out


def pushes(rows: list[dict], checkpoints: list[float], gap: float = GAP, capture: float = 0.0) -> list[dict]:
    """The fights of an Escort map. `owner` is the side pushing, `pct` how far
    the payload had come."""
    out = []
    for n, rnd in enumerate(escort(rows, checkpoints, gap, capture)):
        at = {r["t"]: now for r, now in zip(rnd["rows"], rnd["at"])}
        for g in rnd["groups"]:
            far, stage = at[g[0]["t"]]
            out.append({"round": n + 1, "point": "A", "owner": rnd["attack"],
                        "pct": [round(far) if rnd["attack"] == x else None for x in "ab"], "stage": stage, **tally(g)})
    return out


def fights(rows: list[dict], gap: float = GAP) -> list[dict]:
    out = []
    for n, rnd in enumerate(rounds(rows)):
        pa, pb = percent(rnd, 0), percent(rnd, 1)
        at = {r["t"]: i for i, r in enumerate(rnd)}
        letter = _vote(rnd, len(rnd) // 2, lambda x: x.get("point"), len(rnd))
        for k, g in enumerate(groups(rnd, gap)):
            i = at[g[0]["t"]]
            owner = holder(rnd, i, pa, pb)
            stage = "first" if k == 0 else state(owner, pa[i], pb[i])
            out.append({"round": n + 1, "point": letter, "stage": stage, "owner": owner,
                        "pct": [pa[i], pb[i]], **tally(g)})
    return out
