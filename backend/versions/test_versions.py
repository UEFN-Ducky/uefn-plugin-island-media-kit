"""Versions follow the main video, keep what is theirs, and show what both sides changed."""
import copy
import importlib
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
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

    def call(self, tool, **kw):
        if tool not in ("imk_versions_get", "imk_version_preview"):
            kw.setdefault("expected_revision", self.f.doc()["revision"])
        return self.tools[tool](project_id=self.f.pid, **kw)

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


reframe = importlib.import_module("versions_checks.versions.reframe")
FFMPEG = shutil.which("ffmpeg")
WIDE, TALL = dict(id="m", w=1920, h=1080, kind="video", duration=60.), (720, 1280)
QUIET = dict(creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def box(name, *keys, hard=True, **more):
    return dict(name=name, hard=hard, keys=[dict(t=t, box=list(b)) for t, b in keys], **more)


class Framing(unittest.TestCase):
    def test_a_moving_subject_stays_in_every_frame_and_the_crop_moves_calmly(self):
        car = box("car", (0, (.05, .5, .1, .2)), (2, (.05, .5, .1, .2)), (6, (.8, .5, .1, .2)), (8, (.8, .5, .1, .2)))
        made = reframe.frame_clip(clip("a", "m", 0, 0, 8, keep=[car]), WIDE, TALL)
        self.assertEqual((made["layout"], made["problems"]), ("crop", []))
        shot = reframe.Shot(made["clip"], WIDE, TALL)
        middles = [shot.middle(made["clip"], t) for t in shot.ts]
        steps = [b - a for a, b in zip(middles, middles[1:])]
        self.assertGreaterEqual(min(steps), -1e-4, "never back and forth")
        self.assertLess(max(steps) * 30, .19, "no faster than the car itself")
        self.assertLess(len(made["clip"]["anim"]), 60)
        # The check is a real one: a crop that stands still loses it.
        still = dict(made["clip"], anim=[], x=0)
        self.assertGreater(reframe.check(still, WIDE, TALL)[0]["frames"], 100)

    def test_small_moves_leave_the_crop_standing(self):
        shake = box("face", *((i / 4, (.4 + .03 * (i % 2), .3, .1, .2)) for i in range(20)))
        made = reframe.frame_clip(clip("a", "m", 0, 0, 5, keep=[shake]), WIDE, TALL)
        self.assertEqual((made["layout"], made["clip"].get("anim")), ("crop", None))

    def test_the_crop_starts_again_at_a_cut_inside_the_clip(self):
        media = dict(WIDE, scenes=[dict(start=0, end=2), dict(start=2, end=4)])
        rows = [box("left", (0, (.1, .4, .1, .1)), to=1.99), box("right", (2, (.8, .4, .1, .1)), **{"from": 2.})]
        made = reframe.frame_clip(clip("a", "m", 0, 0, 4, keep=rows), media, TALL)
        self.assertEqual((made["layout"], made["problems"]), ("crop", []))
        shot = reframe.Shot(made["clip"], media, TALL)
        self.assertLess(shot.middle(made["clip"], 1.9), .3)
        self.assertGreater(shot.middle(made["clip"], 2.05), .7)
        self.assertAlmostEqual(shot.middle(made["clip"], .1), shot.middle(made["clip"], 1.9), places=3)

    def test_timer_and_driver_at_opposite_edges_become_a_split(self):
        rows = [box("driver", (0, (.02, .45, .25, .5))), box("timer", (0, (.84, .03, .13, .08)))]
        made = reframe.frame_clip(clip("a", "m", 0, 0, 4, keep=rows), WIDE, TALL)
        self.assertEqual((made["layout"], made["problems"]), ("split", []))
        self.assertIn("does not fit in the crop", made["tried"][0]["why"])
        top, below = made["clip"]["layout"]["panes"]
        self.assertGreater(top["src"][0] + top["src"][2], .97, "the timer is above, as in the picture")
        self.assertEqual((top["dst"], below["dst"]), ([0, 0, 1, .3], [0, .3, 1, .7]))
        for pane in (top, below):
            shape = pane["src"][2] * 1920 / (pane["src"][3] * 1080)
            self.assertAlmostEqual(shape, pane["dst"][2] * 720 / (pane["dst"][3] * 1280), places=3, msg="nothing is stretched")
        self.assertEqual(reframe.frame_clip(clip("a", "m", 0, 0, 4, keep=rows), WIDE, TALL, "inset")["problems"], [])
        self.assertEqual(reframe.frame_clip(clip("a", "m", 0, 0, 4, keep=rows), WIDE, TALL, "full")["problems"], [])
        # Asked for the crop all the same: it says what is cut and when.
        forced = reframe.frame_clip(clip("a", "m", 0, 0, 4, keep=rows), WIDE, TALL, "crop")
        self.assertTrue(forced["problems"])
        self.assertEqual(forced["problems"][0]["start"], 0)

    def test_something_wide_or_too_fast_shows_the_whole_picture(self):
        wide = reframe.frame_clip(clip("a", "m", 0, 0, 4, keep=[box("scoreboard", (0, (.1, .1, .8, .1)))]), WIDE, TALL)
        self.assertEqual((wide["layout"], wide["problems"], wide["clip"]["layout"]["ground"]), ("full", [], True))
        dash = box("car", (0, (.02, .4, .1, .1)), (1, (.02, .4, .1, .1)), (1.4, (.85, .4, .1, .1)))
        fast = reframe.frame_clip(clip("a", "m", 0, 0, 3, keep=[dash]), WIDE, TALL)
        self.assertEqual(fast["layout"], "full")
        self.assertIn("too fast", fast["tried"][0]["why"])

    def test_other_shapes_and_retimed_clips(self):
        high = dict(WIDE, w=1080, h=1920)
        climber = box("climber", (0, (.4, .85, .1, .1)), (8, (.4, .02, .1, .1)))
        made = reframe.frame_clip(clip("a", "m", 0, 0, 8, keep=[climber], speed=2), high, (1280, 720))
        self.assertEqual((made["layout"], made["problems"]), ("crop", []))
        self.assertTrue(all("y" in k and k["t"] <= 4 for k in made["clip"]["anim"]))
        same = reframe.frame_clip(clip("a", "m", 0, 0, 4), WIDE, (1280, 720))
        self.assertEqual((same["layout"], same["clip"]["x"], same["clip"].get("anim")), ("crop", 0, None))

    def test_boxes_are_checked(self):
        for bad in ([.9, .1, .2, .1], [0, 0, 0, 1], [0, 0, 1], "x", [0, 0, float("nan"), 1]):
            with self.assertRaises(ValueError):
                reframe.checked_box(bad)
        with self.assertRaises(ValueError):
            reframe.frame_clip(clip("a", "m", 0, 0, 4), WIDE, TALL, "split")

    def test_what_moves_is_found(self):
        w, h = reframe.GRID

        def picture(at):
            return bytes(200 if at <= i % w < at + 6 and 10 < i // w < 20 else 40 for i in range(w * h))
        raw = b"".join(picture(4 + 2 * i) for i in range(25))
        seen = reframe.steady(reframe.movement(raw, 0))
        self.assertLess(seen[2], .3)
        self.assertGreater(seen[-1], .75)
        self.assertIsNone(reframe.steady(reframe.movement(picture(9) * 6, 0)), "nothing moves")

    @unittest.skipUnless(FFMPEG, "needs ffmpeg")
    def test_the_export_shows_the_panes_where_they_belong(self):
        graph = importlib.import_module("versions_checks.render.graph")
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "source.png"
            # Left third red, middle green, right third blue.
            subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=0x00FF00:s=960x540", "-vf", "drawbox=0:0:320:540:red:fill,drawbox=640:0:320:540:blue:fill", "-frames:v", "1", str(source)], check=True, **QUIET)

            def drawn(layout, places):
                made = dict(clip("a", "m", 0, 0, 1), fit="cover", kind="image", layout=layout)
                request = dict(output=dict(width=360, height=640, fps="10", container="mp4"), range=dict(start=0, duration=.5), media=[dict(id="m", kind="image", w=960, h=540)],
                               sequence=dict(clips=[made], lanes=[dict(id="V1", main=True)]))
                plan = graph.compile_graph(request, dict(m=source))
                run = subprocess.run([FFMPEG, "-v", "error", *plan["input_arguments"], "-filter_complex", plan["filter_complex"] + ";[vout]format=rgb24[seen]", "-map", "[seen]", "-frames:v", "1", "-f", "rawvideo", "-", "-map", "[aout]", "-f", "null", "-"], capture_output=True, **QUIET)
                self.assertEqual(run.returncode, 0, run.stderr[:900])
                return [tuple(run.stdout[(int(y * 640) * 360 + int(x * 360)) * 3:][:3]) for x, y in places]

            def near(got, want):
                self.assertTrue(all(abs(a - b) < 40 for a, b in zip(got, want)), (got, want))
            split = dict(kind="split", ground=False, panes=[dict(src=[.70, .2, .2, .2 * (16 / 9) / (360 / 192)], dst=[0, 0, 1, .3]), dict(src=[0, 0, .3, .3 * (16 / 9) / (360 / 448)], dst=[0, .3, 1, .7])])
            above, below, edge = drawn(split, [(.5, .15), (.5, .6), (.02, .98)])
            near(above, (0, 0, 255))
            near(below, (255, 0, 0))
            near(edge, (255, 0, 0))
            full = dict(kind="full", ground=True, panes=[dict(src=[0, 0, 1, 1], dst=[0, .3418, 1, .3164])])
            left, middle, right, ground = drawn(full, [(.1, .5), (.5, .5), (.9, .5), (.5, .1)])
            near(left, (255, 0, 0))
            near(middle, (0, 255, 0))
            near(right, (0, 0, 255))
            self.assertTrue(100 < ground[1] < 190 and ground[0] < 90, ("a darker copy behind it", ground))

    @unittest.skipUnless(FFMPEG, "needs ffmpeg")
    def test_a_clip_in_parts_changes_as_one_picture(self):
        graph = importlib.import_module("versions_checks.render.graph")
        W, H = 180, 320
        colors = {"bg": [0, 0, 0, 1], "fg-inverse": [255, 255, 255, 1]}
        split = dict(kind="split", ground=False, panes=[dict(src=[.7, .2, .2, .2], dst=[0, 0, 1, .3]), dict(src=[.05, 0, .2, 1], dst=[0, .3, 1, .7])])
        inset = dict(kind="inset", ground=False, panes=[dict(src=[.4, 0, .2, 1], dst=[0, 0, 1, 1]), dict(src=[.75, .2, .2, .2], dst=[.5, .1, .4, .2])])
        with tempfile.TemporaryDirectory() as folder:
            film, grey, out = Path(folder) / "film.webm", Path(folder) / "grey.png", Path(folder) / "out.mkv"
            # Left third red, middle green, right third blue.
            subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=0x00FF00:s=960x540:r=10:d=3", "-vf", "drawbox=0:0:320:540:red:fill,drawbox=640:0:320:540:blue:fill,scale=out_color_matrix=bt709:out_range=tv",
                            "-c:v", "libvpx-vp9", "-crf", "20", "-b:v", "0", "-cpu-used", "8", "-deadline", "realtime", "-colorspace", "bt709", "-color_range", "tv", str(film)], check=True, **QUIET)
            subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=0xC8C8C8:s=960x540", "-frames:v", "1", str(grey)], check=True, **QUIET)
            media = [dict(id="m", kind="video", w=960, h=540, duration=3, video_codec="vp9", has_audio=False), dict(id="g", kind="image", w=960, h=540)]

            def export(clips, seconds):
                request = dict(output=dict(width=W, height=H, fps="10", container="mp4"), range=dict(start=0, duration=seconds), media=media, render_context=dict(colors=colors),
                               sequence=dict(clips=clips, lanes=[dict(id="V2"), dict(id="V1", main=True)]))
                plan = graph.compile_graph(request, dict(m=film, g=grey))
                run = subprocess.run([FFMPEG, "-v", "error", "-y", *plan["input_arguments"], "-filter_complex", plan["filter_complex"], "-map", "[vout]", "-map", "[aout]", "-c:v", "ffv1", str(out)], capture_output=True, **QUIET)
                self.assertEqual(run.returncode, 0, run.stderr[:900])
                raw = subprocess.run([FFMPEG, "-v", "error", "-i", str(out), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True, **QUIET).stdout
                self.assertEqual(len(raw), round(seconds * 10) * W * H * 3, "every frame is there")
                return lambda frame, x, y: tuple(raw[((frame * H + int(y * H)) * W + int(x * W)) * 3:][:3])

            def near(got, want, why=""):
                self.assertTrue(all(abs(a - b) < 26 for a, b in zip(got, want)), (why, got, want))
            pair = lambda layout, trans: [dict(clip("a", "g", 0, 0, 1), kind="image", fit="cover"), dict(clip("b", "m", 1, 0, 1.5), layout=layout, trans=trans, transDur=1)]
            seen = export(pair(split, "cross"), 2.5)
            near(seen(5, .5, .15), (200, 200, 200))
            near(seen(15, .5, .15), (100, 100, 228), "halfway, the upper part")
            near(seen(15, .5, .6), (228, 100, 100), "halfway, the lower part")
            near(seen(23, .5, .15), (0, 0, 255))
            near(seen(23, .5, .295), (0, 0, 255), "the parts touch")
            near(seen(23, .5, .31), (255, 0, 0), "the parts touch")
            seen = export(pair(inset, "dipBlack"), 2.5)
            behind, above = seen(15, .2, .8)[1], seen(15, .7, .2)[2]
            self.assertTrue(100 < behind < 155, behind)
            self.assertLess(abs(behind - above), 12, "both are equally dark")
            # Leaving with a fade: the part on top never lets the one behind it through.
            seen = export([dict(clip("b", "m", 0, 0, 1), layout=inset, transOut="cross", transOutDur=.8)], 1)
            self.assertLess(seen(6, .7, .2)[1], 26)
            # The last frame of a clip in parts stays while the next one fades in; a crop cuts the finished picture.
            seen = export([dict(clip("b", "m", 0, 0, 1), layout=split), dict(clip("a", "g", 1, 0, 1), kind="image", fit="cover", trans="cross", transDur=1)], 2)
            near(seen(15, .5, .6), (228, 100, 100), "the held frame")
            seen = export([dict(clip("b", "m", 0, 0, 1), layout=split, crop=dict(l=.5, t=0, r=0, b=.5))], 1)
            near(seen(5, .25, .15), (0, 0, 0))
            near(seen(5, .75, .15), (0, 0, 255))
            near(seen(5, .75, .45), (255, 0, 0))
            near(seen(5, .75, .6), (0, 0, 0))

    @unittest.skipUnless(FFMPEG, "needs ffmpeg")
    def test_parts_have_no_dark_rim(self):
        graph = importlib.import_module("versions_checks.render.graph")
        split = dict(kind="split", ground=False, panes=[dict(src=[.772, 0, .216, .2048], dst=[0, 0, 1, .3]), dict(src=[0, 0, .452201, 1], dst=[0, .3, 1, .7])])
        inset = dict(kind="inset", ground=False, panes=[dict(src=[.3, 0, .3164, 1], dst=[0, 0, 1, 1]), dict(src=[.6123, .1077, .2, .2], dst=[.4537, .0813, .5, .1571])])
        with tempfile.TemporaryDirectory() as folder:
            film = Path(folder) / "white.webm"
            subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=white:s=1920x1080:r=10:d=1", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libvpx-vp9",
                            "-crf", "20", "-b:v", "0", "-cpu-used", "8", "-deadline", "realtime", "-colorspace", "bt709", "-color_range", "tv", str(film)], check=True, **QUIET)
            media = [dict(id="m", kind="video", w=1920, h=1080, duration=1, video_codec="vp9", has_audio=False)]
            for W, H in ((1080, 1920), (270, 480), (202, 358)):
                for name, layout, scale in (("split", split, 1), ("split, larger", split, 1.37), ("split, much larger", split, 2.6), ("inset", inset, 1), ("inset, larger", inset, 1.37)):
                    with self.subTest(name, size=(W, H)):
                        request = dict(output=dict(width=W, height=H, fps="10", container="mp4"), range=dict(start=0, duration=.2), media=media,
                                       sequence=dict(clips=[dict(clip("a", "m", 0, 0, 1), fit="cover", layout=layout, scale=scale)], lanes=[dict(id="V1", main=True)]))
                        plan = graph.compile_graph(request, dict(m=film), sound=False)
                        run = subprocess.run([FFMPEG, "-v", "error", *plan["input_arguments"], "-filter_complex", plan["filter_complex"] + ";[vout]format=gray[seen]", "-map", "[seen]", "-frames:v", "1", "-f", "rawvideo", "-"],
                                             capture_output=True, **QUIET)
                        self.assertEqual(run.returncode, 0, run.stderr[:900])
                        seen = run.stdout
                        self.assertEqual(len(seen), W * H)
                        middle = seen[H // 2 * W + W // 2]
                        self.assertGreater(middle, 230)
                        # The darkest pixel anywhere, so no row, column or rim of the part on top is darker.
                        darkest = min(range(W * H), key=seen.__getitem__)
                        self.assertLessEqual(middle - seen[darkest], 3, ("row", darkest // W, "column", darkest % W))

    def test_no_layout_leaves_an_export_as_it_was(self):
        request = dict(sequence=dict(clips=[clip("a", "m", 0, 0, 1)], lanes=[]), output={}, media=[])
        self.assertIs(reframe.on_frame(request), request)


class FramingTools(unittest.TestCase):
    setUp, call, make, row, clips, edit, patch, apply = (getattr(Linked, n) for n in ("setUp", "call", "make", "row", "clips", "edit", "patch", "apply"))

    def test_boxes_marked_in_the_main_video_frame_its_versions(self):
        tall = self.make()
        for name, place in (("driver", [.02, .45, .25, .5]), ("timer", [.84, .03, .13, .08])):
            r = self.call("imk_frame_keep", sequence_id=self.main, clip_id="a", name=name, box=place)
            self.assertTrue(r["ok"], r)
        self.assertEqual({p["name"] for p in self.call_read("imk_version_check", version_id=tall)["problems"]}, {"driver", "timer"})
        docs = copy.deepcopy(self.f.data.docs)
        seen = self.call_read("imk_version_reframe", version_id=tall, preview=True)
        self.assertEqual(self.f.data.docs, docs)
        self.assertEqual([(i["clip_id"], i["layout"]) for i in seen["items"]], [("a", "split"), ("b", "crop")])
        self.assertIn("In the middle", seen["items"][1]["note"], "footage that can't be read is framed in the middle, and it says so")
        self.assertTrue(self.call("imk_version_reframe", version_id=tall)["ok"])
        self.assertEqual(self.call_read("imk_version_check", version_id=tall)["problems"], [])
        self.assertEqual(self.clips(tall)["a"]["layout"]["kind"], "split")
        self.assertNotIn("layout", self.clips(self.main)["a"])
        # An update from the main video leaves the framing alone.
        self.patch(self.main, "a", exp=1.3, x=9)
        self.apply()
        self.assertEqual((self.clips(tall)["a"]["layout"]["kind"], self.clips(tall)["a"]["exp"], self.clips(tall)["a"]["x"]), ("split", 1.3, 0))
        self.call("imk_version_state", version_id=tall, states=dict(crop="locked"))
        self.assertFalse(self.call("imk_version_reframe", version_id=tall)["ok"])
        gone = self.call("imk_frame_keep", sequence_id=self.main, clip_id="a", name="timer", remove=True)
        self.assertEqual([r["name"] for r in gone["keep"]], ["driver"])

    def call_read(self, tool, **kw):
        return self.tools[tool](project_id=self.f.pid, **kw)

    @unittest.skipUnless(FFMPEG, "needs ffmpeg")
    def test_real_footage_is_followed(self):
        with tempfile.TemporaryDirectory() as folder:
            film = Path(folder) / "film.mkv"
            subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=0x202020:s=640x360:r=15:d=4", "-f", "lavfi", "-i", "color=white:s=60x60:r=15:d=4", "-filter_complex", "[0][1]overlay=x='20+t*130':y=150", "-c:v", "ffv1", str(film)], check=True, **QUIET)
            row = dict(WIDE, w=640, h=360, duration=4.)
            shot = reframe.Shot(clip("a", "m", 0, 0, 4), row, TALL)
            aim = reframe.aim_of(shot, 0., reframe.movement(versions.watch(FFMPEG, film, 0, 4), 0))
        made = reframe.frame_clip(clip("a", "m", 0, 0, 4), row, TALL, "auto", aim)
        self.assertEqual(made["layout"], "crop")
        self.assertLess(shot.middle(made["clip"], .3), .32)
        self.assertGreater(shot.middle(made["clip"], 3.7), .62)
        # The square itself never leaves the picture.
        square = box("square", (0, (20 / 640, .42, 60 / 640, .16)), (4, (540 / 640, .42, 60 / 640, .16)))
        self.assertEqual(reframe.check(dict(made["clip"], keep=[square]), row, TALL), [])


if __name__ == "__main__":
    unittest.main()
