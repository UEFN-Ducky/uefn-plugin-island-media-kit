"""Epic's published rules in the kit: artwork warnings with their repair, the policy list the panel
and the backend share, and the Discover trailer's clean picture."""
import importlib
from pathlib import Path
import re
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parents[2]
pkg = types.ModuleType("epic_rule_checks")
pkg.__path__ = [str(ROOT / "backend")]
sys.modules["epic_rule_checks"] = pkg
spec = importlib.import_module("epic_rule_checks.artwork.spec")
readiness = importlib.import_module("epic_rule_checks.render.readiness")


class Artwork(unittest.TestCase):
    def test_kit_defaults_are_clean(self):
        self.assertEqual(spec.warnings(dict(logoPos="bottom", adj={}, contrast=dict(L=4., P=5.))), [])
        self.assertEqual(spec.warnings({}), [])

    def test_a_logo_pushed_into_the_tag_area_is_reported_with_its_repair(self):
        for pos, ly in (("top", -11), ("bottom", 6)):
            t = dict(logoPos=pos, adj=dict(ly=ly))
            row = spec.warnings(t)[0]
            self.assertEqual(row["id"], "logo_in_ui_band")
            self.assertIn(pos, row["message"])
            t["adj"].update(row["fix"]["adjustments"])
            self.assertEqual(spec.warnings(t), [], "the repair clears the warning")
        # Moving the logo toward the middle of the picture is fine.
        self.assertEqual(spec.warnings(dict(logoPos="top", adj=dict(ly=9))), [])

    def test_low_contrast_names_the_thumbnail(self):
        rows = spec.warnings(dict(logoPos="bottom", contrast=dict(L=1.4, P=3.2)))
        self.assertEqual([r["id"] for r in rows], ["logo_contrast_landscape"])

    def test_panel_and_backend_show_the_same_rules_in_the_same_order(self):
        text = (ROOT / "ui" / "editor" / "model.js").read_text(encoding="utf-8")
        block = re.search(r"const POLICY=\[(.*?)\];", text, re.S).group(1)
        block = re.sub(r"^\s*//.*$", "", block, flags=re.M)
        self.assertEqual(re.findall(r"'([^']*)'", block), spec.POLICY)
        self.assertEqual(spec.POLICY[4], "No weapon crosshairs over a character\u2019s face or head", "stored confirmations keep their position")


def request(clips, media=()):
    return dict(sha256="x", range=dict(start=0, end=20, duration=20),
                sequence=dict(vMode="trailer", aspect="16:9", clips=clips, ga={str(i): True for i in range(5)}),
                media=[dict(id="v", kind="video", w=1920, h=1080), *media])


SHOT = dict(id="c", mediaId="v", track="V1", start=0, **{"in": 0, "out": 20}, speed=1)


class DiscoverTrailer(unittest.TestCase):
    def failed(self, *args):
        return [c["id"] for c in readiness.video_readiness(request(*args))["checks"] if not c["ok"]]

    def test_clean_trailer_passes(self):
        self.assertEqual(self.failed([SHOT]), [])

    def test_text_and_logos_fail(self):
        text = dict(id="t", kind="text", track="V2", start=1, **{"in": 0, "out": 3}, speed=1)
        logo = dict(id="l", mediaId="logo", track="V2", start=1, **{"in": 0, "out": 3}, speed=1)
        self.assertEqual(self.failed([SHOT, text]), ["no_text_or_logos"])
        self.assertEqual(self.failed([SHOT, logo], [dict(id="logo", kind="image", w=1440, h=608)]), ["no_text_or_logos"])


if __name__ == "__main__":
    unittest.main()
