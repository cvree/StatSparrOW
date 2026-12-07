#!/usr/bin/env python3
"""
tone_hero_cards.py — bring every S tier card up to Genji's clarity and
brightness (owner, 2026-12-07: "Genji is a perfect reference of how every
card should look in a clarity and brightness way").

Blizzard's splash art varies a lot: Junker Queen's averages a luminance
of 37 out of 255, Genji's 116. On the Meta page the dark ones read as a
muddy card with a hero lost in it. This step lifts the dark ones so the
hero sits about as bright as Genji does, and touches nothing that is
already there.

For each hero with the two parallax layers (cut.webp and card-bg.webp,
from build_hero_cutouts.py) it builds ONE tone curve from the untouched
card-hd.webp and the cut's alpha:

  * levels: the darkest and brightest 0.3% of the card become black and
    white (bounded, so a card with real blacks keeps them);
  * a gamma that brings the hero's mean luminance (alpha-weighted, from
    the cut) up to TARGET, never down, and never below GAMMA_FLOOR;
  * a little colour back for the cards that were lifted, since a lift
    greys them out.

The same curve goes on both layers, pixel for pixel, so the hero and the
scene still meet with no seam where the cut fades out. The colours are
baked into the files: the page pays for no extra CSS filter.

It is idempotent: assets/img/heroes/official/tone.json records the hash
of every layer it wrote, and a layer whose hash matches is skipped. When
build_hero_cutouts.py writes a layer afresh, the hash no longer matches
and the next run tones it again. card-hd.webp is never written.

    python3 pipeline/tone_hero_cards.py              # every hero
    python3 pipeline/tone_hero_cards.py --hero-id jq
    python3 pipeline/tone_hero_cards.py --report     # print, write nothing

Needs Pillow and numpy (Pillow only to tone; the ledger check needs numpy alone).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ART_DIR = os.path.join(ROOT, "assets", "img", "heroes", "official")
LEDGER = os.path.join(ART_DIR, "tone.json")

REFERENCE = "genji"
TARGET = 104.0        # the hero's mean luminance to reach (Genji's is ~109)
GAMMA_FLOOR = 0.52    # the strongest lift allowed
BLACK_MAX = 14        # levels never crush more than this into black
WHITE_MIN = 215       # ... nor clip more than this into white
SKIP_WITHIN = 6.0     # a hero this close to TARGET is left as it is
CLARITY = 0.35        # local contrast on the hero at the strongest lift
CLARITY_RADIUS = 24
SATURATE = 0.12       # colour put back at the strongest lift, scaled down with it

LUMA = np.array([0.299, 0.587, 0.114])


def sha(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def luma(rgb: np.ndarray) -> np.ndarray:
    return rgb[..., :3].astype(np.float64) @ LUMA


def curve(black: float, white: float, gamma: float) -> np.ndarray:
    x = np.arange(256, dtype=np.float64)
    y = np.clip((x - black) / max(1.0, white - black), 0.0, 1.0) ** gamma
    return np.clip(np.round(y * 255.0), 0, 255).astype(np.uint8)


def plan(hero: str) -> dict | None:
    """The curve for one hero, or None when it needs no lift."""
    from PIL import Image  # Pillow only when art is toned; the ledger test needs none
    folder = os.path.join(ART_DIR, hero)
    src = os.path.join(folder, "card-hd.webp")
    if not os.path.exists(src):
        src = os.path.join(folder, "card.webp")
    cut = os.path.join(folder, "cut.webp")
    if not (os.path.exists(src) and os.path.exists(cut)):
        return None
    card = np.asarray(Image.open(src).convert("RGB"))
    alpha = np.asarray(Image.open(cut).convert("RGBA"))[..., 3].astype(np.float64) / 255.0
    if alpha.shape != card.shape[:2]:
        alpha = np.asarray(Image.open(cut).convert("RGBA").resize(card.shape[1::-1]))[..., 3] / 255.0
    lum = luma(card)
    black = float(min(BLACK_MAX, np.percentile(lum, 0.3)))
    white = float(max(WHITE_MIN, np.percentile(lum, 99.7)))
    w = alpha.sum()
    if w <= 0:
        return None

    def hero_mean(g: float) -> float:
        lut = curve(black, white, g)
        return float((luma(lut[card]) * alpha).sum() / w)

    before = float((lum * alpha).sum() / w)
    if before >= TARGET - SKIP_WITHIN:
        return {"hero": hero, "before": round(before, 1), "after": round(before, 1), "gamma": 1.0, "lift": False}
    lo, hi = GAMMA_FLOOR, 1.0
    if hero_mean(lo) < TARGET:
        g = lo
    else:
        for _ in range(30):
            mid = (lo + hi) / 2
            if hero_mean(mid) >= TARGET:
                lo = mid
            else:
                hi = mid
        g = lo
    return {"hero": hero, "before": round(before, 1), "after": round(hero_mean(g), 1),
            "black": round(black, 1), "white": round(white, 1), "gamma": round(g, 3), "lift": True}


def apply(path: str, p: dict, quality: int, scene: bool) -> None:
    """Tone one layer. The hero (cut.webp) takes the whole curve and a
    local-contrast pass that gives back the punch a lift takes away; the
    scene (card-bg.webp) takes half the lift, so it stays behind the
    hero instead of turning to haze."""
    from PIL import Image, ImageEnhance, ImageFilter
    im = Image.open(path)
    has_alpha = im.mode in ("RGBA", "LA") or "transparency" in im.info
    rgba = im.convert("RGBA")
    arr = np.asarray(rgba).copy()
    gamma = p["gamma"] ** 0.5 if scene else p["gamma"]
    black = p["black"] * 0.5 if scene else p["black"]
    lut = curve(black, p["white"] if not scene else 255.0, gamma)
    arr[..., :3] = lut[arr[..., :3]]
    alpha = Image.fromarray(arr[..., 3], "L")
    rgb = Image.fromarray(arr[..., :3], "RGB")
    strength = (1.0 - p["gamma"]) / (1.0 - GAMMA_FLOOR)
    if not scene and strength > 0:
        rgb = rgb.filter(ImageFilter.UnsharpMask(radius=CLARITY_RADIUS, percent=int(CLARITY * 100 * strength), threshold=0))
        rgb = rgb.filter(ImageFilter.UnsharpMask(radius=1.2, percent=int(35 * strength), threshold=2))
    if SATURATE and strength > 0:
        rgb = ImageEnhance.Color(rgb).enhance(1.0 + SATURATE * strength * (0.5 if scene else 1.0))
    if has_alpha:
        rgb.putalpha(alpha)
    rgb.save(path, "WEBP", quality=quality, method=6)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--hero-id", action="append", help="only this hero (repeatable)")
    ap.add_argument("--report", action="store_true", help="print each hero's curve, write nothing")
    args = ap.parse_args(argv)

    try:
        with open(LEDGER, "r", encoding="utf-8") as f:
            ledger = json.load(f)
    except (OSError, ValueError):
        ledger = {}

    heroes = args.hero_id or sorted(n for n in os.listdir(ART_DIR) if os.path.isdir(os.path.join(ART_DIR, n)))
    changed = 0
    for hero in heroes:
        folder = os.path.join(ART_DIR, hero)
        layers = [(os.path.join(folder, "cut.webp"), 86, False), (os.path.join(folder, "card-bg.webp"), 80, True)]
        if not all(os.path.exists(x[0]) for x in layers):
            continue
        done = ledger.get(hero) or {}
        if all(done.get(os.path.basename(x[0])) == sha(x[0]) for x in layers):
            continue
        p = plan(hero)
        if p is None:
            continue
        if args.report:
            print(json.dumps(p))
            continue
        if p["lift"]:
            for path, q, scene in layers:
                apply(path, p, q, scene)
            changed += 1
            print("tone: %-10s hero luminance %5.1f -> %5.1f (gamma %.2f)" % (hero, p["before"], p["after"], p["gamma"]))
        ledger[hero] = {os.path.basename(x[0]): sha(x[0]) for x in layers}
        ledger[hero]["gamma"] = p["gamma"]
    if not args.report:
        with open(LEDGER, "w", encoding="utf-8") as f:
            json.dump(dict(sorted(ledger.items())), f, indent=1)
            f.write("\n")
        print("tone: %d hero(es) lifted; ledger %s" % (changed, os.path.relpath(LEDGER, ROOT)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
