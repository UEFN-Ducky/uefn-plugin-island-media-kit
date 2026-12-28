"""Crop, corners, width and height, skew and anchor: checked values, the exported picture against one drawn by
Pillow from the same math, and the two tools. Run: py -3 -m unittest discover -s backend/transform -p "test_*.py" """
import math
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from importlib import import_module
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageStat

ROOT = Path(__file__).resolve().parents[2]
pkg = types.ModuleType("transform_checks")
pkg.__path__ = [str(ROOT / "backend")]
sys.modules["transform_checks"] = pkg
transform = import_module("transform_checks.transform")
shape = import_module("transform_checks.transform.shape")
fields = import_module("transform_checks.edit.fields")
tl = import_module("transform_checks.edit.timeline")
graph = import_module("transform_checks.render.graph")
import_module("transform_checks.masks")  # its steps stand before the shape, as in the plugin
SW, SH, W, H = 320, 200, 480, 270


def ffmpeg():
    found = os.environ.get("DUCKY_FFMPEG") or shutil.which("ffmpeg")
    if not found:
        sys.path.insert(0, str(ROOT / "tests/render"))
        found = import_module("test_effects_blends").EXE
    return found


def picture(path):
    im = Image.new("RGB", (SW, SH))
    im.putdata([(40 + x * 200 // SW, 40 + y * 200 // SH, 200 - x * 150 // SW) for y in range(SH) for x in range(SW)])
    d = ImageDraw.Draw(im)
    d.rectangle((40, 30, 120, 90), fill=(250, 220, 40))
    d.ellipse((190, 90, 290, 180), fill=(20, 200, 90))
    im.save(path)
    return im


def exported(path, clip, out, at=0, bg=None):
    """The frame of the export at second ``at``, on black or on ``bg``."""
    clip = dict(id="c", mediaId="m", track="V1", start=0, speed=1, fit="contain", scale=1, x=0, y=0, rot=0, flip=False, **{"in": 0, "out": 1}) | clip
    request = dict(output=dict(width=W, height=H, fps="10", container="mp4"), range=dict(start=at, duration=.2), media=[dict(id="m", kind="image", w=SW, h=SH)],
                   sequence=dict(lanes=[dict(id="V1", main=True)], clips=[clip]), **(dict(render_context=dict(colors=dict(bg=bg))) if bg else {}))
    plan = graph.compile_graph(request, dict(m=str(path)))
    picked = plan["filter_complex"].replace("format=yuv420p[vout]", "format=gbrp[vout]")
    run = subprocess.run([ffmpeg(), "-v", "error", "-y", *plan["input_arguments"], "-filter_complex", picked, "-map", "[vout]", "-frames:v", "1", str(out),
                          "-map", "[aout]", "-f", "null", "-"], capture_output=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if run.returncode:
        raise AssertionError(run.stderr.decode(errors="replace")[:2000])
    return Image.open(out).convert("RGB")


def drawn(source, clip):
    """The same clip drawn by Pillow, twice as large and scaled down for smooth edges."""
    k = 2
    s, flip, rot = clip.get("scale", 1), -1 if clip.get("flip") else 1, math.radians(clip.get("rot", 0))
    w, h = (n * min(W / SW, H / SH) * k for n in (SW, SH))
    turn = [[s * flip * math.cos(rot), -s * math.sin(rot), (W / 2 + clip.get("x", 0) / 100 * W) * k],
            [s * flip * math.sin(rot), s * math.cos(rot), (H / 2 + clip.get("y", 0) / 100 * H) * k], [0, 0, 1]]
    back = shape.inverse(shape.multiply(turn, shape.matrix(clip, w, h)))
    left, top, right, bottom = shape.crop_of(clip)
    cut = Image.new("RGBA", (SW + 4, SH + 4))
    box = tuple(round(n) for n in (left * SW, top * SH, (1 - right) * SW, (1 - bottom) * SH))
    cut.paste(source.crop(box), (box[0] + 2, box[1] + 2))
    c = [[back[0][j] * SW + 2 * back[2][j] for j in range(3)], [back[1][j] * SH + 2 * back[2][j] for j in range(3)], back[2]]
    flat = [n / c[2][2] for row in c for n in row][:8]
    big = cut.transform((W * k, H * k), Image.Transform.PERSPECTIVE, flat, Image.Resampling.BILINEAR)
    out = Image.new("RGBA", big.size, (0, 0, 0, 255))
    out.alpha_composite(big)
    return out.convert("RGB").resize((W, H), Image.Resampling.BOX)


class Export(unittest.TestCase):
    CASES = {
        "nothing": dict(),
        "crop 10 % left on a 2x clip": dict(crop=dict(l=.1, t=0, r=0, b=0), scale=2, x=60),
        "crop all": dict(crop=dict(l=.1, t=.2, r=.25, b=.05), rot=20),
        "narrow": dict(sx=.5, sy=1.4, scale=.6),
        "wide past the frame": dict(sx=6, sy=.8),
        "skew": dict(skx=25, sky=-10, scale=.6),
        "anchor": dict(ax=0, ay=0, rot=30, scale=.5),
        "corners": dict(corners=[[.1, .05], [-.2, .15], [.05, -.1], [-.15, .1]], scale=.7),
        "all of it, mirrored": dict(crop=dict(l=.05, t=.1, r=0, b=.1), sx=1.3, skx=12, ax=.2, ay=.8, corners=[[0, 0], [.1, .1], [0, 0], [0, -.1]], rot=-15, scale=.6, x=8, y=5, flip=True),
    }

    def test_the_export_is_the_picture_the_math_describes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "in.png"
            source = picture(path)
            for name, clip in self.CASES.items():
                with self.subTest(name):
                    out = exported(path, clip, Path(tmp) / "out.png")
                    off = sum(ImageStat.Stat(ImageChops.difference(out, drawn(source, clip))).mean) / 3 / 255
                    self.assertLess(off, .02, "%.2f %% off" % (off * 100))

    def test_pan_and_shake_move_every_clip_by_a_share_of_the_frame(self):
        geometry = import_module("transform_checks.render.geometry")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "in.png"
            source = picture(path)
            keys = dict(scale=1.3, rot=15)
            for effect, at in (("panLeft", .8), ("panDown", .8), ("shake", .3)):
                for look in (dict(), dict(flip=True), dict(rot=25), dict(rot=90, scale=1.6), dict(scale=1.5, x=10, y=-6), dict(sx=1.5), dict(sx=1.5, sy=1.8, ax=.2), dict(skx=20),
                             dict(anim=[dict(t=0, **keys), dict(t=1, **keys)])):
                    with self.subTest(effect=effect, **look):
                        dx, dy = geometry.shake_offset(at) if effect == "shake" else geometry.pan_offset(effect, at, 1)
                        zoom = 1 if effect == "shake" else geometry.PAN_ZOOM
                        there = dict(look, **keys) if "anim" in look else look
                        want = drawn(source, dict(there, scale=there.get("scale", 1) * zoom, x=there.get("x", 0) + dx * 100, y=there.get("y", 0) + dy * 100))
                        got = exported(path, dict(look, effect=effect), Path(tmp) / "out.png", at)
                        off = sum(ImageStat.Stat(ImageChops.difference(got, want)).mean) / 3 / 255
                        self.assertLess(off, .01, "%.2f %% off" % (off * 100))

    def test_a_zoom_with_size_keys_is_not_enlarged_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "in.png"
            source = picture(path)
            keys = [dict(t=0, scale=.6), dict(t=1, scale=.6)]
            for effect, zoom in (("crash", 1.3), ("slow", 1.0175)):
                with self.subTest(effect):
                    got = exported(path, dict(effect=effect, anim=keys), Path(tmp) / "out.png", .5)
                    off = sum(ImageStat.Stat(ImageChops.difference(got, drawn(source, dict(scale=.6 * zoom)))).mean) / 3 / 255
                    self.assertLess(off, .01, "%.2f %% off" % (off * 100))

    def test_animated_clips_turn_and_grow_around_the_anchor(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "in.png"
            source = picture(path)
            still = dict(sx=1.2, ax=0, ay=1, scale=.5)
            out = exported(path, dict(still, anim=[dict(t=0, scale=1.4, rot=30), dict(t=1, scale=1.4, rot=30)]), Path(tmp) / "out.png")
            off = sum(ImageStat.Stat(ImageChops.difference(out, drawn(source, dict(still, scale=.7, rot=30)))).mean) / 3 / 255
            self.assertLess(off, .02)


class Values(unittest.TestCase):
    def patch(self, **patch):
        state = dict(clips=[dict(id="c", mediaId="m", track="V1", start=0, speed=1, **{"in": 0, "out": 1})], lanes=[dict(id="V1", main=True)], media=[dict(id="m", kind="image")])
        return tl.reduce(state, "clip_patch", dict(clip_id="c", patch=patch))["state"]["clips"][0]

    def test_defaults_are_not_stored(self):
        before = self.patch(sx=2)
        after = self.patch(sx=1, sy=1, ax=.5, ay=.5, skx=0, sky=0, crop=dict(l=0, r=0), corners=[[0, 0]] * 4)
        self.assertEqual(before["sx"], 2)
        self.assertFalse(set(after) & {"sx", "sy", "ax", "ay", "skx", "sky", "crop", "corners"})
        self.assertEqual(self.patch(crop=dict(l=.1))["crop"], dict(l=.1, t=0, r=0, b=0))

    def test_what_cannot_be_drawn_is_refused(self):
        for bad in (dict(crop=dict(l=.6, r=.6)), dict(crop=dict(left=.1)), dict(crop=dict(l=-.1)), dict(corners=[[1.5, 0], [0, 0], [0, 0], [0, 0]]),
                    dict(corners=[[0, 0]] * 3), dict(sx=0), dict(skx=90), dict(ax=2)):
            with self.subTest(bad), self.assertRaises(ValueError):
                self.patch(**bad)

    def test_a_title_and_an_unchanged_clip_are_left_alone(self):
        self.assertFalse(shape.changed(dict(mediaId="m")))
        self.assertFalse(shape.changed(dict(mediaId="text:c", kind="image", sx=2)))
        self.assertTrue(shape.changed(dict(mediaId="m", crop=dict(l=.1))))

    def test_a_very_wide_picture_stays_small_enough(self):
        cw, ch, gx, gy = shape.canvas(dict(sx=10, sy=.1, ax=0), 3840, 2160)
        self.assertLessEqual(cw, shape.MAX_AXIS + 6)
        self.assertGreater(gx, 20)
        self.assertEqual(ch, 2164)


class Tools(unittest.TestCase):
    def setUp(self):
        self.clips = [dict(id=i, mediaId="m", scale=.2, x=x, y=0, rot=0) for i, x in (("a", -30), ("b", 0), ("c", 40))] + [dict(id="t", kind="text")]
        self.sent = []

        def batch(steps, **_):
            self.sent = steps
            return dict(ok=True)
        actions = dict(imk_timeline_get=lambda **_: dict(ok=True, item=dict(aspect="16:9", clips=self.clips, media=[dict(id="m", kind="video", w=1920, h=1080)])), imk_timeline_batch=batch)
        self.tools = transform.build(None, None, actions)

    def sent_to(self, key):
        return {s["payload"]["clip_id"]: s["payload"]["patch"][key] for s in self.sent}

    def test_align_and_spread(self):
        align = self.tools["imk_clip_align"]
        self.assertTrue(align(project_id="p", clip_ids=["a", "b"], to="left")["ok"])
        self.assertEqual(self.sent_to("x"), dict(a=-40, b=-40))
        self.assertTrue(align(project_id="p", clip_ids=["a", "b", "c"], to="spread_x")["ok"])
        self.assertEqual(self.sent_to("x"), dict(a=-30, b=5, c=40))
        self.assertFalse(align(project_id="p", clip_ids=["a", "b"], to="spread_x")["ok"])
        self.assertFalse(align(project_id="p", clip_ids=["t"], to="left")["ok"])

    def test_a_moved_anchor_leaves_the_picture_where_it_is(self):
        self.assertTrue(self.tools["imk_clip_transform"](project_id="p", clip_ids=["b"], anchor=[0, 0], width=2)["ok"])
        patch = self.sent[0]["payload"]["patch"]
        clip = dict(self.clips[1], rot=0)
        was = shape.placed(dict(clip, sx=2), 1280, 720, 1280, 720)
        now = shape.placed({**clip, **patch}, 1280, 720, 1280, 720)
        for p, q in zip(was, now):
            self.assertAlmostEqual(p[0], q[0], 1)
            self.assertAlmostEqual(p[1], q[1], 1)

    def test_nothing_to_do_is_an_error(self):
        self.assertFalse(self.tools["imk_clip_transform"](project_id="p", clip_ids=["a"])["ok"])
        self.assertFalse(self.tools["imk_clip_transform"](project_id="p", crop=dict(l=.1))["ok"])


if __name__ == "__main__":
    unittest.main()
