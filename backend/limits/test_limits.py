"""Limits: defaults, Settings overrides, and refusals with a clear code."""
import importlib
from pathlib import Path
import sys
import types
import unittest

pkg = types.ModuleType("limits_checks")
pkg.__path__ = [str(Path(__file__).resolve().parents[1])]
sys.modules["limits_checks"] = pkg
limits = importlib.import_module("limits_checks.limits")


class Limits(unittest.TestCase):
    def test_render_max_600_accepts_10_min_refuses_11(self):
        prefs = {"limits_render_max_s": "600"}
        self.assertTrue(limits.check("render", prefs, seconds=600)["ok"])
        refused = limits.check("render", prefs, seconds=660)
        self.assertFalse(refused["ok"])
        self.assertEqual(refused["code"], "limit_exceeded")
        self.assertIn("600 s", refused["error"])

    def test_defaults_and_bad_values_fall_back(self):
        got = limits.load({"limits_render_max_s": "lots", "limits_stream_max_h": "-5", "limits_record_mb": "0"})
        self.assertEqual(got["render"], dict(max_s=3600, max_h=2160, fps=60, mb=8192, jobs=1))
        self.assertEqual(got["stream"]["max_h"], 1080)
        self.assertEqual(got["record"]["mb"], 0)

    def test_height_fps_mb_and_jobs(self):
        self.assertFalse(limits.check("stream", {}, height=2160)["ok"])
        self.assertFalse(limits.check("preview", {}, fps=60)["ok"])
        self.assertFalse(limits.check("preview", {}, mb=513)["ok"])
        self.assertTrue(limits.check("record", {"limits_record_mb": "0"}, mb=10 ** 6)["ok"])
        self.assertFalse(limits.check("render", {}, running=1)["ok"])
        self.assertEqual(limits.check("nope", {})["code"], "invalid_arguments")

    def test_settings_section_lists_every_field(self):
        props = limits.settings_section()["properties"]
        self.assertEqual(len(props), len(limits.KINDS) * len(limits.FIELDS))
        self.assertIn({"id": "limits_render_max_s", "type": "string", "label": "Render: Max seconds", "default": "3600"}, props)


if __name__ == "__main__":
    unittest.main()
