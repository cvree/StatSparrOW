#!/usr/bin/env python3
"""Offline tests for pipeline/outage.py and the workflows that use it."""
from __future__ import annotations

import email.message
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
import liquipedia_schedule as LQ  # noqa: E402
import outage as O  # noqa: E402
import pov_feed as F  # noqa: E402


def http(code, retry_after=None):
    h = email.message.Message()
    if retry_after:
        h["Retry-After"] = retry_after
    return urllib.error.HTTPError("https://x.invalid", code, "x", h, None)


class TestOutage(unittest.TestCase):
    def test_what_counts_as_down(self):
        for e in (http(429), http(503), urllib.error.URLError("dns"), TimeoutError(), ConnectionResetError()):
            self.assertTrue(O.is_down(e), e)
        for e in (http(404), http(403), ValueError("parse")):
            self.assertFalse(O.is_down(e), e)

    def test_retries_then_succeeds_and_honours_retry_after(self):
        answers, waits = [http(429, "60"), http(503), "ok"], []

        def call():
            a = answers.pop(0)
            if isinstance(a, Exception):
                raise a
            return a
        self.assertEqual(O.retry(call, "t", waits.append), "ok")
        self.assertEqual(waits, [60, 45])
        self.assertEqual(O.wait_for(http(429, "9999"), 0), O.MAX_WAIT)

    def test_a_real_error_is_not_retried(self):
        waits = []
        with self.assertRaises(urllib.error.HTTPError):
            O.retry(mock.Mock(side_effect=http(404)), "t", waits.append)
        self.assertEqual(waits, [])

    def test_fetchers_exit_75_only_for_an_outage(self):
        with mock.patch.object(O.time, "sleep"), mock.patch("urllib.request.urlopen") as u:
            for exc, pov, lq in ((http(503), O.EXIT_DOWN, O.EXIT_DOWN), (http(404), 1, 2)):
                u.side_effect = exc
                self.assertEqual(F.main([]), pov)
                self.assertEqual(LQ.main([]), lq)


@unittest.skipUnless(os.name == "posix", "the script runs on the Linux runner")
class TestSourceDownScript(unittest.TestCase):
    """Runs the script with a stand-in `gh` that answers run ids, then what
    the "Source was down" step did in each run."""

    def run_it(self, history):
        with tempfile.TemporaryDirectory() as d:
            gh = Path(d) / "gh"
            gh.write_text("#!/usr/bin/env bash\n"
                          "h=(" + " ".join(history) + ")\n"
                          "case \"$*\" in\n"
                          "  *workflows/*) for i in \"${!h[@]}\"; do echo $i; done ;;\n"
                          "  *jobs*) n=${2#*runs/}; echo ${h[${n%%/*}]} ;;\n"
                          "esac\n", encoding="utf-8")
            gh.chmod(0o755)
            env = dict(os.environ, PATH=d + os.pathsep + os.environ["PATH"], GITHUB_REPOSITORY="o/r",
                       GITHUB_RUN_ID="999", GITHUB_WORKFLOW_REF="o/r/.github/workflows/x.yml@refs/heads/main",
                       GITHUB_REF_NAME="main")
            return subprocess.run(["bash", str(ROOT / ".github/scripts/source-down.sh"), "Feed", "3"],
                                  env=env, capture_output=True, encoding="utf-8")

    def test_a_passing_outage_is_green_with_a_warning(self):
        r = self.run_it(["skipped", "success", "success"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("::warning::", r.stdout)

    def test_a_lasting_outage_is_red(self):
        for h in (["success", "success", "skipped"], ["failure", "success"]):
            r = self.run_it(h)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("::error::", r.stdout)


if __name__ == "__main__":
    unittest.main()
