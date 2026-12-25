#!/usr/bin/env python3
"""
who.py: whose view the broadcast shows, and which hero every player is on.

The plate at the bottom left names the watched player. The same name stands
under one of the ten portraits at the top, and the portrait shows the hero.

    python3 pipeline/fightmap/who.py --windows 2835176280:7890:8790 --out DIR
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from difflib import SequenceMatcher

os.environ.setdefault("OMP_THREAD_LIMIT", "1")

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from fightmap import hud  # noqa: E402

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
PLATE = (136, 643, 144, 17)
NAME = (33, 104, 119)                       # half width, y from, y to
FACE_X = {"a": [63, 134, 205, 277, 348], "b": [935, 1007, 1077, 1149, 1220]}
FACE = (36, 77, 103)                        # width, y from, y to
BIG = (40, 588, 64, 80)                     # the watched player's portrait
SLOTS = [(s, k) for s in "ab" for k in range(5)]


def plate(img) -> str:
    return hud._ocr(hud.ink(hud.crop(img, PLATE)), LETTERS)


def names(img) -> list[str]:
    w, y0, y1 = NAME
    return [hud._ocr(hud.ink(img[y0:y1, hud.SLOT_X[s][k] - w:hud.SLOT_X[s][k] + w]), LETTERS) for s, k in SLOTS]


def faces(img) -> list[np.ndarray]:
    w, y0, y1 = FACE
    return [img[y0:y1, FACE_X[s][k]:FACE_X[s][k] + w] for s, k in SLOTS]


def slot(text: str, roster: list[str], side: str | None) -> int | None:
    """Which of the ten the plate names: the closest name on the watched
    side, when it is close and no other is nearly as close."""
    if len(text) < 2:
        return None
    fit = sorted(((SequenceMatcher(None, text, n).ratio(), i) for i, n in enumerate(roster)
                  if n and (side is None or SLOTS[i][0] == side)), reverse=True)
    if not fit or fit[0][0] < 0.6 or (len(fit) > 1 and fit[0][0] - fit[1][0] < 0.15):
        return None
    return fit[0][1]


def _row(item) -> dict:
    n, (t, path) = item
    img = cv2.imread(path)
    if img.shape[:2] != (720, 1280):
        img = cv2.resize(img, (1280, 720), interpolation=cv2.INTER_AREA)
    d = {"t": t, "plate": plate(img)}
    if n % 40 == 0:
        d["names"] = names(img)
    if n % 12 == 0:
        x, y, w, h = BIG
        d["faces"] = np.hstack([*faces(img), cv2.resize(img[y:y + h, x:x + w], (36, 26), interpolation=cv2.INTER_AREA)])
    return d


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Read who is on screen through map windows.")
    ap.add_argument("--windows", required=True, help="video:start:end[,video:start:end]")
    ap.add_argument("--layout", default="layouts/owcs_8c105lnzlam.json")
    ap.add_argument("--step", type=float, default=0.5)
    ap.add_argument("--cache", default="work/remote_frames")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    from concurrent.futures import ProcessPoolExecutor
    from fightmap import reconstruct as rec
    os.makedirs(a.out, exist_ok=True)
    layout = json.load(open(a.layout, encoding="utf-8"))
    for k, win in enumerate(a.windows.split(",")):
        video, s, e = win.split(":")
        kept = rec.live(rec.fetch(video, np.arange(float(s), float(e), a.step).round(1).tolist(), a.cache), layout)
        strips, at = [], []
        with ProcessPoolExecutor() as pool, open(f"{a.out}/who-{k}.jsonl", "w", encoding="utf-8") as f:
            for row in pool.map(_row, enumerate(kept), chunksize=16):
                face = row.pop("faces", None)
                if face is not None:
                    strips.append(face)
                    at.append(row["t"])
                f.write(json.dumps(row) + "\n")
        if strips:
            cv2.imwrite(f"{a.out}/faces-{k}.webp", np.vstack(strips), [cv2.IMWRITE_WEBP_QUALITY, 88])
            json.dump(at, open(f"{a.out}/faces-{k}.json", "w"))
        print(f"[fightmap] {win}: {len(kept)} live frames read", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
