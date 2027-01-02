#!/usr/bin/env python3
"""The season data kept by hand: patches.v1.js and patch_changes.v1.js agree
with each other and with the hero list, so a typo never hides a hero's changes."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import proc_text  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")
DATA = os.path.join(ROOT, "assets", "data")


@unittest.skipUnless(NODE, "node is not installed")
class PatchChanges(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        js = "global.window={};for(const f of process.argv.slice(1))require(f);console.log(JSON.stringify(window))"
        out = subprocess.run([NODE, "-e", js, os.path.join(DATA, "patches.v1.js"), os.path.join(DATA, "patch_changes.v1.js")],
                             capture_output=True, text=True, check=True, **proc_text.PIPE_TEXT).stdout
        w = json.loads(out)
        cls.patches, cls.c = w["OWCS_PATCHES"]["patches"], w["OWCS_PATCH_CHANGES"]
        with open(os.path.join(ROOT, "pipeline", "sample_data.json"), encoding="utf-8") as f:
            cls.heroes = {h["id"] for h in json.load(f)["heroes"]}

    def test_every_patch_has_a_season_newest_first(self):
        dates = [p["date"] for p in self.patches]
        self.assertEqual(dates, sorted(dates, reverse=True))
        for p in self.patches:
            self.assertRegex(p["season"], r"^Season \d+$")

    def test_changes_are_for_a_patch_on_file(self):
        p = next(p for p in self.patches if p["id"] == self.c["patch"])
        self.assertEqual((p["season"], p["url"]), (self.c["season"], self.c["url"]))

    def test_every_hero_is_known_and_every_row_complete(self):
        self.assertEqual((set(self.c["heroes"]) | set(self.c["added"])) - self.heroes, set())
        for h, rows in self.c["heroes"].items():
            for r in rows:
                self.assertEqual(len(r), 3, h)
                self.assertIn(r[0], ("up", "down", ""), h)
                self.assertTrue(r[1] and r[2], h)

    def test_pages_that_draw_them_load_them(self):
        for page in ("hero.html", "tiers.html"):
            with open(os.path.join(ROOT, page), encoding="utf-8") as f:
                html = f.read()
            self.assertTrue(re.search(r"patch_changes\.v1\.js.*patchchanges\.js", html, re.S), page)


if __name__ == "__main__":
    unittest.main()
