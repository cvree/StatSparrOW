#!/usr/bin/env python3
"""
hud.py: what the broadcast HUD says about the fight, frame by frame.

For a Control map: each team's capture %, rounds won, who holds the point,
which point it is (A, B or C, the sub-map), and which of the ten players
are dead (a red cross under a blacked-out name). No kill feed reading: a
death is a player going from alive to dead, which the HUD shows for
everyone at once and for as long as the respawn lasts.

For an Escort map (--escort): which side pushes, how far the payload is along
its track, the clock and the metres.

    python3 pipeline/fightmap/hud.py --windows 2835176280:7890:8790 --out DIR
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from functools import partial

# Four readers at once: each tesseract must keep to one core.
os.environ.setdefault("OMP_THREAD_LIMIT", "1")

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

LETTERS = os.path.join(os.path.dirname(os.path.dirname(HERE)), "layouts", "fightmap")

#: Zones in 1280x720 pixels (x, y, w, h), measured on OWCS 2026 frames.
ROUNDS = {"a": (516, 72, 30, 26), "b": (738, 72, 30, 26)}
PERCENT = {"a": (550, 71, 58, 28), "b": (675, 71, 58, 28)}
POINT = (622, 68, 36, 34)
SLOT_X = {"a": [64, 135, 206, 277, 347], "b": [931, 1002, 1072, 1143, 1214]}
NAME_Y = (105, 118)
#: Escort maps: the clock over the metres, and the payload's track.
CLOCK = {"a": (516, 49, 56, 16), "b": (703, 49, 56, 16)}
METRES = {"a": (516, 68, 56, 15), "b": (703, 68, 56, 15)}
BOX = {"a": (518, 51, 52, 30), "b": (705, 51, 52, 30)}
TRACK = (510, 790, 113, 118)               # x from, x to, y from, y to


def crop(img, z):
    x, y, w, h = z
    return img[y:y + h, x:x + w]


def _ocr(gray, allowed: str) -> str:
    import pytesseract
    big = cv2.resize(gray, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
    big = cv2.copyMakeBorder(big, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
    return pytesseract.image_to_string(
        big, config=f"--psm 7 -c tessedit_char_whitelist={allowed}").strip()


def ink(z) -> np.ndarray:
    """The text of a zone, black on white, whatever colour it is drawn in:
    each zone is one flat colour behind one flat colour."""
    lab = cv2.cvtColor(z, cv2.COLOR_BGR2LAB).astype(np.int16)
    edge = np.concatenate([lab[:3].reshape(-1, 3), lab[-3:].reshape(-1, 3)])
    d = np.abs(lab - np.median(edge, 0)).max(2).clip(0, 255).astype(np.uint8)
    d = cv2.normalize(d, None, 0, 255, cv2.NORM_MINMAX)
    return 255 - d


def read_percent(img, side: str) -> int | None:
    m = re.match(r"^(\d{1,3})%?", _ocr(ink(crop(img, PERCENT[side])), "0123456789%"))
    v = int(m.group(1)) if m else None
    return v if v is not None and v <= 100 else None


def read_rounds(img, side: str) -> int | None:
    m = re.match(r"^([0-3])$", _ocr(ink(crop(img, ROUNDS[side])), "0123"))
    return int(m.group(1)) if m else None


def read_point(img) -> str | None:
    """The letter on the point. It is slanted, which OCR cannot read, so it
    is compared with one clean cut of each letter (layouts/fightmap/)."""
    g = cv2.copyMakeBorder(letter(img), 3, 3, 3, 3, cv2.BORDER_REPLICATE)
    fit = {"A": 0.0, "B": 0.0, "C": 0.0}
    for name, t in letters().items():
        fit[name[0]] = max(fit[name[0]], float(cv2.matchTemplate(g, t, cv2.TM_CCOEFF_NORMED).max()))
    first, second = sorted(fit, key=fit.get, reverse=True)[:2]
    return first if fit[first] > 0.8 and fit[first] - fit[second] > 0.025 else None


def letter(img) -> np.ndarray:
    z = crop(img, (630, 73, 20, 24))
    return ink(z)


def letters(_cache={}) -> dict:
    if not _cache:
        for k in ("A", "B", "C", "A2", "B2", "C2"):        # two broadcast packages
            _cache[k] = cv2.imread(os.path.join(LETTERS, f"{k}.png"), cv2.IMREAD_GRAYSCALE)
    return _cache


def colour(z) -> str | None:
    """'blue', 'orange' or None: which team colour fills a zone."""
    hsv = cv2.cvtColor(z, cv2.COLOR_BGR2HSV).reshape(-1, 3)
    vivid = (hsv[:, 1] > 130) & (hsv[:, 2] > 90)
    blue = float((vivid & (hsv[:, 0] > 90) & (hsv[:, 0] < 118)).mean())
    orange = float((vivid & (hsv[:, 0] > 5) & (hsv[:, 0] < 22)).mean())
    if max(blue, orange) < 0.12 or min(blue, orange) > 0.6 * max(blue, orange):
        return None
    return "blue" if blue > orange else "orange"


def read_left(img) -> str | None:
    """The colour of the left team. Broadcasts keep a team on its side of
    the screen and swap the colours instead."""
    seen = [colour(crop(img, (x - 33, 78, 30, 22))) for x in SLOT_X["a"]]
    b, o = seen.count("blue"), seen.count("orange")
    return "blue" if b > o else "orange" if o > b else None


def read_owner(img) -> str | None:
    """The colour of the point's disc: 'blue', 'orange', None (white)."""
    hsv = cv2.cvtColor(crop(img, POINT), cv2.COLOR_BGR2HSV).reshape(-1, 3)
    vivid = hsv[(hsv[:, 1] > 150) & (hsv[:, 2] > 150)]
    if len(vivid) < 0.25 * len(hsv):
        return None
    blue = np.mean((vivid[:, 0] > 90) & (vivid[:, 0] < 115))
    orange = np.mean((vivid[:, 0] > 5) & (vivid[:, 0] < 22))
    return "blue" if blue > 0.7 else "orange" if orange > 0.7 else None


