#!/usr/bin/env python3
"""Every S tier card layer has been through tone_hero_cards.py: the ledger
holds the hash of each cut.webp and card-bg.webp as it stands. A layer
rebuilt by build_hero_cutouts.py and not toned again fails here, naming
the hero; run python3 pipeline/tone_hero_cards.py."""
from __future__ import annotations

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tone_hero_cards as T  # noqa: E402


class ToneLedger(unittest.TestCase):
    def test_every_layer_toned(self):
        with open(T.LEDGER, "r", encoding="utf-8") as f:
            ledger = json.load(f)
        missing = []
        for hero in sorted(os.listdir(T.ART_DIR)):
            folder = os.path.join(T.ART_DIR, hero)
            for name in ("cut.webp", "card-bg.webp"):
                path = os.path.join(folder, name)
                if os.path.exists(path) and (ledger.get(hero) or {}).get(name) != T.sha(path):
                    missing.append(hero + "/" + name)
        self.assertEqual(missing, [], "not toned; run pipeline/tone_hero_cards.py")

    def test_curve_only_lifts(self):
        lut = T.curve(10, 220, 0.6)
        self.assertEqual(lut[0], 0)
        self.assertEqual(lut[255], 255)
        self.assertTrue(all(lut[i] <= lut[i + 1] for i in range(255)))


if __name__ == "__main__":
    unittest.main()
