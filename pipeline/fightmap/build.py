#!/usr/bin/env python3
"""
build.py: fights + camera positions -> the site's fight maps.

Reads what the fightmap workflow committed (HUD rows and camera positions),
lays each point on its drawn floor plan, and writes one data file:

    python3 pipeline/fightmap/build.py            # write
    python3 pipeline/fightmap/build.py --check    # fail if out of date

The floor plans are drawn by hand in layouts/fightmap/<map>.json, which also
says how each 3D build lies on its plan.
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
from fightmap import stages  # noqa: E402

REPORTS = os.path.join(ROOT, "reports", "fightmap")
OUT_JS = os.path.join(ROOT, "assets", "data", "fight_maps.v1.js")
MAPS = ("nepal", "route66", "neonjunction")
STIFF = 9000.0                    # how gently the plan bends between pins
MIN_POINTS = 30                   # map points a frame must see to be trusted
FASTEST = 4.0                     # dashes and dives, against an ordinary run


def level(poses: list[dict]) -> np.ndarray:
    """Rotation to (east, north, up). People turn but rarely tilt their
    heads, so 'up' is the one direction every camera's right side avoids."""
    f, u = (np.array([p[k] for p in poses]) for k in "fu")
    right = np.cross(f, u)
    _, vec = np.linalg.eigh(right.T @ right)
    up = vec[:, 0] * np.sign(vec[:, 0] @ np.median(u, 0))
    e = np.cross(up, [1.0, 0, 0] if abs(up[0]) < 0.9 else [0, 1.0, 0])
    e /= np.linalg.norm(e)
    return np.array([e, np.cross(up, e), up])


def square_up(xy: np.ndarray) -> float:
    """The turn that lines walls up with the page: buildings are mostly
    right-angled, so their points bunch into the fewest rows and columns."""
    c = xy - np.median(xy, 0)
    r = np.percentile(np.abs(c), 85)
    c = c[(np.abs(c) < r).all(1)]
    best = (math.inf, 0.0)
    for deg in np.arange(0, 90, 0.5):
        a = math.radians(deg)
        q = c @ np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]]).T
        ent = 0.0
        for k in (0, 1):
            h = np.histogram(q[:, k], 160, (-r * 1.42, r * 1.42))[0] / len(q)
            ent -= float((h[h > 0] * np.log(h[h > 0])).sum())
        best = min(best, (ent, a))
    return best[1]


def tracked(t: np.ndarray, cam: np.ndarray) -> np.ndarray:
    """Frames that belong to a path a player could have run. A frame put in
    the wrong place shows as a jump no hero can make, so it ends up alone."""
    dt, step = np.diff(t), np.linalg.norm(np.diff(cam, axis=0), axis=1)
    near = dt <= 1.01
    pace = step[near] / dt[near]
    run = np.median(pace[pace > .15 * np.median(pace)])     # an ordinary run, in map units a second
    joined = near & (step <= FASTEST * run * dt)
    chain = np.concatenate([[0], np.cumsum(~joined)])
    return np.bincount(chain)[chain] >= 3


class Plan:
    """One reconstructed point, flattened to a top-down page."""

    def __init__(self, folder: str):
        d = json.load(open(os.path.join(folder, "poses-incremental.json"), encoding="utf-8"))
        z = np.load(os.path.join(folder, "points-incremental.npz"))
        self.videos = d["videos"]
        main = [p for p in d["poses"] if p["m"] == 0]
        self.asked, self.placed = d["frames"], len(main)
        R = level(main)
        cam = np.array([p["c"] for p in main]) @ R.T
        pts = z["xyz0"] @ R.T
        self.colour, self.seen = z["rgb0"], z["len0"]
        a = square_up(pts[self.seen >= 4][:, :2])
        turn = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
        self.cam, self.pts = cam @ turn.T, pts @ turn.T
        ok = np.array([p["n"] >= MIN_POINTS for p in main]) & tracked(np.array([p["t"] for p in main]), self.cam)
        mid = np.median(self.cam[ok], 0)
        far = np.linalg.norm(self.cam[:, :2] - mid[:2], axis=1)
        self.reach = float(np.percentile(far[ok], 96)) * 1.25
        tall = np.abs(self.cam[:, 2] - mid[2]) < self.reach * 0.6
        self.mid, self.good = mid, ok & tall & (far < self.reach)
        self.at = {round(p["t"], 1): i for i, p in enumerate(main)}

    def page(self, xy: np.ndarray) -> np.ndarray:
        """Flat positions on a page one unit across, y down."""
        return (xy[:, :2] - self.mid[:2]) / self.reach * [1, -1]


