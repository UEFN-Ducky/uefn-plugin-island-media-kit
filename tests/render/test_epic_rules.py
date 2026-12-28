"""Epic's published rules in the kit: artwork warnings with their repair, the policy list the panel
and the backend share, the Discover trailer's clean picture and the gameplay video's unedited take."""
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


def request(clips, media=(), **sequence):
    return dict(sha256="x", range=dict(start=0, end=20, duration=20),
                sequence=dict(dict(vMode="trailer", aspect="16:9", clips=clips, ga={str(i): True for i in range(5)}), **sequence),
                media=[dict(id="v", kind="video", w=1920, h=1080), *media])


def captions(show=True, at=1000):
    return dict(tracks=[dict(id="k", show=show, cues=[dict(id="q", text="Go", w=[0], at=at, to=at + 900)])])


SHOT = dict(id="c", mediaId="v", track="V1", start=0, **{"in": 0, "out": 20}, speed=1)


def failed(*args, **sequence):
    return [c["id"] for c in readiness.video_readiness(request(*args, **sequence))["checks"] if not c["ok"]]


class DiscoverTrailer(unittest.TestCase):
    failed = staticmethod(failed)

    def test_clean_trailer_passes(self):
        self.assertEqual(self.failed([SHOT]), [])

    def test_text_and_logos_fail(self):
        text = dict(id="t", kind="text", track="V2", start=1, **{"in": 0, "out": 3}, speed=1)
        logo = dict(id="l", mediaId="logo", track="V2", start=1, **{"in": 0, "out": 3}, speed=1)
        self.assertEqual(self.failed([SHOT, text]), ["no_text_or_logos"])
        self.assertEqual(self.failed([SHOT, logo], [dict(id="logo", kind="image", w=1440, h=608)]), ["no_text_or_logos"])

    def test_captions_and_written_effects_are_text(self):
        self.assertEqual(self.failed([SHOT], captions=captions()), ["no_text_or_logos"])
        self.assertEqual(self.failed([SHOT], captions=captions(show=False)), [])
        self.assertEqual(self.failed([SHOT], captions=captions(at=60000)), [], "after the exported part")
        for name in readiness.TEXT_FX:
            self.assertEqual(self.failed([dict(SHOT, fx=[dict(id=name)])]), ["no_text_or_logos"])
            self.assertEqual(self.failed([dict(SHOT, fx=[dict(id=name, on=False)])]), [])
        self.assertEqual(self.failed([dict(SHOT, fx=[dict(id="shake")])]), [], "a trailer may have effects")

    def test_a_hidden_track_is_not_in_the_picture(self):
        text = dict(id="t", kind="text", track="V2", start=1, **{"in": 0, "out": 3}, speed=1)
        self.assertEqual(self.failed([SHOT, text], lanes=[dict(id="V2", hide=True), dict(id="V1", main=True)]), [])


class GameplayTake(unittest.TestCase):
    def take(self, *more, **patch):
        return failed([dict(SHOT, **patch), *more], vMode="gameplay", lanes=[dict(id="S", hide=True), dict(id="V1", main=True)])

    def test_one_take_with_its_own_sound_settings_passes(self):
        self.assertEqual(self.take(), [])
        quiet = dict(volume=.5, muted=False, fit="cover", transDur=1, gainDb=-3, pan=.2, group="g", link="l", take=1, takes=[dict(mediaId="v", shift=0)],
                     sampling="blend", ax=.2, transDir="left", sx=1.0, tracked=dict(items=[dict(id="i")]))
        self.assertEqual(self.take(**quiet), [])
        self.assertEqual(self.take(dict(SHOT, id="s", track="S")), [], "its detached sound plays from a hidden track")

    def test_every_change_to_the_picture_is_an_edit(self):
        changes = [dict(speed=2, out=40), dict(fadeIn=1), dict(opacity=.5), dict(scale=1.2), dict(x=20), dict(rot=5), dict(flip=True), dict(sat=0), dict(temp=-20),
                   dict(blend="screen"), dict(effect="glow"), dict(trans="cross"), dict(transOut="dipBlack"), dict(anim=[dict(t=0, scale=1)]), dict(fx=[dict(id="glow")]),
                   dict(masks=[dict(kind="ellipse")]), dict(key=dict(kind="chroma")), dict(stab=dict(denoise=20)), dict(tracked=dict(zoom=dict(item="i"))), dict(rev=True),
                   dict(ramp=[dict(t=0, v=2)]), dict(hold=[dict(t=1, d=1)]), dict(crop=dict(l=.1)), dict(corners=[[0, 0]] * 4), dict(sx=1.2), dict(sy=.9), dict(skx=5), dict(sky=5),
                   dict(layout=dict(kind="split"))]
        for patch in changes:
            self.assertEqual(self.take(**patch), ["single_unedited_take"], patch)
        self.assertEqual(set(readiness.RETOUCHES) - {k for patch in changes for k in patch}, set(), "every field is tried")
        for patch in (dict(fx=[dict(id="glow", on=False)]), dict(key=dict(kind="chroma", on=False)), dict(stab=dict(denoise=20, on=False))):
            self.assertEqual(self.take(**patch), [], "switched off")

    def test_a_second_picture_or_text_fails(self):
        self.assertEqual(self.take(dict(SHOT, id="d", track="V2")), ["single_unedited_take"])
        self.assertEqual(self.take(dict(id="t", kind="text", track="V2", start=1, **{"in": 0, "out": 3}, speed=1)), ["single_unedited_take", "no_text_overlays"])

    def test_the_panel_has_the_same_lists(self):
        text = (ROOT / "ui" / "editor" / "model.js").read_text(encoding="utf-8")
        for name in ("RETOUCHES", "TEXT_FX", "UNSEEN"):
            self.assertEqual(tuple(re.findall(r"'(\w+)'", re.search(name + r"=\[(.*?)\]", text).group(1))), getattr(readiness, name))


if __name__ == "__main__":
    unittest.main()
