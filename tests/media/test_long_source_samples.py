"""Frame sample counts for long sources and the capped export wait."""
import importlib, sys, types, unittest
from pathlib import Path
pkg = types.ModuleType("long_checks"); pkg.__path__ = [str(Path(__file__).resolve().parents[2] / "backend")]
sys.modules["long_checks"] = pkg
linked = importlib.import_module("long_checks.media.linked")
export = importlib.import_module("long_checks.automation.export")

class FrameSamples(unittest.TestCase):
    def test_counts(self):
        self.assertEqual(linked.frame_sample_count(20), 8)
        self.assertEqual(linked.frame_sample_count(1800), 8)
        self.assertEqual(linked.frame_sample_count(3600), 15)
        self.assertEqual(linked.frame_sample_count(13190.6), 48)
        self.assertEqual(linked.frame_sample_count(None), 8)
    def test_thumbnail_seeks_spread_over_the_count(self):
        argv = linked.thumbnail_command("ffmpeg", "x.mp4", 1000, 5, count=10)
        self.assertEqual(argv[argv.index("-ss") + 1], "500.0")

class ExportWait(unittest.TestCase):
    def test_wait_is_capped(self):
        self.assertLess(export.MAX_WAIT_SECONDS, 120, "the app gives a tool up after two minutes")
        seen = {}
        class Lifecycle(dict):
            pass
        actions = {"imk_render_create": lambda **kw: dict(ok=True, item=dict(id="j")),
                   "imk_render_get": lambda **kw: dict(ok=True, item=dict(id="j", project_id="p", sequence_id="s", status="running", progress=42)),
                   "imk_render_background_start": lambda **kw: dict(ok=True),
                   "imk_render_cancel": lambda **kw: dict(ok=True), "imk_render_config": lambda **kw: dict(ok=True),
                   "imk_asset_get": lambda **kw: dict(ok=True)}
        import time as clock
        original = clock.sleep
        clock.sleep = lambda s: seen.setdefault("slept", []).append(s) or (_ for _ in ()).throw(TimeoutError)
        try:
            fn = export.build(types.SimpleNamespace(), None, actions)["imk_export_sequence"]
            try:
                fn(project_id="p", sequence_id="s", kind="mp4", expected_revision=1, wait_seconds=1500)
            except TimeoutError:
                pass
        finally:
            clock.sleep = original
        self.assertTrue(seen["slept"] and seen["slept"][0] <= .25)

if __name__ == "__main__":
    unittest.main()
