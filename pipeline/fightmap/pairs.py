#!/usr/bin/env python3
"""
pairs.py: frames the 3D build puts on the same spot, side by side.

A folded build lays two places on top of each other. The eye settles it:
the two frames of a row show one place, or they do not.

    python3 pipeline/fightmap/pairs.py --pairs layouts/fightmap/pairs.json --out DIR
"""
import argparse
import json
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Frames said to be the same spot, side by side.")
    ap.add_argument("--pairs", required=True)
    ap.add_argument("--cache", default="work/remote_frames")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    from fightmap import reconstruct as rec
    os.makedirs(a.out, exist_ok=True)
    pairs = json.load(open(a.pairs, encoding="utf-8"))
    want: dict = {}
    for v, t, _, w, u, *_ in pairs:
        want.setdefault(v, set()).add(t)
        want.setdefault(w, set()).add(u)
    got = {(v, t): p for v, ts in want.items() for t, p in rec.fetch(v, sorted(ts), a.cache).items()}
    rows = []
    for v, t, x, w, u, y, *_ in pairs:
        row = []
        for key, pct in (((v, t), x), ((w, u), y)):
            img = cv2.imread(got[key]) if key in got else None
            img = np.zeros((288, 512, 3), np.uint8) if img is None else cv2.resize(img, (512, 288), interpolation=cv2.INTER_AREA)
            cv2.putText(img, f"{pct:.0%} {key[0][-4:]} {key[1]:.0f}", (6, 282), 0, .5, (255, 255, 255), 1, cv2.LINE_AA)
            row.append(img)
        rows.append(np.hstack(row))
    for i in range(0, len(rows), 7):
        cv2.imwrite(f"{a.out}/pairs-{i // 7}.jpg", np.vstack(rows[i:i + 7]), [cv2.IMWRITE_JPEG_QUALITY, 80])
    return 0


if __name__ == "__main__":
    sys.exit(main())
