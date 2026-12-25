#!/usr/bin/env python3
"""
merge.py: several 3D builds of one map -> one set of positions, in metres.

Each build is laid on the main one by the frames they share. A frame placed
by two builds must land in the same spot, or it is dropped; a frame placed
by one must lie on a path a player could have run.

    python3 pipeline/fightmap/merge.py route66 --main route66-all --metre 15.3

Writes reports/fightmap/<map>.json (positions) and <map>-cloud.npz (points, to
draw a plan from; not committed).
--metre is how many metres one unit of the main build is, from running pace:
players run 5.5 m/s.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
REPORTS = os.path.join(os.path.dirname(os.path.dirname(HERE)), "reports", "fightmap")
NEAR = 4.0                        # metres two builds may differ by
RUN = 5.5                         # metres a second
FASTEST = 4.0                     # dashes and dives, against a run


def load(folder: str) -> tuple[dict, dict]:
    """{model: {(video, t): (camera, forward, up, points seen)}} and the points."""
    d = json.load(open(f"{folder}/poses-incremental.json", encoding="utf-8"))
    models: dict = {}
    for p in d["poses"]:
        key = (d["videos"][int(p["t"] // 1e6)], round(p["t"] % 1e6, 1))
        models.setdefault(p["m"], {})[key] = (np.array(p["c"]), np.array(p["f"]), np.array(p["u"]), p["n"])
    return models, np.load(f"{folder}/points-incremental.npz")


def similarity(a: np.ndarray, b: np.ndarray):
    """The scale, turn and shift that best carry a onto b."""
    ma, mb = a.mean(0), b.mean(0)
    u, s, v = np.linalg.svd((b - mb).T @ (a - ma) / len(a))
    d = np.array([1, 1, np.sign(np.linalg.det(u @ v))])
    turn = u @ np.diag(d) @ v
    scale = (s * d).sum() / (((a - ma) ** 2).sum() / len(a))
    return scale, turn, mb - scale * turn @ ma


def lay(a: np.ndarray, b: np.ndarray, tol: float, tries: int = 3000, scales=(0.2, 5)):
    """The same, though some pairs are wrong. Returns it with the share of
    pairs that then lie within tol."""
    rng, best = np.random.default_rng(0), None
    for _ in range(tries):
        i = rng.choice(len(a), 3, replace=False)
        s, q, t = similarity(a[i], b[i])
        if not scales[0] < s < scales[1]:
            continue
        ok = np.linalg.norm(s * a @ q.T + t - b, axis=1) < tol
        if best is None or ok.sum() > best.sum():
            best = ok
    if best is None or best.sum() < 4:
        return None
    for _ in range(5):
        s, q, t = similarity(a[best], b[best])
        best = np.linalg.norm(s * a @ q.T + t - b, axis=1) < tol
    return s, q, t, float(best.mean())


def upright(main: dict) -> np.ndarray:
    from fightmap.build import level
    return level([{"f": v[1], "u": v[2]} for v in main.values()])


def merge(name: str, main_name: str, metre: float, least: float = 0.85, trust: dict | None = None) -> dict:
    from fightmap.reconstruct import payload
    track = payload(name) if trust else {}
    models, z = load(f"{REPORTS}/{main_name}")
    main = models[0]
    up = upright(main) * metre
    mid = np.median(np.array([v[0] for v in main.values()]), 0)
    seen: dict = {k: [up @ (v[0] - mid)] for k, v in main.items() if v[3] >= 30}
    spot = {k: up @ (v[0] - mid) for k, v in main.items()}          # each frame where the first build to hold it puts it
    clouds = [((z["xyz0"] - mid) @ up.T, z["rgb0"], z["len0"])]
    report, left = [], {}
    for folder in sorted(glob.glob(f"{REPORTS}/{name}-*")):
        b = os.path.basename(folder)
        if b != main_name and os.path.exists(f"{folder}/poses-incremental.json"):
            models, z = load(folder)
            lo, hi = (trust or {}).get(b, (0, 1))
            for m, frames in models.items():
                left[(b, m)] = ({k: v for k, v in frames.items() if lo <= track.get(k, lo) <= hi}, z)
    # a build that shares nothing with the main one can still join through
    # another, so the best fit goes first and the rest try again after it
    while left:
        fits = {}
        for key, (frames, z) in left.items():
            both = [k for k in frames if k in spot]
            fit = lay(np.array([frames[k][0] for k in both]), np.array([spot[k] for k in both]), NEAR, scales=(metre / 5, metre * 5)) if len(both) >= 15 else None
            if fit and fit[3] >= least:
                fits[key] = (*fit, len(both))
        if not fits:
            break
        key = max(fits, key=lambda k: (fits[k][3] >= 0.95, fits[k][4]))
        (frames, z), (s, q, t, share, n) = left.pop(key), fits[key]
        report.append([*key, len(frames), n, round(share, 2)])
        for k, v in frames.items():
            p = s * q @ v[0] + t
            spot.setdefault(k, p)
            if v[3] >= 30:
                seen.setdefault(k, []).append(p)
        if f"xyz{key[1]}" in z:
            clouds.append((s * z[f"xyz{key[1]}"] @ q.T + t, z[f"rgb{key[1]}"], z[f"len{key[1]}"]))
    rows, two, clash = [], 0, 0
    gap = []
    for (video, t), spots in sorted(seen.items()):
        p = np.array(spots)
        if len(p) > 1:
            two += 1
            off = np.linalg.norm(p - np.median(p, 0), axis=1)
            d = float(np.linalg.norm(p[0] - p[1]))
            if len(p) == 2 and d > NEAR or len(p) > 2 and (off < NEAR).sum() < 2:
                clash += 1
                continue
            gap.append(d)
            p = p[off < NEAR]
        rows.append([video, t, *np.mean(p, 0).round(2).tolist(), len(p)])
    # a lone reading must join a path; runs of three or more count
    keep, run = [], []

    def close():
        if len(run) >= 3 or any(r[5] > 1 for r in run):
            keep.extend(run)
    for r in rows:
        q = run[-1] if run else None
        if q and q[0] == r[0] and r[1] - q[1] <= 1.01 and \
                np.linalg.norm(np.subtract(r[2:5], q[2:5])) <= FASTEST * RUN * (r[1] - q[1]) + 0.5:
            run.append(r)
        else:
            close()
            run = [r]
    close()
    np.savez_compressed(f"{REPORTS}/{name}-cloud.npz", xyz=np.concatenate([c[0] for c in clouds]).astype(np.float32),
                        rgb=np.concatenate([c[1] for c in clouds]), seen=np.concatenate([c[2] for c in clouds]))
    print(f"{name}: {len(rows) + clash} frames placed, {two} by two builds or more, {clash} dropped as clashing, "
          f"{len(keep)} kept; builds differ by {np.median(gap) if gap else 0:.1f} m (median)")
    return {"map": name, "builds": report, "metre": metre, "at": keep}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Merge a map's 3D builds.")
    ap.add_argument("map")
    ap.add_argument("--main", required=True)
    ap.add_argument("--metre", type=float, required=True)
    ap.add_argument("--least", type=float, default=0.85, help="share of shared frames a build must agree on")
    ap.add_argument("--trust", action="append", default=[], metavar="build:from:to",
                    help="use a build only where the payload is this far along: past its own stretch it can fold")
    a = ap.parse_args(argv)
    trust = {b: (float(lo), float(hi)) for b, lo, hi in (x.split(":") for x in a.trust)}
    d = merge(a.map, a.main, a.metre, a.least, trust)
    json.dump(d, open(f"{REPORTS}/{a.map}.json", "w", encoding="utf-8"), separators=(",", ":"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