def read_attack(img) -> tuple[str | None, str | None]:
    """Which side pushes the payload, and its colour: its clock sits in a
    box of solid team colour, the other side's in a dark, see-through one."""
    mid = {k: np.median(crop(img, z).reshape(-1, 3), axis=0) for k, z in BOX.items()}
    a, b = mid["a"].max(), mid["b"].max()
    side = "a" if a > 170 and b < a - 45 else "b" if b > 170 and a < b - 45 else None
    if not side or abs(mid[side][0] - mid[side][2]) < 40:
        return None, None
    return side, "blue" if mid[side][0] > mid[side][2] else "orange"


def read_track(img, team: str) -> float | None:
    """How far the payload has come, 0 to 1 along its track: the filled part
    is the attackers' colour at full brightness. The track sits a little
    lower while the overtime banner shows."""
    x0, x1, y0, y1 = TRACK
    best = None
    for low in (0, 5):
        b, _, r = np.median(img[y0 + low:y1 + low, x0:x1], axis=0).T
        lit = (b > 205) & (r < 120) if team == "blue" else (r > 205) & (b < 105)
        # the split that best parts lit from unlit
        gain = np.concatenate([[0], np.cumsum(np.where(lit, 1, -1))])
        k = int(gain.argmax())
        wrong = (~lit[:k]).sum() + lit[k:].sum()
        if wrong < 0.12 * len(lit) and k > (best or -1):
            best = k
    return None if best is None else round(best / (x1 - x0), 3)


def read_clock(img, side: str) -> float | None:
    """Seconds left. Under a minute it still reads m:ss, under ten s.t."""
    t = _ocr(ink(crop(img, CLOCK[side])), "0123456789:.")
    m = re.match(r"^(\d{1,2}):(\d\d)$", t)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2))
    m = re.match(r"^(\d)\.(\d)$", t)
    return float(t) if m else None