def warp(pins: list[list[float]]):
    """A smooth bend (thin-plate spline) that carries each pin's first point
    to its second; a heavier pin is held tighter."""
    q = np.array(pins, float)
    src, dst, n = q[:, :2], q[:, 2:4], len(q)

    def pull(x):
        r2 = ((x[:, None] - src[None]) ** 2).sum(2)
        return r2 * np.log(r2 + 1e-9) / 2
    P = np.c_[np.ones(n), src]
    A = np.block([[pull(src) + np.diag(STIFF / q[:, 4]), P], [P.T, np.zeros((3, 3))]])
    c = np.linalg.solve(A, np.r_[dst, np.zeros((3, 2))])
    return lambda x: pull(x) @ c[:n] + np.c_[np.ones(len(x)), x] @ c[n:]


def merged(name: str, plan: Plan) -> dict:
    """{(video, second): camera} in the plan's own space, from every build of
    this point that agrees with it (merge.py)."""
    from fightmap.merge import similarity
    with open(os.path.join(REPORTS, f"{name}.json"), encoding="utf-8") as f:
        at = {(r[0], r[1]): np.array(r[2:5]) for r in json.load(f)["at"]}
    own = {(plan.videos[int(t // 1e6)], round(t % 1e6, 1)): i for t, i in plan.at.items()}
    both = [k for k in at if k in own and plan.good[own[k]]]
    s, q, t = similarity(np.array([at[k] for k in both]), np.array([plan.cam[own[k]] for k in both]))
    return {k: s * q @ v + t for k, v in at.items()}


class Floor:
    """A point's drawn floor plan, and where the rebuilt positions land on it.

    The drawing comes from layouts/fightmap/<map>.json. Its "fit" lays the
    3D build on the drawing: a turn, a scale and a shift, then pins that pull
    matching wall corners together. A point without a fit has no positions."""

    def __init__(self, d: dict):
        self.d, self.plan, self.spot = d, None, {}
        fit = d.get("fit")
        folder = fit and os.path.join(REPORTS, fit["build"])
        if not fit or not os.path.exists(os.path.join(folder, "poses-incremental.json")):
            return
        self.plan = p = Plan(folder)
        a = math.radians(fit["turn"])
        turn = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]]) * fit["scale"]
        cams = merged(fit["merged"], p)
        spot = warp(fit["pins"])(p.page(np.array(list(cams.values()))) @ turn.T + fit["at"])
        w, h = d["size"]
        self.spot = {k: [int(v) for v in q.round()] for (k, c), q in zip(cams.items(), spot)
                     if (q > 0).all() and (q < [w, h]).all() and np.linalg.norm(c[:2] - p.mid[:2]) < p.reach}

    def where(self, video: str, t: float) -> list[int] | None:
        return self.spot.get((video, t))

    def drawing(self) -> dict:
        """Both halves: the drawn one and its mirror."""
        d, axis = self.d, self.d["axis"]
        far, squeeze = d.get("far", math.inf), d.get("squeeze", 1)

        def flip(q):
            off = axis - q[0]
            return [round(axis + min(off, far) + max(0, off - far) * squeeze, 1), q[1]]

        def both(shapes):
            out = []
            for s in shapes:
                m = [flip(q) for q in s]
                if s[0][0] == axis:                       # starts on the axis: one shape across it
                    out.append(s[::-1] + m[1 if s[0] == m[0] else 0:])
                else:
                    out += [s, m]
            return out

        def dots(qs):
            return [q for s in qs for q in ([s] if s[0] == axis else [s, flip(s)])]
        steps = []
        for s in d.get("stairs", []):
            x0, y0, x1, y1 = s["box"]
            m1, m0 = flip([x0, 0])[0], flip([x1, 0])[0]
            steps += [[x0, y0, m1, y1, s["dir"]]] if x1 == axis else [[x0, y0, x1, y1, s["dir"]], [m0, y0, m1, y1, s["dir"]]]
        return {"name": d["name"], "size": d["size"], "outer": both([d["outer"]])[0], "holes": both(d["holes"]),
                "rooms": both(d["rooms"]), "ledges": both(d["ledges"]), "walls": both(d.get("walls", [])),
                "doors": both(d.get("doors", [])), "stairs": steps, "props": dots(d["props"]),
                "point": d["point"], "metre": d.get("metre"), "packs": dots(d["packs"]), "spawns": both(d["spawns"])}


class Road:
    """An Escort map's drawn floor plan. Its build is already in metres with up
    known (merge.py), so its "fit" is only a turn and a shift."""

    MARGIN = 3.0                  # metres a position may stand outside the drawn walls

    def __init__(self, d: dict):
        self.d, fit = d, d["fit"]
        with open(os.path.join(REPORTS, f"{fit['merged']}.json"), encoding="utf-8") as f:
            at = json.load(f)["at"]
        a = math.radians(fit["turn"])
        xy = np.array([r[2:4] for r in at]) * [1, -1]
        spot = (xy @ np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]]) - fit["at"]) * d["metre"]
        self.spot = {(r[0], r[1]): [int(v) for v in q.round()] for r, q in zip(at, spot)
                     if outside(d["outer"], q) <= self.MARGIN * d["metre"]}

    def where(self, video: str, t: float) -> list[int] | None:
        return self.spot.get((video, t))

    def drawing(self) -> dict:
        return {k: self.d.get(k, []) for k in ("name", "size", "metre", "outer", "holes", "rooms", "ledges", "walls", "doors",
                                               "props", "packs", "spawns", "route", "stops")} | {
            "point": self.d.get("point"),
            "stairs": [[*s["box"], s["dir"]] for s in self.d["stairs"]]}


