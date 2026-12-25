#!/usr/bin/env python3
"""
reconstruct.py: where was the camera? Positions from first-person footage.

An OWCS broadcast shows one player's view at a time and no minimap. This
rebuilds the map from the footage itself (structure from motion, COLMAP):
the walls and floors seen from many frames become a 3D point cloud, and
every frame that locks onto them gets a camera position in it. The camera
is the player being watched, so a kill seen on screen has a place.

    python3 pipeline/fightmap/reconstruct.py --windows 2835176280:7890:8790 \\
        --model dinov2.onnx --out work/fightmap/nepal-1

Writes numbers only (poses.json, points.npz) plus small contact sheets for
checking by eye. Runs on a GitHub runner, like live-probe.yml: Twitch
serves it, and nothing but the wanted seconds is read.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import capture  # noqa: E402
import gameplay_state as gs  # noqa: E402
import remote_frames  # noqa: E402

W, H = 1280, 720
#: Overwatch's widest field of view, which the broadcast client uses.
FOV_X = 103.0
FOCAL = W / 2 / math.tan(math.radians(FOV_X / 2))

#: What is painted on the screen and not part of the world, as fractions
#: (x0, y0, x1, y1): the team bars, the score, the kill feed, the weapon,
#: the player's plate and the middle of the reticle.
OVERLAYS = [
    (0.00, 0.00, 0.31, 0.19), (0.38, 0.00, 0.62, 0.16), (0.69, 0.00, 1.00, 0.29),
    (0.00, 0.19, 0.19, 0.34), (0.08, 0.60, 0.27, 0.80), (0.74, 0.43, 1.00, 0.74),  # sponsor, face cam, crowd
    (0.46, 0.44, 0.54, 0.56), (0.48, 0.50, 1.00, 1.00), (0.00, 0.77, 0.27, 1.00),
    (0.38, 0.72, 0.62, 1.00), (0.00, 0.97, 1.00, 1.00),
]


def log(msg: str) -> None:
    print(f"[fightmap] {msg}", flush=True)


def world_mask() -> np.ndarray:
    m = np.full((H, W), 255, np.uint8)
    for x0, y0, x1, y1 in OVERLAYS:
        m[int(y0 * H):int(y1 * H), int(x0 * W):int(x1 * W)] = 0
    return m


def overlay_mask(paths: list[str], sample: int = 160) -> np.ndarray:
    """world_mask(), plus whatever else this broadcast paints on the screen.
    Sponsor boxes and frames keep the same edges while the world moves, and
    a matcher that sees them believes the camera never moved."""
    pick = paths[::max(1, len(paths) // sample)]
    edges, total = np.zeros((H, W), np.float32), 0
    for p in pick:
        g = cv2.GaussianBlur(cv2.imread(p, cv2.IMREAD_GRAYSCALE), (3, 3), 0)
        gx, gy = cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)
        edges += (cv2.magnitude(gx, gy) > 60)
        total += 1
    fixed = (edges / total > 0.35).astype(np.uint8)
    fixed = cv2.dilate(cv2.morphologyEx(fixed, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)),
                       np.ones((13, 13), np.uint8))
    m = world_mask()
    m[fixed > 0] = 0
    return m


def fetch(video: str, times: list[float], cache: str) -> dict:
    src = remote_frames.RemoteFrameSource(
        f"https://www.twitch.tv/videos/{video}", height=H, cache_root=cache, quality=2)
    got = src.grab(times)
    log(f"frames: {json.dumps(src.report())}")
    return {t: p for t, p in got.items() if p}


def live(frames: dict, layout: dict) -> list[tuple[float, str]]:
    out, states = [], {}
    lay = None
    for t in sorted(frames):
        img = cv2.imread(frames[t])
        if img is None:
            continue
        if lay is None:
            lay, _ = capture.scale_layout_to_frame(layout, img.shape[1], img.shape[0])
        state, _ = gs.classify_frame(img, lay)
        states[state] = states.get(state, 0) + 1
        if state == "gameplay":
            out.append((t, frames[t]))
    log(f"states: {states}")
    return out


def sheet(items: list[tuple[float, str]], path: str, cols=8, w=240) -> None:
    h = w * 9 // 16
    rows = math.ceil(len(items) / cols)
    page = np.zeros((rows * h, cols * w, 3), np.uint8)
    for i, (t, p) in enumerate(items):
        im = cv2.resize(cv2.imread(p), (w, h), interpolation=cv2.INTER_AREA)
        cv2.putText(im, f"{t:.1f}", (4, h - 6), 0, 0.45, (0, 0, 0), 3)
        cv2.putText(im, f"{t:.1f}", (4, h - 6), 0, 0.45, (0, 255, 255), 1)
        y, x = divmod(i, cols)
        page[y * h:(y + 1) * h, x * w:(x + 1) * w] = im
    cv2.imwrite(path, page, [cv2.IMWRITE_JPEG_QUALITY, 72])


def embed(paths: list[str], mask: np.ndarray, model: str) -> np.ndarray:
    """One DINOv2 vector per frame: which frames look at the same place."""
    import onnxruntime as ort
    s = ort.InferenceSession(model, providers=["CPUExecutionProvider"])
    name = s.get_inputs()[0].name
    mean, std = np.array([.485, .456, .406]), np.array([.229, .224, .225])
    out = []
    for i in range(0, len(paths), 16):
        batch = []
        for p in paths[i:i + 16]:
            im = cv2.imread(p)
            im[mask == 0] = 114
            im = cv2.cvtColor(cv2.resize(im, (392, 224), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
            batch.append(((im / 255.0 - mean) / std).transpose(2, 0, 1))
        y = s.run(None, {name: np.asarray(batch, np.float32)})[0]
        v = np.concatenate([y[:, 0], y[:, 1:].mean(1)], 1)
        out.append(v / np.linalg.norm(v, axis=1, keepdims=True))
    v = np.concatenate(out)
    v -= v.mean(0)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def payload(name: str) -> dict:
    """{(video, second): how far along its route the payload is, 0 to 1}, from
    the HUD readings of a map (hud.py --escort)."""
    import glob

    from fightmap import stages
    out = {}
    root = os.path.join(os.path.dirname(os.path.dirname(HERE)), "reports", "fightmap")
    for f in sorted(glob.glob(f"{root}/{name}-hud-*/hud-*.jsonl")):
        video = os.path.basename(os.path.dirname(f)).split("hud-")[1]
        with open(f, encoding="utf-8") as fh:
            for run in stages.runs([json.loads(line) for line in fh]):
                for i, r in enumerate(run):
                    x = stages._mid(run, i, "track", 4)
                    if x is not None:
                        out[(video, r["t"])] = x
    return out


def pairs(times: list[float], vec: np.ndarray, near=6, similar=24, track=None, reach=0.12) -> list[tuple[int, int]]:
    """Frames worth matching: neighbours in time, and those that look alike.
    With `track` (payload progress per frame), look-alikes must also be from
    the same stretch of the route: Route 66 has the same stone gate twice, and
    a build that matches the two lays the barn on top of the diner."""
    out = set()
    n = len(times)
    for i in range(n):
        for j in range(i + 1, min(n, i + 1 + near)):
            if times[j] - times[i] <= 4:
                out.add((i, j))
    sim = vec @ vec.T
    if track is not None:
        at = np.array(track)
        sim[np.abs(at[:, None] - at[None]) > reach] = -9
    for i in range(n):
        far = [j for j in np.argsort(-sim[i])[:similar * 4] if abs(times[j] - times[i]) > 4 and sim[i, j] > -9]
        out.update((min(i, j), max(i, j)) for j in map(int, far[:similar]))
    return sorted(out)


def _one_core():
    import torch
    torch.set_grad_enabled(False)
    torch.set_num_threads(1)
    return torch


def _pull_start(mask, points):
    global _PULL
    _one_core()
    from lightglue import ALIKED
    _PULL = (ALIKED(max_num_keypoints=points, detection_threshold=0.01).eval(), mask)


def _pull(path: str):
    import torch
    model, mask = _PULL
    im = cv2.cvtColor(cv2.imread(path), cv2.COLOR_BGR2RGB)
    f = model.extract(torch.from_numpy(im).permute(2, 0, 1).float() / 255, resize=None)
    k, d = f["keypoints"][0].numpy(), f["descriptors"][0].numpy()
    x, y = k[:, 0].astype(int).clip(0, W - 1), k[:, 1].astype(int).clip(0, H - 1)
    ok = mask[y, x] > 0
    return k[ok].astype(np.float32), d[ok].astype(np.float16)


def _glue_start(store, count, points):
    global _GLUE
    _one_core()
    from lightglue import LightGlue
    n = len(count)
    _GLUE = (LightGlue(features="aliked", depth_confidence=0.9, width_confidence=0.95).eval(), count,
             np.memmap(store + ".k", np.float32, "r", shape=(n, points, 2)),
             np.memmap(store + ".d", np.float16, "r", shape=(n, points, 128)))


def _glue(ij):
    import torch
    model, count, kp, de = _GLUE

    def side(i):
        c = count[i]
        return {"keypoints": torch.from_numpy(np.array(kp[i, :c]))[None],
                "descriptors": torch.from_numpy(de[i, :c].astype(np.float32))[None],
                "image_size": torch.tensor([[W, H]]).float()}
    if min(count[ij[0]], count[ij[1]]) < 30:
        return ij, None
    m = model({"image0": side(ij[0]), "image1": side(ij[1])})["matches"][0].numpy()
    return ij, (m.astype(np.uint32) if len(m) >= 20 else None)


def learned(db: str, imgs: str, names: list[str], paths: list[str], mask: np.ndarray,
            pr: list[tuple[int, int]], reader, points=900) -> None:
    """Keypoints and matches from ALIKED + LightGlue. SIFT loses most
    first-person frames here: motion blur, effects and wide turns. One
    process a core, each on one thread: far faster than sharing.

    An executor, not a Pool: a Pool stops its workers with SIGTERM, which
    torch's signal handler can hang on, and it restarts a worker whose set-up
    failed for ever instead of saying why."""
    import multiprocessing as mp
    from concurrent.futures import ProcessPoolExecutor
    import pycolmap
    from lightglue import ALIKED, LightGlue
    ALIKED(), LightGlue(features="aliked")      # fetch the weights once, before the workers want them
    cores = os.cpu_count() or 4

    def pool(start, args):
        return ProcessPoolExecutor(cores, mp.get_context("spawn"), start, args)
    pycolmap.Database.open(db).close()      # import_images wants the file to exist
    pycolmap.import_images(db, imgs, pycolmap.CameraMode.SINGLE, names, reader)
    d = pycolmap.Database.open(db)
    ids = {im.name: im.image_id for im in d.read_all_images()}
    store, n, t0 = os.path.join(os.path.dirname(db), "feats"), len(names), time.time()
    kp = np.memmap(store + ".k", np.float32, "w+", shape=(n, points, 2))
    de = np.memmap(store + ".d", np.float16, "w+", shape=(n, points, 128))
    count = np.zeros(n, int)
    with pool(_pull_start, (mask, points)) as p:
        for i, (k, v) in enumerate(p.map(_pull, paths, chunksize=4)):
            count[i] = len(k)
            kp[i, :len(k)], de[i, :len(k)] = k, v
            d.write_keypoints(ids[names[i]], k + 0.5)
            if i % 200 == 199:
                log(f"aliked {i + 1}/{n}, {time.time() - t0:.0f}s")
    kp.flush()
    de.flush()
    log(f"aliked {time.time() - t0:.0f}s, median {np.median(count):.0f} points")
    t0, used = time.time(), []
    with pool(_glue_start, (store, count, points)) as p:
        for c, ((i, j), m) in enumerate(p.map(_glue, pr, chunksize=16)):
            if m is not None:
                d.write_matches(ids[names[i]], ids[names[j]], m)
                used.append((i, j))
            if c % 2000 == 1999:
                log(f"lightglue {c + 1}/{len(pr)} pairs, {time.time() - t0:.0f}s")
    d.close()
    with open(os.path.join(os.path.dirname(db), "pairs.txt"), "w", encoding="utf-8") as f:
        f.writelines(f"{names[i]} {names[j]}\n" for i, j in used)
    log(f"lightglue {time.time() - t0:.0f}s, {len(used)} pairs matched")


def sift(db: str, imgs: str, names: list[str], pr: list[tuple[int, int]], reader, inliers=20) -> None:
    """COLMAP's own features: weaker per pair, a hundred times faster, so it
    can use every game at once."""
    import pycolmap
    t0 = time.time()
    eo = pycolmap.FeatureExtractionOptions()
    eo.sift.max_num_features = 4096
    eo.sift.peak_threshold = 0.004
    pycolmap.extract_features(db, imgs, names, pycolmap.CameraMode.SINGLE, reader, eo)
    log(f"sift {time.time() - t0:.0f}s")
    t0 = time.time()
    path = os.path.join(os.path.dirname(db), "pairs.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(f"{names[i]} {names[j]}\n" for i, j in pr)
    po = pycolmap.ImportedPairingOptions()
    po.match_list_path = path
    vo = pycolmap.TwoViewGeometryOptions()
    vo.min_num_inliers = inliers
    pycolmap.match_image_pairs(db, pairing_options=po, verification_options=vo)
    log(f"matching {time.time() - t0:.0f}s")


def drop_lookalikes(db: str, paths: list[str], names: list[str], times: list[float]) -> None:
    """Forget pairs whose matched spots are not the same colour. A map's two
    halves share the same pillars and doors, and the features are grey, so
    they match; but the sun, the paint and the lamps differ side to side.
    What counts as the same is read off frames a moment apart."""
    import pycolmap
    d = pycolmap.Database.open(db)
    ids = {im.name: im.image_id for im in d.read_all_images()}
    at, spots = {ids[n]: k for k, n in enumerate(names)}, {}

    def spot(i):
        if i not in spots:
            im = cv2.GaussianBlur(cv2.imread(paths[at[i]]), (0, 0), 4)
            lab = cv2.cvtColor(im, cv2.COLOR_BGR2LAB).astype(np.float32)
            k = d.read_keypoints(i)[:, :2]
            spots[i] = lab[k[:, 1].astype(int).clip(0, H - 1), k[:, 0].astype(int).clip(0, W - 1)]
        return spots[i]
    pids, geos = d.read_two_view_geometries()
    seen = []
    for pid, g in zip(pids, geos):
        m = g.inlier_matches
        if len(m) == 0:
            continue
        i, j = pycolmap.pair_id_to_image_pair(pid)
        a, b = spot(i)[m[:, 0]], spot(j)[m[:, 1]]
        diff = (a - b) * [.4, 1, 1]             # brightness moves with exposure; paint does not
        seen.append((i, j, abs(times[at[i]] - times[at[j]]), float(np.median(np.linalg.norm(diff, axis=1)))))
    near = [v for *_, dt, v in seen if .9 <= dt <= 3]
    limit = float(np.percentile(near, 85))
    gone = [(i, j) for i, j, dt, v in seen if dt > 3 and v > limit]
    for i, j in gone:
        d.delete_inlier_matches(i, j)
        d.delete_two_view_geometry(i, j) if d.exists_two_view_geometry(i, j) else None
    d.close()
    far = [v for *_, dt, v in seen if dt > 3]
    log(f"colour: near pairs {np.percentile(near, [50, 85]).round(1)}, far pairs "
        f"{np.percentile(far, [25, 50, 75]).round(1)}, dropped {len(gone)} of {len(far)}")


def dump(models: dict, order: list[str], out: str, tag: str, videos: list[str]) -> None:
    poses, clouds = [], []
    for k, rec in sorted(models.items(), key=lambda kv: -kv[1].num_reg_images()):
        idx = len(clouds)
        for cam in rec.cameras.values():
            log(f"{tag} focal {[round(float(v), 1) for v in cam.params]} (fixed guess {FOCAL:.1f})")
        for im in rec.images.values():
            if not im.has_pose:
                continue
            cw = im.cam_from_world() if callable(im.cam_from_world) else im.cam_from_world
            R = cw.rotation.matrix()
            poses.append({"t": float(im.name[1:-4]), "m": idx,
                          "c": [round(float(v), 4) for v in im.projection_center()],
                          "f": [round(float(v), 4) for v in R[2]],
                          "u": [round(float(-v), 4) for v in R[1]],
                          "n": int(im.num_points3D)})
        pts = [(p.xyz, p.color, p.track.length()) for p in rec.points3D.values()]
        clouds.append(pts)
        log(f"{tag} model {idx}: {rec.num_reg_images()} frames, {len(pts)} points, "
            f"{rec.compute_mean_reprojection_error():.2f}px")
        if idx >= 7:
            break
    np.savez_compressed(f"{out}/points-{tag}.npz", **{
        f"{k}{i}": v for i, pts in enumerate(clouds) if pts for k, v in (
            ("xyz", np.array([p[0] for p in pts], np.float32)),
            ("rgb", np.array([p[1] for p in pts], np.uint8)),
            ("len", np.array([p[2] for p in pts], np.uint16)))})
    json.dump({"frames": len(order), "videos": videos, "poses": sorted(poses, key=lambda p: p["t"])},
              open(f"{out}/poses-{tag}.json", "w", encoding="utf-8"))
    log(f"{tag}: {len(poses)}/{len(order)} frames placed")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--windows", required=True, help="video:start:end[,video:start:end]")
    ap.add_argument("--layout", default="layouts/owcs_8c105lnzlam.json")
    ap.add_argument("--step", type=float, default=1.0)
    ap.add_argument("--model", required=True, help="DINOv2 ONNX file")
    ap.add_argument("--cache", default="work/remote_frames")
    ap.add_argument("--out", required=True)
    ap.add_argument("--matcher", choices=("sift", "learned"), default="sift")
    ap.add_argument("--near", type=int, default=3)
    ap.add_argument("--similar", type=int, default=12)
    ap.add_argument("--inliers", type=int, default=20,
                    help="matches two frames must share: more keeps a map's twin halves apart")
    ap.add_argument("--payload", help="map whose payload readings keep look-alike places apart, name[:from:to]")
    ap.add_argument("--colour", action="store_true", help="drop matches that differ in colour")
    ap.add_argument("--place", type=int, default=30, help="matches a frame needs to be placed")
    ap.add_argument("--refine", action="store_true", help="solve the focal length too, to check FOV_X")
    ap.add_argument("--mappers", default="incremental")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    import pycolmap

    layout = json.load(open(a.layout, encoding="utf-8"))
    spans: dict[str, list[float]] = {}
    for win in a.windows.split(","):
        video, start, end = win.split(":")
        spans.setdefault(video, []).extend(np.arange(float(start), float(end), a.step).round(1).tolist())
    # videos share one timeline: the k-th video's seconds are offset by k * 1e6
    kept = [(round(k * 1e6 + t, 1), p) for k, (video, ts) in enumerate(spans.items())
            for t, p in live(fetch(video, ts, a.cache), layout)]
    track = None
    if a.payload:
        name, *leg = a.payload.split(":")
        lo, hi = map(float, leg or (0, 1))
        at, vids = payload(name), list(spans)
        known = [(k, at.get((vids[int(k[0] // 1e6)], round(k[0] % 1e6, 1)))) for k in kept]
        known = [(k, x) for k, x in known if x is not None and lo <= x <= hi]
        log(f"payload: {len(known)} of {len(kept)} frames are from {lo:.0%} to {hi:.0%} of the route")
        kept, track = [k for k, _ in known], [x for _, x in known]
    if not kept:
        log("no live play read")
        return 1
    times = [t for t, _ in kept]
    every = max(1, len(kept) // 120)
    sheet(kept[::every][:120], f"{a.out}/sheet.jpg")

    work = os.path.abspath(f"{a.out}/../_colmap-{os.path.basename(a.out)}")
    imgs = f"{work}/images"
    os.makedirs(imgs, exist_ok=True)
    names = []
    for t, p in kept:
        n = f"t{t:09.1f}.jpg"
        if not os.path.exists(f"{imgs}/{n}"):
            os.symlink(os.path.abspath(p), f"{imgs}/{n}")
        names.append(n)
    mask = overlay_mask([p for _, p in kept])
    cv2.imwrite(f"{work}/mask.png", mask)
    look = cv2.imread(kept[len(kept) // 2][1])
    look[mask == 0] = look[mask == 0] // 4
    cv2.imwrite(f"{a.out}/mask.jpg", look, [cv2.IMWRITE_JPEG_QUALITY, 70])

    t0 = time.time()
    db = f"{work}/db.db"
    ro = pycolmap.ImageReaderOptions()
    ro.camera_model = "PINHOLE"
    ro.camera_params = f"{FOCAL},{FOCAL},{W / 2},{H / 2}"
    ro.camera_mask_path = f"{work}/mask.png"
    vec = embed([p for _, p in kept], mask, a.model)
    pr = pairs(times, vec, a.near, a.similar, track)
    log(f"embeddings, {len(pr)} pairs, {time.time() - t0:.0f}s")
    if a.matcher == "learned":
        learned(db, imgs, names, [p for _, p in kept], mask, pr, ro)
    else:
        sift(db, imgs, names, pr, ro, a.inliers)
    if a.colour:
        drop_lookalikes(db, [p for _, p in kept], names, times)

    t0 = time.time()
    if a.matcher == "learned":
        vo = pycolmap.TwoViewGeometryOptions()
        vo.min_num_inliers = a.inliers
        pycolmap.verify_matches(db, f"{work}/pairs.txt", vo)
        log(f"verified {time.time() - t0:.0f}s")

    for tag in a.mappers.split(","):
        t0 = time.time()
        dst = f"{work}/{tag}"
        os.makedirs(dst, exist_ok=True)
        if tag == "global":
            o = pycolmap.GlobalPipelineOptions()
            o.ignore_watermarks = True
            o.mapper.bundle_adjustment.refine_focal_length = a.refine
            models = pycolmap.global_mapping(db, imgs, dst, o)
        else:
            o = pycolmap.IncrementalPipelineOptions()
            o.ignore_watermarks = True
            o.ba_refine_focal_length = a.refine
            o.ba_refine_extra_params = False
            o.mapper.abs_pose_min_num_inliers = a.place
            o.max_runtime_seconds = 9000
            o.max_num_models = 12
            o.min_model_size = 20
            models = pycolmap.incremental_mapping(db, imgs, dst, o)
        log(f"{tag} mapping {time.time() - t0:.0f}s, {len(models)} models")
        dump(models, names, a.out, tag, list(spans))
    return 0


if __name__ == "__main__":
    sys.exit(main())
