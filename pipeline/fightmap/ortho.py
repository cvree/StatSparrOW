#!/usr/bin/env python3
"""
ortho.py: the ground of a map seen from straight above, from the broadcast.

Every placed camera sees some floor. Each frame is laid on the ground, and
each spot keeps the median of its closest views, so players and effects,
which move, wash out and the map stays. Walls stop the view: the 3D build
says where they are.

    python3 pipeline/fightmap/ortho.py --map route66 --out DIR
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
REPORTS = os.path.join(os.path.dirname(os.path.dirname(HERE)), "reports", "fightmap")
FOCAL, W, H = 509.1, 1280, 720
CELL = 0.1                        # metres
FAR, KEEP = 16.0, 21              # how far a view counts; views kept per spot
EYE = 1.6                         # metres from floor to camera


class Ground:
    """The floor's height and the walls, on a grid of one-metre squares."""

    def __init__(self, cams: np.ndarray, pts: np.ndarray):
        from scipy.spatial import cKDTree
        self.lo = np.percentile(cams[:, :2], 0.4, axis=0) - 14
        self.hi = np.percentile(cams[:, :2], 99.6, axis=0) + 14
        self.size = np.ceil((self.hi - self.lo) / CELL).astype(int)          # x, y
        n = np.ceil(self.hi - self.lo).astype(int)
        gx, gy = np.meshgrid(np.arange(n[0]) + .5, np.arange(n[1]) + .5)
        d, i = cKDTree(cams[:, :2]).query(np.c_[gx.ravel(), gy.ravel()] + self.lo, k=16)
        z = np.percentile(cams[:, 2][i], 15, axis=1) - EYE
        self.floor = cv2.GaussianBlur(z.reshape(gx.shape).astype(np.float32), (0, 0), 1.5)
        q = ((pts[:, :2] - self.lo) * 2).astype(int)
        ok = (q >= 0).all(1) & (q[:, 0] < n[0] * 2) & (q[:, 1] < n[1] * 2)
        h = pts[ok, 2] - self.floor[q[ok, 1] // 2, q[ok, 0] // 2]
        self.wall = np.zeros((n[1] * 2, n[0] * 2), np.float32)               # half-metre squares
        m = (h > 1.2) & (h < 4)
        np.add.at(self.wall, (q[ok][m, 1], q[ok][m, 0]), 1)
        self.wall = self.wall >= 6

    def reach(self, at: np.ndarray, height: float) -> np.ndarray:
        """How far each of 360 directions runs before a wall. A camera well
        above the walls sees over them."""
        if height > 6:
            return np.full(360, FAR * 2)
        r = np.arange(0.5, FAR, 0.5)
        a = np.radians(np.arange(360))[:, None]
        x = ((at[0] + r * np.cos(a) - self.lo[0]) * 2).astype(int).clip(0, self.wall.shape[1] - 1)
        y = ((at[1] + r * np.sin(a) - self.lo[1]) * 2).astype(int).clip(0, self.wall.shape[0] - 1)
        hit = self.wall[y, x]
        return np.where(hit.any(1), r[hit.argmax(1)] + 0.3, FAR * 2)


def lay(img, mask, cam, fwd, up, own: bool, g: Ground):
    """The grid cells a frame shows, with their colours and distances."""
    far = FAR if own else FAR * 2.2
    a, b = ((cam[:2] - far - g.lo) / CELL).astype(int), ((cam[:2] + far - g.lo) / CELL).astype(int)
    a, b = a.clip(0, g.size), b.clip(0, g.size)
    if (b - a < 2).any():
        return None
    ix, iy = np.meshgrid(np.arange(a[0], b[0]), np.arange(a[1], b[1]))
    ix, iy = ix.ravel(), iy.ravel()
    x, y = g.lo[0] + (ix + .5) * CELL, g.lo[1] + (iy + .5) * CELL
    fy, fx = (iy * CELL).astype(int).clip(0, g.floor.shape[0] - 1), (ix * CELL).astype(int).clip(0, g.floor.shape[1] - 1)
    d = np.stack([x - cam[0], y - cam[1], g.floor[fy, fx] - cam[2]], 1)
    depth = d @ fwd
    side = np.cross(fwd, up)
    flat = np.hypot(d[:, 0], d[:, 1])
    ok = (depth > 0.8) & (flat < far) & (-d[:, 2] > 0.13 * flat)             # not at a grazing angle
    u = W / 2 + FOCAL * (d @ side) / np.where(ok, depth, 1)
    v = H / 2 - FOCAL * (d @ up) / np.where(ok, depth, 1)
    ok &= (u > 4) & (u < W - 4) & (v > 130) & (v < H - 4)
    if own:                                                                  # the weapon and hands
        ok &= (v < 560) & ~((u > 620) & (v > 400))
    ok &= flat < g.reach(cam, cam[2] - g.floor[fy, fx].mean())[(np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 360).astype(int) % 360]
    ix, iy, u, v, dist = ix[ok], iy[ok], u[ok], v[ok], np.linalg.norm(d[ok], axis=1)
    if not len(ix):
        return None
    ui, vi = u.astype(int), v.astype(int)
    fine = mask[vi, ui] > 0
    return iy[fine] * g.size[0] + ix[fine], img[vi[fine], ui[fine]], dist[fine]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Lay the video on the ground.")
    ap.add_argument("--map", required=True)
    ap.add_argument("--cache", default="work/remote_frames")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    from fightmap import reconstruct as rec
    os.makedirs(a.out, exist_ok=True)
    cams = json.load(open(f"{REPORTS}/{a.map}-cams.json", encoding="utf-8"))
    z = np.load(f"{REPORTS}/{a.map}-cloud.npz")
    g = Ground(np.array([c[2:5] for c in cams]), z["xyz"][z["seen"] >= 3])
    n = int(g.size[0] * g.size[1])
    print(f"[fightmap] {a.map}: {g.size * CELL} m, {len(cams)} frames", flush=True)
    col = np.zeros((KEEP, n, 3), np.uint8)
    near = np.full((KEEP, n), 999, np.float32)
    count = np.zeros(n, np.uint16)
    paths = {}
    for v in sorted({c[0] for c in cams}):
        paths.update({(v, t): p for t, p in rec.fetch(v, sorted(c[1] for c in cams if c[0] == v), a.cache).items()})
    from fightmap import hud
    every = [p for p in paths.values()]
    mask = rec.overlay_mask(every[::max(1, len(every) // 400)])
    done = 0
    for c in cams:
        p = paths.get((c[0], c[1]))
        img = cv2.imread(p) if p else None
        if img is None:
            continue
        if img.shape[:2] != (H, W):
            img = cv2.resize(img, (W, H), interpolation=cv2.INTER_AREA)
        own = hud.read_watched(img) is not None
        got = lay(img, mask, np.array(c[2:5]), np.array(c[5:8]), np.array(c[8:11]), own, g)
        if got is None:
            continue
        cell, colour, dist = got
        worst = near[:, cell].argmax(0)                  # each view replaces the furthest one kept
        better = dist < near[worst, cell]
        near[worst[better], cell[better]] = dist[better]
        col[worst[better], cell[better]] = colour[better]
        count[cell] += 1
        done += 1
    print(f"[fightmap] {done} frames laid, {(count > 0).mean():.0%} of the grid seen", flush=True)
    out = np.zeros((n, 3), np.uint8)
    for k in range(1, KEEP + 1):                         # the middle of however many views a spot has
        at = np.minimum(count, KEEP) == k
        if at.any():
            order = np.argsort(near[:, at], axis=0)[:k]
            some = np.take_along_axis(col[:, at], order[..., None], axis=0)
            out[at] = np.median(some, axis=0)
    shape = (int(g.size[1]), int(g.size[0]))
    cv2.imwrite(f"{a.out}/ortho.webp", out.reshape(*shape, 3)[::-1], [cv2.IMWRITE_WEBP_QUALITY, 90])
    cv2.imwrite(f"{a.out}/views.png", np.minimum(count, 255).astype(np.uint8).reshape(shape)[::-1])
    json.dump({"lo": g.lo.tolist(), "cell": CELL, "size": g.size.tolist()}, open(f"{a.out}/ortho.json", "w"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