def outside(shape: list[list[float]], q) -> float:
    """How far a spot is from the inside of a shape; 0 inside it."""
    a = np.array(shape, float)
    b = np.roll(a, -1, 0)
    cross = (a[:, 1] > q[1]) != (b[:, 1] > q[1])
    x = a[cross, 0] + (q[1] - a[cross, 1]) * (b[cross, 0] - a[cross, 0]) / (b[cross, 1] - a[cross, 1])
    if (x > q[0]).sum() % 2:
        return 0.0
    k = np.clip((((q - a) * (b - a)).sum(1) / ((b - a) ** 2).sum(1)), 0, 1)[:, None]
    return float(np.linalg.norm(a + k * (b - a) - q, axis=1).min())


def games(map_id: str) -> list[dict]:
    """Every read window of a map, with its teams from the broadcast index and
    its ten players and their heroes (who.py)."""
    out = []
    for f in sorted(glob.glob(os.path.join(REPORTS, f"{map_id}-hud-*", "hud-*.jsonl"))):
        video, k = os.path.basename(os.path.dirname(f)).split("-hud-")[1], os.path.basename(f)[4:-6]
        rows = [json.loads(ln) for ln in open(f, encoding="utf-8")]
        idx = json.load(open(os.path.join(ROOT, "data", "broadcast_maps", f"{video}.json"), encoding="utf-8"))
        mid = rows[len(rows) // 2]["t"]
        m = next(m for m in idx["maps"] if m["map"] == map_id and m["start"] - 60 <= mid <= m["end"] + 60)
        who = json.load(open(os.path.join(REPORTS, "who", f"{map_id}-{video}-{k}.json"), encoding="utf-8"))
        out.append({"video": video, "rows": rows, "teams": [(m.get(k) or {}).get("id") for k in ("team_a", "team_b")],
                    "names": [(m.get(k) or {}).get("name") for k in ("team_a", "team_b")],
                    "players": who["names"], "heroes": who["heroes"], "slot": dict(who["slot"])})
    return out


def hero(stints: list, t: float) -> str | None:
    """The hero a player is on at second t."""
    past = [h for since, h in stints if since <= t]
    return past[-1] if past else stints[0][1] if stints else None


def downs(rows: list[dict], t0: float) -> list[list]:
    """[from, to, slot] for every stretch a player is dead, in round time."""
    out = []
    for i in range(10):
        since = last = None
        for r in rows:
            if r["dead"]["ab"[i // 5]][i % 5] == "X":
                since, last = r["t"] if since is None else since, r["t"]
            elif since is not None and r["t"] - last > 1:           # one odd reading is not a return
                if last > since:
                    out.append([since - t0, last - t0, i])
                since = None
        if since is not None and last > since:
            out.append([since - t0, last - t0, i])
    return sorted(out)


def played(game: dict, rnd: dict, floor, names: list[str]) -> dict:
    """What a round holds on either kind of map: who stood where, on which
    hero, and who was dead. rnd["at"] ends each row with its stage."""
    rows, side = rnd["rows"], {"a": 0, "b": 1}
    t0, t1 = rows[0]["t"], rows[-1]["t"]
    spots, line = [], []
    for r, now in zip(rows, rnd["at"]):
        # a free camera floats over the fight: only a player's own view counts
        p = r["watched"] and floor.where(game["video"], r["t"])
        if p:
            # an unread name keeps its side: 10 and 11
            s = game["slot"].get(r["t"])
            s = 10 + side[r["watched"]] if s is None or s // 5 != side[r["watched"]] else s
            spots.append([*p, s, r["t"] - t0, names.index(now[-1])])
    for i, stints in enumerate(game["heroes"]):
        line += [[0, i, hero(stints, t0)]] + [[t - t0, i, h] for t, h in stints if t0 < t < t1]
    return {"t": t0, "d": t1 - t0, "heroes": line, "dead": downs(rows, t0), "at": spots}


def steps(rnd: dict, values: list[tuple]) -> list[list]:
    """[t, ...values] at every row where a value changes."""
    out = []
    for r, v in zip(rnd["rows"], values):
        if not out or list(v) != out[-1][1:]:
            out.append([r["t"] - rnd["rows"][0]["t"], *v])
    return out


def build(map_id: str) -> dict:
    with open(os.path.join(ROOT, "layouts", "fightmap", f"{map_id}.json"), encoding="utf-8") as f:
        drawn = json.load(f)
    stops = drawn.get("checkpoints")              # only a payload map has them
    capture = drawn.get("capture", 0) / 100       # only a Hybrid map has one
    floors = {k: (Road if stops else Floor)(drawn[k]) for k in "ABC" if k in drawn}
    floors = {k: f for k, f in floors.items() if f.spot}
    gs, rounds, fights = games(map_id), [], []
    side = {"a": 0, "b": 1, None: None}
    names = list(stages.HYBRID if capture else stages.ESCORT if stops else stages.STAGES)
    for g, game in enumerate(gs):
        cuts = [c / 100 for c in stops or []]
        found = stages.pushes(game["rows"], cuts, capture=capture) if stops else stages.fights(game["rows"])
        for rnd in stages.escort(game["rows"], cuts, capture=capture) if stops else stages.control(game["rows"]):
            floor = floors.get(rnd["point"])
            if not floor:
                continue
            r = {"g": g, "p": rnd["point"], **played(game, rnd, floor, names)}
            if stops:
                r["push"] = side[rnd["attack"]]
                r["score"] = steps(rnd, [(at,) for at, _ in rnd["at"]])
                if capture:                       # when the point fell, if it did
                    r["open"] = next((row["t"] - r["t"] for row, x in zip(rnd["rows"], stages.track(rnd["rows"])) if x >= capture * 0.8), None)
            else:
                r["score"] = steps(rnd, [(side[own], a, b) for own, a, b, _ in rnd["at"]])
            for f in found:
                if not r["t"] <= f["start"] <= r["t"] + r["d"]:
                    continue
                mid = (f["start"] + f["end"]) / 2
                fights.append({"r": len(rounds), "s": f["stage"], "t": f["start"] - r["t"], "d": f["end"] - f["start"],
                               "pct": f["pct"], "lost": f["lost"], "held": side[f["owner"]], "won": side[f["won"]],
                               "comp": [hero(x, mid) for x in game["heroes"]]})
            rounds.append(r)
    out = {"kind": "hybrid" if capture else "escort" if stops else "control", "stages": names, "points": {k: f.drawing() for k, f in floors.items()},
           "games": [{k: g[k] for k in ("video", "teams", "names", "players")} for g in gs],
           "rounds": rounds, "fights": fights}
    return out | ({"checkpoints": stops} if stops else {})


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Write the site's fight maps.")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    data = {"maps": {m: build(m) for m in MAPS}}
    text = ("/* GENERATED by pipeline/fightmap/build.py: where OWCS teams fight, by stage\n"
            "   of the round. Do not hand-edit. */\nwindow.OWCS_FIGHT_MAPS = "
            + json.dumps(data, separators=(",", ":")) + ";\n")
    if a.check:
        same = os.path.exists(OUT_JS) and open(OUT_JS, encoding="utf-8").read() == text
        print("fight maps:", "up to date" if same else "OUT OF DATE")
        return 0 if same else 1
    with open(OUT_JS, "w", encoding="utf-8") as f:
        f.write(text)
    for m, d in data["maps"].items():
        for k, p in d["points"].items():
            rs = [r for r in d["rounds"] if r["p"] == k]
            print(f"{m} {k} {p['name']}: {len(rs)} rounds, {sum(d['rounds'][f['r']]['p'] == k for f in d['fights'])} fights, "
                  f"{sum(len(r['at']) for r in rs)} positions, {sum(a[2] < 10 for r in rs for a in r['at'])} with a player")
    return 0


if __name__ == "__main__":
    sys.exit(main())
