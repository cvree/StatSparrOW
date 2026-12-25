#!/usr/bin/env python3
"""Fight maps: the HUD reader against real broadcast frames, and the fight
and stage rules against made-up timelines. No network."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRAMES = os.path.join(ROOT, "reports", "ingest", "qad-twis-nepal", "frames")

from fightmap import stages  # noqa: E402

fails = 0


def check(name, got, want):
    global fails
    ok = got == want
    fails += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}"))


# (frame, dead a, dead b, owner, point): read by eye off each frame.
SEEN = [
    (1940, "...XX", ".....", "a", "B"), (2175, "X..X.", ".....", None, "C"),
    (2394, "X....", ".X...", "b", "C"), (2395, "X....", ".....", "b", "C"),
    (2535, ".....", ".....", "b", "A"), (2574, "XX.XX", ".....", None, "A"),
    (2575, "X....", ".....", "b", "A"),
]


def real_frames():
    import cv2
    from fightmap import hud
    for n, a, b, owner, point in SEEN:
        img = cv2.imread(os.path.join(FRAMES, f"frame_{n}.jpg"))
        dead = {s: "".join("X" if x else "." for x in v) for s, v in hud.read_dead(img).items()}
        check(f"{n} dead", (dead["a"], dead["b"]), (a, b))
        r = hud.read(img, text=False)
        check(f"{n} left", r["left"], "blue")
        check(f"{n} owner", r["owner"], owner)
        check(f"{n} point", hud.read_point(img), point)
        check(f"{n} watched", r["watched"], "b")


def timeline(seconds, dead=(), owner=lambda t: None, pct=lambda t: (0, 0), point=lambda t: "A"):
    """dead: (side, slot, from, to)."""
    rows = []
    for i in range(int(seconds * 2)):
        t = i / 2
        d = {s: "".join("X" if any(x[0] == s and x[1] == k and x[2] <= t < x[3] for x in dead) else "."
                        for k in range(5)) for s in "ab"}
        rows.append({"t": t, "dead": d, "owner": owner(t), "pct": list(pct(t)), "point": point(t)})
    return rows


def rules():
    rows = timeline(200, dead=[
        ("a", 0, 20, 30), ("a", 1, 24, 34),                       # first fight
        ("b", 2, 80, 90),                                         # one pick: no fight
        ("b", 0, 120, 130), ("b", 1, 125, 135), ("a", 4, 132, 142),  # 70%+
    ], owner=lambda t: "b" if t > 30 else None, pct=lambda t: (0, max(0, min(99, int((t - 30) * .85)))))
    got = stages.fights(rows)
    check("fights", [(f["stage"], f["start"], f["lost"], f["won"]) for f in got],
          [("first", 20.0, [2, 0], "b"), ("seventy", 120.0, [1, 2], "a")])
    rows[41]["dead"]["a"] = "....."                               # one bad frame
    check("a flicker is not a second death", len(stages.deaths(rows)), 6)
    ot = timeline(200, dead=[('a', 0, 20, 30), ('a', 1, 24, 34), ('b', 0, 170, 180), ('b', 1, 172, 182)],
                  pct=lambda t: (0, max(0, min(99, int(t - 30)))))
    check("overtime hides the disc, still the last fight", [f["stage"] for f in stages.fights(ot)], ["first", "last"])
    whole = stages.control(rows)[0]["at"]
    check("each second has its stage", [whole[int(t * 2)][3] for t in (5, 24, 60, 125)], ["first", "first", "held", "seventy"])
    noisy = timeline(60, pct=lambda t: (0, int(t)))
    noisy[40]["pct"][1] = 92
    noisy[50]["pct"][1] = None
    check("a misread % is dropped", stages.percent(noisy, 1)[38:52:2], [19, 19, 21, 22, 23, 24, 24])
    two = timeline(120, point=lambda t: "A" if t < 50 else "C")
    check("a new point letter is a new round", len(stages.rounds(two)), 2)


def payload():
    """Two pushes: the first stalls past a checkpoint and runs into overtime,
    where a flash hides the track; the second starts after a stop in play."""
    rows = timeline(300, dead=[("a", 0, 40, 50), ("a", 1, 42, 52), ("b", 0, 120, 130), ("b", 1, 121, 131),
                               ("a", 0, 185, 195), ("a", 1, 186, 196), ("b", 2, 270, 280), ("b", 3, 271, 281)])
    for r in rows:
        t = r["t"]
        r.update(attack="b" if t < 200 else "a", track=0.0 if 180 < t < 184 else min(.5, t / 200) if t < 200 else (t - 220) / 200,
                 clock=max(0.0, 180 - t) if t < 200 else 400 - t)
    rows = [r for r in rows if not 200 <= r["t"] < 220]
    got = stages.pushes(rows, [.34, .7])
    check("pushes", [(f["round"], f["owner"], f["stage"], f["pct"], f["won"]) for f in got],
          [(1, "b", "first", [None, 20], "b"), (1, "b", "leg2", [None, 50], "a"),
           (1, "b", "over", [None, 50], "b"), (2, "a", "first", [25, None], "a")])
    one = stages.escort(rows, [.34, .7])[0]
    at = dict(zip((r["t"] for r in one["rows"]), one["at"]))
    check("each second of a push", [at[t] for t in (20, 60, 90, 182, 195)],
          [(10.0, "first"), (30.0, "leg1"), (45.0, "leg2"), (50.0, "over"), (50.0, "over")])


def highlights():
    """Highlights after a round show the payload further back: not play."""
    rows = timeline(160, dead=[("a", 0, 40, 50), ("a", 1, 42, 52), ("b", 0, 140, 150), ("b", 1, 141, 151)])
    for r in rows:
        r.update(attack="b", track=min(.6, r["t"] / 200) if r["t"] < 130 else .2, clock=200 - r["t"])
    one = stages.escort(rows, [.34, .7])
    check("highlights are cut", [(r["at"][-1][0], len(r["groups"])) for r in one], [(60.0, 1)])


def hybrid():
    """A Hybrid track opens with the capture point: the payload's road is the rest."""
    rows = timeline(200, dead=[("a", 0, 10, 20), ("a", 1, 12, 22)])
    for r in rows:
        r.update(attack="b", track=0.0 if r["t"] < 100 else .2 + (r["t"] - 100) / 125, clock=300 - r["t"])
    at = dict(zip((r["t"] for r in rows), stages.escort(rows, [.5], capture=.2)[0]["at"]))
    check("capture, then the payload", [at[t][1] for t in (5, 60, 120, 180)], ["first", "point", "leg1", "leg2"])
    check("the road starts after the point", [at[60][0], round(at[150][0])], [0.0, 50])