def read_metres(img, side: str) -> float | None:
    m = re.match(r"^(\d{1,3}\.\d\d)", _ocr(ink(crop(img, METRES[side])), "0123456789.m"))
    return float(m.group(1)) if m else None


def read_escort(img, text: bool = True) -> dict:
    side, team = read_attack(img)
    d = {"attack": side, "track": read_track(img, team) if side else None}
    if text and side:
        d.update(clock=read_clock(img, side), metres=read_metres(img, side))
    return d


def read_dead(img) -> dict:
    """{'a': [bool x5], 'b': [...]}: the name plate goes black on death (it
    measures 19-31 dead and 88+ alive). The red cross under it says the same
    but fades in, so it lags by up to a second."""
    out = {}
    for side, xs in SLOT_X.items():
        row = []
        for x in xs:
            n = img[NAME_Y[0]:NAME_Y[1], x - 30:x + 30].reshape(-1, 3).astype(int)
            low = np.percentile(n.max(1), 40)
            row.append(bool(low < 60))
        out[side] = row
    return out


def read(img, text: bool = True, escort: bool = False) -> dict:
    left = read_left(img)
    side = {left: "a", {"blue": "orange", "orange": "blue"}.get(left): "b"} if left else {}
    d = {"dead": read_dead(img), "left": left, "owner": side.get(read_owner(img)),
         "watched": side.get(read_watched(img))}
    if escort:
        d.update(read_escort(img, text))
        del d["owner"]
    elif text:
        d.update(pct=[read_percent(img, "a"), read_percent(img, "b")],
                 rounds=[read_rounds(img, "a"), read_rounds(img, "b")], point=read_point(img))
    return d


def read_watched(img) -> str | None:
    """The colour of the team bar on the watched player's plate, bottom
    left. None for a free camera."""
    return colour(img[655:690, 112:285])


def strips(items, path: str) -> None:
    """The score bar of a few frames, full size, to check readings by eye."""
    rows = [np.hstack([crop(cv2.imread(p), (440, 30, 400, 110)) for _, p in items[i:i + 4]])
            for i in range(0, len(items) - 3, 4)]
    if rows:
        cv2.imwrite(path, np.vstack(rows))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Read the HUD through map windows.")
    ap.add_argument("--windows", required=True, help="video:start:end[,video:start:end]")
    ap.add_argument("--layout", default="layouts/owcs_8c105lnzlam.json")
    ap.add_argument("--step", type=float, default=0.5)
    ap.add_argument("--cache", default="work/remote_frames")
    ap.add_argument("--escort", action="store_true", help="a payload map, not a Control one")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    from concurrent.futures import ProcessPoolExecutor
    from fightmap import reconstruct as rec
    os.makedirs(a.out, exist_ok=True)
    layout = json.load(open(a.layout, encoding="utf-8"))
    for k, win in enumerate(a.windows.split(",")):
        video, s, e = win.split(":")
        kept = rec.live(rec.fetch(video, np.arange(float(s), float(e), a.step).round(1).tolist(), a.cache), layout)
        rec.sheet(kept[::max(1, len(kept) // 48)][:48], f"{a.out}/sheet-{k}.jpg")
        strips(kept[::max(1, len(kept) // 40)][:40], f"{a.out}/strips-{k}.png")
        with ProcessPoolExecutor() as pool, open(f"{a.out}/hud-{k}.jsonl", "w", encoding="utf-8") as f:
            for row in pool.map(partial(_row, escort=a.escort), kept, chunksize=16):
                f.write(json.dumps(row) + "\n")
        print(f"[fightmap] {win}: {len(kept)} live frames read", flush=True)
    return 0


def _row(item, escort: bool = False) -> dict:
    t, path = item
    img = cv2.imread(path)
    if img.shape[:2] != (720, 1280):
        img = cv2.resize(img, (1280, 720), interpolation=cv2.INTER_AREA)
    d = read(img, escort=escort)
    d["dead"] = {s: "".join("X" if x else "." for x in v) for s, v in d["dead"].items()}
    return {"t": t, **d}


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(HERE))
    sys.exit(main())
