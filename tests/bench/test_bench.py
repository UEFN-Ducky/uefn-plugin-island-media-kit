"""The benchmark's own sums and fixtures. Run: py -3 -m unittest discover -s tests/bench -p "test_*.py" """
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fixtures  # noqa: E402
from pictures import difference, sheet  # noqa: E402
from PIL import Image  # noqa: E402

# By its path: all tests share one process, and "run" is a name others may use.
_spec = importlib.util.spec_from_file_location("imk_bench_run", HERE / "run.py")
run = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run)


def result(median, runs=5, **extra):
    return dict(dict(median=median, p95=median, runs=runs), **extra)


class Sums(unittest.TestCase):
    def test_spread(self):
        self.assertEqual(run.spread([5, 1, 2, 4, 3]), dict(median=3, p95=4.8, runs=5))
        self.assertIsNone(run.spread([]))

    def test_only_more_than_ten_percent_counts_and_only_after_enough_rounds(self):
        self.assertEqual(run.change(result(41), result(18)), (.439, "faster"))
        self.assertEqual(run.change(result(10), result(10.9))[1], "")
        self.assertEqual(run.change(result(10), result(11.2))[1], "slower")
        self.assertEqual(run.change(result(10, runs=2), result(20, runs=2)), (2.0, ""))
        self.assertEqual(run.change(None, result(1)), (None, ""))

    def test_rises(self):
        import numpy as np
        self.assertEqual(run.starts(np.array([1, 1, 0, 0, 0, 1, 1, 0, 1]), 2), [0, 5])
        self.assertEqual(run.starts(np.zeros(4), 2), [])

    def test_warnings_name_what_is_wrong(self):
        good = dict(output=[dict(fps=60)], drift_ms=[.1, -.2])
        row = dict(label="glow", busy_percent=5, warm=(1.31, "slower"), cold=(1.0, ""),
                   versions={"0.1.45": good, "now": dict(good, drift_ms=[0, 40.0], cancel_ok=False, refused=False)})
        said = "\n".join(run.warnings([row]))
        for part in ("warm is 31 % slower", "40.0 ms apart", "was not refused", "cancelling one export"):
            self.assertIn(part, said)
        self.assertEqual(run.warnings([dict(label="ok", busy_percent=5, warm=(1.0, ""), cold=(1.0, ""), versions={"a": good, "b": good})]), [])
        busy = run.warnings([dict(label="ok", busy_percent=80, seek=(1.5, "slower"), versions={})])
        self.assertEqual(len(busy), 1)  # a busy PC proves nothing slower
        self.assertIn("not reliable", busy[0])

    def test_only_a_refusal_for_the_frame_rates_counts(self):
        self.assertTrue(run.refused_for_rate(dict(ok=False, error="Use recordings with one frame rate.")))
        self.assertFalse(run.refused_for_rate(dict(ok=False, error="The video is too short.")))
        self.assertFalse(run.refused_for_rate(dict(ok=True, job_id="a")))

    def test_the_report_never_lands_in_the_repo(self):
        with self.assertRaises(SystemExit):
            run.outside_repo(run.ROOT / "tests/out")
        self.assertTrue(run.outside_repo(tempfile.gettempdir()))


class Pictures(unittest.TestCase):
    def test_difference(self):
        black = Image.new("RGB", (10, 10))
        self.assertEqual(difference(black, black), dict(mean=0, visible=0, worst=0))
        spot = black.copy()
        spot.paste((255, 255, 255), (0, 0, 5, 2))
        self.assertEqual(difference(black, spot), dict(mean=10, visible=10, worst=100))
        self.assertEqual(difference(black, Image.new("RGB", (10, 10), (10, 10, 10)))["visible"], 0)
        with self.assertRaises(ValueError):
            difference(black, Image.new("RGB", (9, 10)))

    def test_sheet(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "new/a.png"
            sheet(Image.new("RGB", (64, 36), "red"), Image.new("RGB", (64, 36), "blue"), path, width=64)
            with Image.open(path) as made:
                self.assertEqual(made.size, (64 * 3 + 16, 36))
                self.assertEqual(made.getpixel((150, 10)), (255, 0, 255))


class Fixtures(unittest.TestCase):
    def test_seven_fixtures_with_whole_timelines(self):
        for seconds, long_seconds in ((2., 20.), (30., 3600.)):
            cases = fixtures.cases(seconds, long_seconds)
            self.assertEqual({c["fixture"][0] for c in cases}, set("1234567"))
            self.assertEqual(len({c["id"] for c in cases}), len(cases))
            made = set(fixtures.recordings(seconds, long_seconds))
            for case in cases:
                json.dumps(case)
                self.assertLessEqual(set(case["media"]), made)
                for seq in case["sequences"]:
                    lanes = {lane["id"] for lane in seq["lanes"]}
                    self.assertEqual(len({c["id"] for c in seq["clips"]}), len(seq["clips"]), case["id"])
                    for clip in seq["clips"]:
                        self.assertIn(clip["track"], lanes)
                        self.assertGreater(clip["out"], clip["in"])
                        self.assertTrue(clip["mediaId"] in case["media"] or clip.get("kind") == "text")
                    length = max(c["start"] + (c["out"] - c["in"]) / c["speed"] for c in seq["clips"])
                    self.assertLessEqual(seq["outPt"] or 0, length)

    def test_a_faster_clip_uses_more_of_its_recording(self):
        self.assertEqual(fixtures.clip("a", "m", 1, 2, at=.5, speed=2)["out"], 4.5)


if __name__ == "__main__":
    unittest.main()