def laid():
    """The turn, scale and shift between two builds of one place."""
    import numpy as np

    from fightmap import merge
    rng = np.random.default_rng(1)
    a = rng.normal(size=(40, 3)) * 10
    turn = np.linalg.qr(rng.normal(size=(3, 3)))[0]
    turn *= np.sign(np.linalg.det(turn))
    s, _, _, share = merge.lay(a, 2.0 * a @ turn.T + 5, 0.1, scales=(1, 4))
    check("one build laid on another", (round(s, 3), share), (2.0, 1.0))


def road():
    """A position off the drawn floor is dropped, one just outside a wall kept."""
    from fightmap.build import outside
    square = [[0, 0], [10, 0], [10, 10], [0, 10]]
    check("distance outside a plan", [outside(square, q) for q in ((5, 5), (13, 5), (-3, -4))], [0.0, 3.0, 5.0])


def downs():
    """A death lasts until the player is seen alive for more than a second."""
    from fightmap.build import downs as read
    rows = timeline(60, dead=[("a", 1, 10, 20), ("b", 3, 30, 38)])
    rows[30]["dead"]["a"] = "....."                                # one odd frame at 15 s
    check("dead from and to", read(rows, 0), [[10.0, 19.5, 1], [30.0, 37.5, 8]])


rules()
payload()
highlights()
hybrid()
try:
    downs()
    road()
    laid()
except ImportError as exc:
    print(f"skip building: {exc}")
try:
    real_frames()
except ImportError as exc:
    print(f"skip real frames: {exc}")
print("fightmap:", "FAILED" if fails else "ok")
sys.exit(1 if fails else 0)
