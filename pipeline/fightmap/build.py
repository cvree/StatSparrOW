#!/usr/bin/env python3
"""
build.py: fights + camera positions -> the site's fight maps.

Reads what the fightmap workflow committed (HUD rows and camera positions),
lays each point flat, and writes one data file and one floor plan per point:

    python3 pipeline/fightmap/build.py            # write
    python3 pipeline/fightmap/build.py --check    # fail if out of date

The floor plan is the reconstruction itself seen from above, so nothing on
it is drawn by hand or taken from anyone's map art.
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
from fightmap import stages  # noqa: E402

REPORTS = os.path.join(ROOT, "reports", "fightmap")
OUT_JS = os.path.join(ROOT, "assets", "data", "fight_maps.v1.js")
OUT_IMG = os.path.join(ROOT, "assets", "img", "fightmaps")
SIZE = 1000                       # floor plan and coordinates, both square
MIN_POINTS = 30                   # map points a frame must see to be trusted
LEAD, TAIL = 4.0, 1.5             # seconds of play around the deaths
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
    """One reconstructed point, flattened to a SIZE x SIZE page."""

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
        q = (xy[:, :2] - self.mid[:2]) / self.reach
        return np.stack([(q[:, 0] + 1) / 2 * SIZE, (1 - q[:, 1]) / 2 * SIZE], 1)

    def where(self, video: str, t: float) -> list[int] | None:
        if video not in self.videos:
            return None
        i = self.at.get(round(self.videos.index(video) * 1e6 + t, 1))
        if i is None or not self.good[i]:
            return None
        x, y = self.page(self.cam[i:i + 1])[0]
        return [int(round(x)), int(round(y))]

    def draw(self, path: str) -> None:
        """Points stack up where there is a wall, so the plan is how many
        points each spot holds, on a log scale."""
        from PIL import Image
        keep = self.seen >= 3
        h = self.pts[keep][:, 2] - self.mid[2]
        band = np.exp(-(np.clip(np.abs(h) - self.reach * .12, 0, None) / (self.reach * .25)) ** 2)
        q = self.page(self.pts[keep])
        ink = np.histogram2d(q[:, 1], q[:, 0], SIZE, ((0, SIZE), (0, SIZE)), weights=band)[0]
        soft = cv2.GaussianBlur(ink.astype(np.float32), (0, 0), 1.6)
        top = np.percentile(soft[soft > .02], 97)
        a = np.clip(np.log1p(12 * soft / top) / math.log(13), 0, 1) ** 1.5 * 255
        a = a.astype(np.uint8)
        rgba = np.dstack([np.full_like(a, 150), np.full_like(a, 184), np.full_like(a, 222), a])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        Image.fromarray(rgba, "RGBA").save(path, "WEBP", quality=78, alpha_quality=70)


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


def build(map_id: str, draw: bool = True) -> dict:
    plans = {}
    for k in "ABC":
        folder = os.path.join(REPORTS, f"{map_id}-{k}")
        if os.path.exists(os.path.join(folder, "poses-incremental.json")):
            plans[k] = Plan(folder)
            if draw:
                plans[k].draw(os.path.join(OUT_IMG, f"{map_id}-{k.lower()}.webp"))
    gs, fights = games(map_id), []
    for g, game in enumerate(gs):
        for f in stages.fights(game["rows"]):
            plan = plans.get(f["point"])
            spots = []
            if plan:
                for r in game["rows"]:
                    # a free camera floats over the fight: only a player's own view counts
                    if f["start"] - LEAD <= r["t"] <= f["end"] + TAIL and r["watched"]:
                        p = plan.where(game["video"], r["t"])
                        if p:
                            spots.append([*p, 0 if r["watched"] == "a" else 1])
            side = {"a": 0, "b": 1, None: None}
            fights.append({"g": g, "p": f["point"], "s": f["stage"], "t": int(f["start"]),
                           "d": round(f["end"] - f["start"]), "pct": f["pct"], "lost": f["lost"],
                           "held": side[f["owner"]], "won": side[f["won"]],
                           "at": spots if len(spots) >= MIN_FRAMES else []})
    return {"points": {k: {"img": f"assets/img/fightmaps/{map_id}-{k.lower()}.webp",
                           "placed": p.placed, "frames": p.asked} for k, p in plans.items()},
            "games": [{"video": g["video"], "teams": g["teams"], "names": g["names"]} for g in gs],
            "fights": fights}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Write the site's fight maps.")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    data = {"size": SIZE, "stages": list(stages.STAGES),
            "maps": {m: build(m, not a.check) for m in ("nepal",)}}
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
            print(f"{m} {k}: {p['placed']}/{p['frames']} frames placed, "
                  f"{sum(bool(f['at']) for f in fs)}/{len(fs)} fights on the map")
    return 0


if __name__ == "__main__":
    sys.exit(main())
