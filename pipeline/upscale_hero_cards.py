#!/usr/bin/env python3
"""
upscale_hero_cards.py: a sharp, large copy of each hero's card art for the
S tier cards on the Meta page (owner, 2026-12-07: "upscale all these for the
Meta").

card.webp is 640 px wide, cut from the official splash, which is itself
only 960 px wide for most heroes; the hero's own crop is often 450-550 px
of that. An S tier card shows the art about 500 CSS px wide, so on a
high-density screen it was stretched two to four times and looked soft.

This writes assets/img/heroes/official/<id>/card-hd.webp, CARD_HD_WIDTH
wide, framed exactly as card.webp (the same hero_crop box on the same
artwork). Where that box is smaller than CARD_HD_WIDTH it is upscaled 4x
with Real-ESRGAN (RRDBNet x4plus, BSD-3-Clause, xinntao/Real-ESRGAN) and
then brought down to size; where the source art is already big enough it
is only resized. build_hero_cutouts.py then splits card-hd.webp into the
two parallax layers.

The model is an ONNX export (67 MB, run with onnxruntime on the CPU, no
PyTorch). It is downloaded once to ~/.cache/statsparrow and checked
against its SHA-256. It is NOT in requirements.txt: this is only run when
the art changes.

    pip install onnxruntime opencv-python-headless
    python3 pipeline/upscale_hero_cards.py             # every hero
    python3 pipeline/upscale_hero_cards.py --hero-id jq
    python3 pipeline/build_hero_cutouts.py             # then the layers
"""
from __future__ import annotations

import argparse
import hashlib
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ART_DIR = os.path.join(ROOT, "assets", "img", "heroes", "official")

CARD_HD_WIDTH = 1280
CARD_ASPECT = 3 / 2
# The card's framing, as build_hero_official_assets.write_variants uses it.
CARD_FRAMING = {"fill": 0.72, "headroom": 0.14}

MODEL_URL = ("https://huggingface.co/SceneWorks/real-esrgan-onnx/resolve/main/"
             "real_esrgan_x4.onnx")
MODEL_SHA256 = "5c586662929cbc686c1a5c38d9c060dbdb4ea5863a1f7672b8c0761e6b89c033"
MODEL_CACHE = os.path.join(os.path.expanduser("~"), ".cache", "statsparrow",
                           "real_esrgan_x4.onnx")
SCALE = 4
TILE = 192   # input pixels per tile side
PAD = 12     # context around each tile, cut away after


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def model_path(given: str | None) -> str:
    path = given or MODEL_CACHE
    if not os.path.exists(path):
        if given:
            raise SystemExit(f"no model at {given}")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        print(f"downloading {MODEL_URL}")
        tmp = path + ".part"
        urllib.request.urlretrieve(MODEL_URL, tmp)
        os.replace(tmp, path)
    got = _sha256(path)
    if got != MODEL_SHA256:
        raise SystemExit(f"{path}: SHA-256 {got} is not the expected {MODEL_SHA256}")
    return path


def upscale(session, bgr):
    """Real-ESRGAN 4x of a BGR uint8 image, in overlapping tiles."""
    import numpy as np

    h, w = bgr.shape[:2]
    rgb = bgr[:, :, ::-1].astype(np.float32) / 255.0
    out = np.zeros((h * SCALE, w * SCALE, 3), np.float32)
    name = session.get_inputs()[0].name
    for y in range(0, h, TILE):
        for x in range(0, w, TILE):
            y0, x0 = max(0, y - PAD), max(0, x - PAD)
            y1, x1 = min(h, y + TILE + PAD), min(w, x + TILE + PAD)
            tile = np.ascontiguousarray(rgb[y0:y1, x0:x1].transpose(2, 0, 1)[None])
            res = session.run(None, {name: tile})[0][0].transpose(1, 2, 0)
            ty, tx = (y - y0) * SCALE, (x - x0) * SCALE
            th, tw = min(TILE, h - y) * SCALE, min(TILE, w - x) * SCALE
            out[y * SCALE:y * SCALE + th, x * SCALE:x * SCALE + tw] = res[ty:ty + th, tx:tx + tw]
    out = np.clip(out, 0, 1)[:, :, ::-1]
    return (out * 255.0 + 0.5).astype(np.uint8)


def card_hd(session, artwork_path: str):
    """The card's crop of the artwork at CARD_HD_WIDTH, upscaled if needed."""
    import cv2

    import hero_crop

    img = cv2.imread(artwork_path, cv2.IMREAD_COLOR)
    if img is None:
        return None
    box = hero_crop.portrait_box(img, CARD_ASPECT, **CARD_FRAMING)
    out_w = CARD_HD_WIDTH
    out_h = int(round(CARD_HD_WIDTH / CARD_ASPECT))
    if box.w >= out_w:
        crop = hero_crop.crop(img, box)
        return cv2.resize(crop, (out_w, out_h), interpolation=cv2.INTER_AREA)
    # Upscale the box with a margin of real pixels round it, so the edges
    # of the card get the same treatment as its middle; then cut it away.
    ih, iw = img.shape[:2]
    m = 16
    x0, y0 = max(0, box.x - m), max(0, box.y - m)
    x1, y1 = min(iw, box.x1 + m), min(ih, box.y1 + m)
    big = upscale(session, img[y0:y1, x0:x1])
    bx, by = (box.x - x0) * SCALE, (box.y - y0) * SCALE
    big = big[by:by + box.h * SCALE, bx:bx + box.w * SCALE]
    interp = cv2.INTER_AREA if big.shape[1] > out_w else cv2.INTER_CUBIC
    return cv2.resize(big, (out_w, out_h), interpolation=interp)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hero-id", action="append", help="only this hero (repeatable)")
    ap.add_argument("--model", help="path to real_esrgan_x4.onnx (default: download and cache it)")
    args = ap.parse_args()

    try:
        import cv2
        import onnxruntime as ort
    except ImportError:
        print("needs: pip install onnxruntime opencv-python-headless")
        return 2

    opts = ort.SessionOptions()
    opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    session = ort.InferenceSession(model_path(args.model), opts, providers=["CPUExecutionProvider"])
    ids = args.hero_id or [n for n in sorted(os.listdir(ART_DIR))
                           if os.path.exists(os.path.join(ART_DIR, n, "artwork.jpg"))]
    for hid in ids:
        folder = os.path.join(ART_DIR, hid)
        out = card_hd(session, os.path.join(folder, "artwork.jpg"))
        if out is None:
            print(f"  {hid}: no artwork.jpg, skipped")
            continue
        cv2.imwrite(os.path.join(folder, "card-hd.webp"), out, [cv2.IMWRITE_WEBP_QUALITY, 90])
        print(f"  {hid}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
