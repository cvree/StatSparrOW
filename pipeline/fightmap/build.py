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
STIFF = 9000.0                    # how gently the plan bends between pins
MIN_POINTS = 30                   # map points a frame must see to be trusted
LEAD, TAIL = 6.0, 2.0             # seconds of play around the deaths
FASTEST = 4.0                     # dashes and dives, against an ordinary run
AGREE = 0.08                      # two builds agree within this share of the area's radius
MIN_FRAMES = 3                    # placed frames a fight needs to be drawn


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


def fit(a: np.ndarray, b: np.ndarray):
    """The scale, turn and shift that lay a on b (Umeyama)."""
    x, y = a.mean(0), b.mean(0)
    U, S, V = np.linalg.svd((b - y).T @ (a - x))
    D = np.diag([1, 1, np.sign(np.linalg.det(U @ V))])
    R = U @ D @ V
    s = np.trace(np.diag(S) @ D) / max(((a - x) ** 2).sum(), 1e-12)
    return s, R, y - s * R @ x


def agreed(one: dict, two: dict) -> tuple[set[float], int]:
    """Frames that two separate builds of a point put in the same place, and
    how many both placed. A build can bolt a stretch of play on in the wrong
    spot and still look tidy; two builds rarely make the same mistake."""
    rng, best, shared = np.random.default_rng(0), set(), 0
    a = {round(p["t"], 1): p["c"] for p in one["poses"] if p["m"] == 0}
    for m in {p["m"] for p in two["poses"]}:
        b = {round(p["t"], 1): p["c"] for p in two["poses"] if p["m"] == m}
        T = sorted(set(a) & set(b))
        if len(T) < 20:
            continue
        shared += len(T)
        X, Y = np.array([a[t] for t in T]), np.array([b[t] for t in T])
        tol = AGREE * np.percentile(np.linalg.norm(Y - np.median(Y, 0), axis=1), 80)

        def near(idx):
            s, R, t = fit(X[idx], Y[idx])
            return np.linalg.norm(s * X @ R.T + t - Y, axis=1) < tol
        ok = max((near(rng.choice(len(T), 4, False)) for _ in range(3000)), key=np.sum)
        for _ in range(5):
            ok = near(ok) if ok.sum() >= 4 else ok
        if ok.sum() > len(best):
            best = {T[i] for i in np.flatnonzero(ok)}
    return best, shared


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


class Floor:
    """A point's drawn floor plan, and where the rebuilt positions land on it.

    The drawing comes from layouts/fightmap/<map>.json. Its "fit" lays the
    3D build on the drawing: a turn, a scale and a shift, then pins that pull
    matching wall corners together. A point without a fit has no positions."""

    def __init__(self, d: dict):
        self.d, self.plan = d, None
        fit = d.get("fit")
        folder = fit and os.path.join(REPORTS, fit["build"])
        if not fit or not os.path.exists(os.path.join(folder, "poses-incremental.json")):
            return
        self.plan = p = Plan(folder)
        a = math.radians(fit["turn"])
        turn = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]]) * fit["scale"]
        self.spot = warp(fit["pins"])(p.page(p.cam) @ turn.T + fit["at"])
        w, h = d["size"]
        self.good = p.good & (self.spot > 0).all(1) & (self.spot < [w, h]).all(1)

    def where(self, video: str, t: float) -> list[int] | None:
        if not self.plan or video not in self.plan.videos:
            return None
        i = self.plan.at.get(round(self.plan.videos.index(video) * 1e6 + t, 1))
        return [int(v) for v in self.spot[i].round()] if i is not None and self.good[i] else None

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
                "point": d["point"], "packs": dots(d["packs"]), "spawns": both(d["spawns"])}


def games(map_id: str) -> list[dict]:
    """Every read window of a map, with its teams from the broadcast index."""
    out = []
    for f in sorted(glob.glob(os.path.join(REPORTS, f"{map_id}-hud-*", "hud-*.jsonl"))):
        video = os.path.basename(os.path.dirname(f)).split("-hud-")[1]
        rows = [json.loads(ln) for ln in open(f, encoding="utf-8")]
        idx = json.load(open(os.path.join(ROOT, "data", "broadcast_maps", f"{video}.json"), encoding="utf-8"))
        mid = rows[len(rows) // 2]["t"]
        m = next(m for m in idx["maps"] if m["map"] == map_id and m["start"] - 60 <= mid <= m["end"] + 60)
        out.append({"video": video, "rows": rows, "teams": [(m.get(k) or {}).get("id") for k in ("team_a", "team_b")],
                    "names": [(m.get(k) or {}).get("name") for k in ("team_a", "team_b")]})
    return out


def build(map_id: str) -> dict:
    drawn = json.load(open(os.path.join(ROOT, "layouts", "fightmap", f"{map_id}.json"), encoding="utf-8"))
    floors = {k: Floor(drawn[k]) for k in "ABC" if k in drawn}
    gs, fights = games(map_id), []
    side = {"a": 0, "b": 1, None: None}
    for g, game in enumerate(gs):
        for f in stages.fights(game["rows"]):
            floor, spots = floors.get(f["point"]), []
            for r in game["rows"] if floor else []:
                # a free camera floats over the fight: only a player's own view counts
                if f["start"] - LEAD <= r["t"] <= f["end"] + TAIL and r["watched"]:
                    p = floor.where(game["video"], r["t"])
                    if p:
                        spots.append([*p, side[r["watched"]], round(r["t"], 1)])
            fights.append({"g": g, "p": f["point"], "s": f["stage"], "t": int(f["start"]),
                           "d": round(f["end"] - f["start"]), "pct": f["pct"], "lost": f["lost"],
                           "held": side[f["owner"]], "won": side[f["won"]],
                           "at": spots if len(spots) >= MIN_FRAMES else []})
    return {"points": {k: f.drawing() for k, f in floors.items()},
            "games": [{"video": g["video"], "teams": g["teams"], "names": g["names"]} for g in gs],
            "fights": fights}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Write the site's fight maps.")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    data = {"stages": list(stages.STAGES),
            "maps": {m: build(m) for m in ("nepal",)}}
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
            fs = [f for f in d["fights"] if f["p"] == k]
            print(f"{m} {k} {p['name']}: "
                  f"{sum(bool(f['at']) for f in fs)}/{len(fs)} fights on the map")
    return 0


if __name__ == "__main__":
    sys.exit(main())
