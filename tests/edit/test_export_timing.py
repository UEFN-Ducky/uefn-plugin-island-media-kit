import sys as _sys, types as _types
from pathlib import Path as _Path
if "imk_runtime" not in _sys.modules:
    _pkg = _types.ModuleType("imk_runtime")
    _pkg.__path__ = [str(_Path(__file__).resolve().parents[2] / "backend")]
    _sys.modules["imk_runtime"] = _pkg
"""Regression checks for source clocks and frozen paint order."""
import unittest
from imk_runtime.edit import export_timing as timing
from export_fixtures import timing_checks

class TimingTests(unittest.TestCase):
    def test_panel_clock_cases(self):
        self.assertTrue(timing_checks()["ok"])

    def test_fractional_range_preserves_source_clock(self):
        clip = dict(start=3, speed=1.5, **{"in": 2.03, "out": 6.03})
        window = timing.clip_window(clip, 3.25, 0.5)
        self.assertAlmostEqual(window["source_start"], 2.405)
        self.assertAlmostEqual(window["source_end"], 3.155)
        self.assertAlmostEqual(window["local"], 0.25)

    def test_a_clip_with_a_clock_of_its_own(self):
        import imk_runtime.retime  # noqa: F401 - registers the clock
        clip = dict(start=1, speed=1, rev=True, hold=[dict(t=3, d=1)], **{"in": 2, "out": 4})
        self.assertAlmostEqual(timing.end(clip), 4)
        window = timing.clip_window(clip, 0, 10)
        self.assertEqual((window["length"], window["source_start"], window["source_end"]), (3, 4, 2))
        self.assertAlmostEqual(timing.source_time(clip, 2.5), 3)
        self.assertAlmostEqual(timing.browser_hold_source(clip, 4.5), 2.04)
        self.assertAlmostEqual(timing.browser_hold_source(clip, .5), 4)

    def test_sort_does_not_mutate_saved_sequence(self):
        clips = [dict(id="b", track="v", start=2), dict(id="a", track="v", start=1)]
        sequence = dict(clips=clips, lanes=[dict(id="v")])
        self.assertEqual([c["id"] for c in timing.ordered_clips(sequence)], ["a", "b"])
        self.assertEqual([c["id"] for c in clips], ["b", "a"])

if __name__ == "__main__":
    unittest.main()
