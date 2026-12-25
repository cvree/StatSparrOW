#!/usr/bin/env python3
"""
who.py: whose view the broadcast shows, and which hero every player is on.

The plate at the bottom left names the watched player. The same name stands
under one of the ten portraits at the top, and the portrait shows the hero.

    python3 pipeline/fightmap/who.py --windows 2835176280:7890:8790 --out DIR
    python3 pipeline/fightmap/who.py --digest     # raw readings -> reports/fightmap/who/

The digest names the heroes: each portrait is compared with one cut of every
hero (layouts/fightmap/heroes.png, in the order of heroes.json).
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from collections import Counter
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


def looks(crop) -> np.ndarray:
    """A portrait's colours, small and without its brightness or tint: the
    HUD dims a dead player and washes over a respawning one."""
    f = cv2.resize(cv2.cvtColor(crop[4:26, 3:32], cv2.COLOR_BGR2LAB), (12, 9), interpolation=cv2.INTER_AREA)
    f = f.astype(np.float32).reshape(-1, 3)
    f = (f - f.mean(0)).ravel()
    return f / (np.linalg.norm(f) + 1e-6)


def heroes(crops: list[np.ndarray], _cache={}) -> list[str | None]:
    """The hero in each portrait, or None where two fit nearly as well."""
    if not _cache:
        sheet = cv2.imread(os.path.join(hud.LETTERS, "heroes.png"))
        _cache["names"] = json.load(open(os.path.join(hud.LETTERS, "heroes.json"), encoding="utf-8"))
        w = FACE[0]
        _cache["cuts"] = np.array([looks(sheet[:, i * w:(i + 1) * w]) for i in range(len(_cache["names"]))])
    out = []
    for fit in np.array([looks(c) for c in crops]) @ _cache["cuts"].T:
        best: dict[str, float] = {}
        for n, v in zip(_cache["names"], fit):
            best[n] = max(best.get(n, -1), float(v))
        a, b = sorted(best, key=best.get, reverse=True)[:2]
        out.append(a if best[a] > 0.6 and best[a] - best[b] > 0.08 else None)
    return out


def same_role(seen: list[str | None]) -> list[str | None]:
    """A player keeps one role for a whole game, so a reading from another
    role is a misread."""
    from hero_roles import SUBROLES, role_of_subrole
    role = {h: role_of_subrole(sub) for h, sub in SUBROLES.items()}
    c = Counter(role.get(h) for h in seen if h)
    keep = c.most_common(1)[0][0] if c else None
    return [h if role.get(h) == keep else None for h in seen]


def stints(at: list[float], seen: list[str | None]) -> list[list]:
    """[[from, hero], ...]: a swap counts once two readings in a row show it."""
    out: list[list] = []
    good = [(t, h) for t, h in zip(at, seen) if h]
    for i, (t, h) in enumerate(good):
        if out and out[-1][1] == h:
            continue
        if not out or (i + 1 < len(good) and good[i + 1][1] == h):
            out.append([t, h])
    return out


def bridge(rows: list[dict], reach: float = 4.0) -> None:
    """Fill a missed name when the readings before and after it, a few
    seconds apart, name the same player and the side never changes."""
    last = None
    for i, r in enumerate(rows):
        if r["slot"] is None:
            continue
        if last is not None and rows[last]["slot"] == r["slot"] and r["t"] - rows[last]["t"] <= reach and \
                all(x["side"] in (None, SLOTS[r["slot"]][0]) for x in rows[last:i]):
            for x in rows[last + 1:i]:
                x["slot"] = r["slot"]
        last = i


def digest(folder: str, k: int) -> dict:
    """One game: the ten names, each player's heroes, and who is on screen."""
    raw = [json.loads(ln) for ln in open(f"{folder}/who-{k}.jsonl", encoding="utf-8")]
    seen = [json.loads(ln) for ln in open(f"{folder.replace('-who-', '-hud-')}/hud-{k}.jsonl", encoding="utf-8")]
    side = {r["t"]: r["watched"] for r in seen}
    roster = []
    for i in range(10):
        c = Counter(r["names"][i] for r in raw if "names" in r and len(r["names"][i]) > 1)
        roster.append(c.most_common(1)[0][0] if c else "")
    rows = [{"t": r["t"], "side": side.get(r["t"]), "slot": slot(r["plate"], roster, side.get(r["t"]))} for r in raw]
    bridge(rows)
    sheet, at = cv2.imread(f"{folder}/faces-{k}.webp"), json.load(open(f"{folder}/faces-{k}.json", encoding="utf-8"))
    w, h = FACE[0], FACE[2] - FACE[1]
    read_ = [heroes([sheet[n * h:(n + 1) * h, i * w:(i + 1) * w] for n in range(len(at))]) for i in range(10)]
    return {"names": roster, "heroes": [stints(at, same_role(x)) for x in read_],
            "slot": [[r["t"], r["slot"]] for r in rows if r["slot"] is not None]}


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
    ap.add_argument("--digest", action="store_true")
    ap.add_argument("--windows", help="video:start:end[,video:start:end]")
    ap.add_argument("--layout", default="layouts/owcs_8c105lnzlam.json")
    ap.add_argument("--step", type=float, default=0.5)
    ap.add_argument("--cache", default="work/remote_frames")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    if a.digest:
        root = os.path.join(os.path.dirname(os.path.dirname(HERE)), "reports", "fightmap")
        os.makedirs(f"{root}/who", exist_ok=True)
        for f in sorted(glob.glob(f"{root}/*-who-*/who-*.jsonl")):
            folder, k = os.path.dirname(f), int(f.split("who-")[-1].split(".")[0])
            name = f"{os.path.basename(folder).replace('-who-', '-')}-{k}"
            json.dump(digest(folder, k), open(f"{root}/who/{name}.json", "w", encoding="utf-8"), separators=(",", ":"))
        return 0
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
            json.dump(at, open(f"{a.out}/faces-{k}.json", "w", encoding="utf-8"))
        print(f"[fightmap] {win}: {len(kept)} live frames read", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
