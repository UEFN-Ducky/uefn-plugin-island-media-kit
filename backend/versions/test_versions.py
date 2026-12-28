"""Versions follow the main video, keep what is theirs, and show what both sides changed."""
import copy
import importlib
from pathlib import Path
import re
import sys
import types
import unittest

pkg = types.ModuleType("versions_checks")
pkg.__path__ = [str(Path(__file__).resolve().parents[1])]
sys.modules["versions_checks"] = pkg
contracts = importlib.import_module("versions_checks.contracts")
edit = importlib.import_module("versions_checks.edit")
acceptance = importlib.import_module("versions_checks.contracts.acceptance")
versions = importlib.import_module("versions_checks.versions")
link = importlib.import_module("versions_checks.versions.link")
tl = importlib.import_module("versions_checks.edit.timeline")


def clip(ident, media, start, a, b, **more):
    return dict(copy.deepcopy(tl.CLIP0), id=ident, mediaId=media, track="V1", start=start, out=b, **{"in": a}, **more)


def title(ident, text, start, seconds, **more):
    return dict(copy.deepcopy(tl.CLIP0), id=ident, kind="text", text=text, font="Geist", size=90, ty=.5, track="T1", start=start, out=seconds, **{"in": 0}, **more)


class Linked(unittest.TestCase):
    def setUp(self):
        f = self.f = acceptance.Fixture((contracts, edit))
        self.main = f.sid

        def fill(doc):
            v = doc["video"]
            v["media"] = [dict(id="car", name="car.mp4", kind="video", w=1920, h=1080, duration=60.), dict(id="map", name="map.mp4", kind="video", w=1920, h=1080, duration=60.)]
            v["lanes"] = [dict(id="T1", hide=False, mute=False, lock=False), dict(id="V1", main=True, hide=False, mute=False, lock=False)]
            v["clips"] = [clip("a", "car", 0, 0, 4), clip("b", "map", 4, 0, 4), title("t", "DROP IN", 0, 3)]
            return doc
        self.assertTrue(f.core.mutate(f.pid, f.doc()["revision"], "fixture", fill)["ok"])
        self.tools = versions.build(f.api, f.core, f.actions)

    def call(self, name, **kw):
        if name not in ("imk_versions_get", "imk_version_preview"):
            kw.setdefault("expected_revision", self.f.doc()["revision"])
        return self.tools[name](project_id=self.f.pid, **kw)

    def make(self, fmt="9:16", **kw):
        r = self.call("imk_version_create", sequence_id=self.main, format=fmt, **kw)
        self.assertTrue(r["ok"], r)
        return r["version"]["id"]

    def row(self, ident):
        return next(q for q in tl.sequence_list(self.f.doc()["video"]) if q["id"] == ident)

    def clips(self, ident):
        return {c["id"]: c for c in self.row(ident)["clips"]}

    def edit(self, ident, fn):
        def change(doc):
            rows = tl.sequence_list(doc["video"])
            fn(next(q for q in rows if q["id"] == ident))
            return versions.write(doc, rows, {ident})
        self.assertTrue(self.f.core.mutate(self.f.pid, self.f.doc()["revision"], "edit", change)["ok"])

    def patch(self, ident, clip_id, **values):
        self.edit(ident, lambda q: next(c for c in q["clips"] if c["id"] == clip_id).update(values))

    def apply(self, **kw):
        r = self.call("imk_version_apply", sequence_id=self.main, **kw)
        self.assertTrue(r["ok"], r)
        return r

    def test_a_main_change_reaches_the_others_and_a_locked_crop_survives(self):
        tall, square = self.make(), self.make("1:1")
        self.assertEqual(self.clips(tall)["a"]["fit"], "cover")
        self.patch(tall, "a", x=22, scale=1.3)
        self.assertTrue(self.call("imk_version_state", version_id=tall, states=dict(crop="locked", titles="override"))["ok"])
        self.patch(tall, "t", text="DROP\nIN")
        self.patch(self.main, "a", out=3, exp=1.2, x=5)
        self.patch(self.main, "b", start=3)
        self.patch(self.main, "t", text="DROP IN NOW")
        docs = copy.deepcopy(self.f.data.docs)
        seen = self.call("imk_version_preview", sequence_id=self.main)
        self.assertEqual(self.f.data.docs, docs, "a preview stores nothing")
        self.assertEqual([(r["changes"], r["conflicts"]) for r in seen["items"]], [(3, 0), (4, 0)])
        revision = self.f.doc()["revision"]
        self.apply()
        self.assertEqual(self.f.doc()["revision"], revision + 1, "all versions in one edit")
        a = self.clips(tall)["a"]
        self.assertEqual((a["out"], a["exp"], a["x"], a["scale"], a["fit"]), (3, 1.2, 22, 1.3, "cover"))
        self.assertEqual((self.clips(tall)["b"]["start"], self.clips(tall)["t"]["text"], self.clips(square)["t"]["text"]), (3, "DROP\nIN", "DROP IN NOW"))
        self.assertEqual([r["changes"] for r in self.call("imk_version_preview", sequence_id=self.main)["items"]], [0, 0])
        # Undone as one.
        undo = self.f.records[-1]["inverse"][0]["params"]
        self.assertTrue(self.f.actions["imk_project_restore"](**undo)["ok"])
        self.assertEqual((self.clips(tall)["a"]["out"], self.clips(square)["a"]["out"]), (4, 4))

    def test_both_sides_changed_is_a_conflict_until_someone_decides(self):
        tall = self.make()
        self.patch(tall, "a", exp=.8)
        self.patch(self.main, "a", exp=1.5)
        row = self.apply()["items"][0]
        self.assertEqual((row["changes"], row["conflicts"]), (0, 1))
        self.assertEqual((row["rows"][0]["kind"], row["rows"][0]["part"], row["rows"][0]["name"]), ("conflict", "look", "car.mp4"))
        self.assertEqual(self.clips(tall)["a"]["exp"], .8)
        self.assertEqual(self.call("imk_versions_get", sequence_id=tall)["items"][0]["conflicts"], 1, "it stays open")
        self.apply(resolve="mine")
        self.assertEqual((self.clips(tall)["a"]["exp"], self.call("imk_versions_get")["items"][0]["conflicts"]), (.8, 0))
        self.patch(self.main, "a", exp=1.6)
        self.assertEqual(self.apply(resolve="main")["items"][0]["changes"], 1)
        self.assertEqual(self.clips(tall)["a"]["exp"], 1.6)

    def test_a_local_edit_the_main_video_did_not_touch_stays(self):
        tall = self.make()
        self.patch(tall, "b", sat=0)
        self.patch(self.main, "a", exp=1.5)
        kinds = {(r["clip_id"], r["kind"]) for r in self.apply()["items"][0]["rows"]}
        self.assertEqual(kinds, {("a", "update"), ("b", "own")})
        self.assertEqual(self.clips(tall)["b"]["sat"], 0)

    def test_new_and_removed_clips(self):
        tall, square = self.make(), self.make("1:1")
        self.patch(square, "b", x=30)
        # An ending only the tall one has.
        self.edit(tall, lambda q: q["clips"].append(clip("end", "map", 8, 50, 52, fit="cover")))

        def recut(q):
            q["clips"] = [c for c in q["clips"] if c["id"] != "b"] + [clip("c", "map", 4, 10, 12)]
        self.edit(self.main, recut)
        first, second = self.apply()["items"]
        self.assertEqual({(r["clip_id"], r["kind"]) for r in first["rows"]}, {("b", "remove"), ("c", "add"), ("end", "move")})
        got = self.clips(tall)
        self.assertEqual((sorted(got), got["c"]["fit"], got["end"]["start"]), (["a", "c", "end", "t"], "cover", 6))
        # Removed there, framed by hand here: shown, not thrown away.
        self.assertEqual([(r["clip_id"], r["why"]) for r in second["rows"] if r["kind"] == "conflict"], [("b", "Removed in the main video, edited here")])
        self.assertIn("b", self.clips(square))
        self.apply(resolve="main", version_ids=[square])
        self.assertNotIn("b", self.clips(square))
        # Deleted here stays deleted.
        self.edit(tall, lambda q: q.update(clips=[c for c in q["clips"] if c["id"] != "t"]))
        self.patch(self.main, "t", text="NEW")
        self.apply()
        self.assertNotIn("t", self.clips(tall))

    def test_apply_to_selected_versions_and_parts(self):
        tall, square = self.make(), self.make("1:1")
        self.call("imk_version_state", version_id=tall, states=dict(sound="override", look="locked"))
        self.patch(self.main, "a", volume=.3, exp=1.4)
        self.apply(version_ids=[tall])
        self.assertEqual((self.clips(tall)["a"]["volume"], self.clips(square)["a"]["volume"]), (1, 1))
        self.apply(parts=["sound"])
        self.assertEqual([self.clips(i)["a"]["volume"] for i in (tall, square)], [.3, .3])
        self.assertEqual(self.clips(square)["a"]["exp"], 1)
        self.apply(parts=["look"])
        self.assertEqual([self.clips(i)["a"]["exp"] for i in (tall, square)], [1, 1.4])
        self.assertFalse(self.call("imk_version_apply", sequence_id=self.main, version_ids=["nope"])["ok"])

    def test_tracks_markers_captions_and_the_mix_follow(self):
        tall = self.make()
        self.edit(self.main, lambda q: q.update(markers=[2.], audio=dict(duck=dict(on=True)), captions=dict(tracks=[dict(id="c")]), lanes=[dict(id="A1", hide=False, mute=False, lock=False)] + q["lanes"], clips=q["clips"] + [dict(clip("m", "car", 0, 0, 4), track="A1")]))
        self.call("imk_version_state", version_id=tall, states=dict(captions="locked"))
        self.apply()
        q = self.row(tall)
        self.assertEqual((q["markers"], q["audio"], q.get("captions"), [l["id"] for l in q["lanes"]]), ([2.], dict(duck=dict(on=True)), None, ["A1", "T1", "V1"]))
        # A track muted here stays muted.
        self.edit(tall, lambda q: q["lanes"][0].update(mute=True))
        self.patch(self.main, "a", exp=1.1)
        self.apply()
        self.assertTrue(self.row(tall)["lanes"][0]["mute"])

    def test_formats_and_languages(self):
        tall = self.make()
        self.assertFalse(self.call("imk_version_create", sequence_id=self.main, format="9:16")["ok"], "one of each")
        self.assertFalse(self.call("imk_version_create", sequence_id=self.main)["ok"])
        self.assertFalse(self.call("imk_version_create", sequence_id=self.main, format="2:1")["ok"])
        # Asked from inside a version, it is still a version of the main video.
        r = self.call("imk_version_create", sequence_id=tall, format="9:16", language="es")
        self.assertTrue(r["ok"], r)
        spanish = r["version"]
        self.assertEqual((spanish["language"], spanish["states"]["titles"], spanish["states"]["cuts"]), ("es", "override", "follow"))
        self.assertEqual(self.row(spanish["id"])["version"]["of"], self.main)
        self.patch(spanish["id"], "t", text="SALTA")
        self.patch(self.main, "a", out=3.5)
        self.patch(self.main, "t", text="JUMP")
        self.apply()
        self.assertEqual((self.clips(spanish["id"])["t"]["text"], self.clips(spanish["id"])["a"]["out"]), ("SALTA", 3.5))

    def test_the_open_video_is_updated_on_screen_and_its_export_is_stale(self):
        tall = self.make()
        self.assertTrue(self.f.actions["imk_sequence_apply"](project_id=self.f.pid, action="switch", payload=dict(sequence_id=tall), expected_revision=self.f.doc()["revision"])["ok"])
        self.patch(self.main, "a", exp=1.5)
        self.apply()
        self.assertEqual(next(c for c in self.f.doc()["video"]["clips"] if c["id"] == "a")["exp"], 1.5)

    def test_the_panel_has_the_same_parts_and_fingerprint(self):
        js = (Path(__file__).resolve().parents[2] / "ui" / "versions.js").read_text(encoding="utf-8")
        for name in ("CUTS", "SOUND", "CROP", "TITLES"):
            keys = re.search(name + r"=new Set\('([^']+)'", js).group(1).split()
            self.assertEqual(set(keys), set(getattr(link, name)), name)
        # The same line is in tests/ui/versions.test.cjs.
        self.assertEqual(link.fingerprint(dict(b=[1, .5, -2.25], a="Ü", c=None, d=dict(on=True))), "39ae8789")


if __name__ == "__main__":
    unittest.main()
