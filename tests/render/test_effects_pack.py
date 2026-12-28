"""Effects pack (pans, shake, strobe, letterbox, mirror, pixelate, glow) and the iris, wipe-down and push transitions, run through real FFmpeg."""
import importlib
import subprocess
import tempfile
import unittest
from pathlib import Path
from test_effects_blends import EXE, execute, source, pixel, n, effects, graphmod, W, H

geometry = importlib.import_module("render_checks.render.geometry")
theme = importlib.import_module("render_checks.render.theme")
transitions = importlib.import_module("render_checks.edit.export_transitions")
COLORS = dict(bg=[10, 10, 12, 1], **{"fg-inverse": [255, 255, 255, 1]}, amber=[255, 176, 0, 1], blue=[60, 140, 255, 1], green=[60, 200, 120, 1], red=[230, 70, 70, 1], **{"border-light": [60, 60, 70, 1]})


def render(effect, local=0, frames=1, length=2.0, grad=False, **clip):
    src = ("nullsrc=s=64x48:r=10:d=1,format=rgba,geq=r='X*4':g='Y*5':b='128':a='255'" if grad else source())
    graph = ["[0:v]" + effects.brightness_filter(1, effect, local, n) + "[pre]"]
    effects.gain_graph(graph, "pre", "gained", "g", effect, local, n, W, H, "10", 1)
    stages = [effects.contrast_filter(1, n)]
    stages += effects.effect_filters(effect, local, n)
    bound = geometry.zoom_bound(effect, length)
    # The graph hands zoompan the bound-scaled layer; its output is the base size again.
    zoom = geometry.zoom_filter(effect, local, bound, n, length=length, size=(round(W * bound), round(H * bound)), fps="10")
    if zoom:
        stages += ["scale=%d:%d:flags=bilinear" % (round(W * bound), round(H * bound))] * (bound != 1) + [zoom]
    graph.append("[gained]" + ",".join(stages) + "[src]")
    theme.theme_graph(graph, "src", "graded", "th", dict(effect=effect, **clip), local, COLORS, n, W, H, "10", 1)
    effects.effect_graph(graph, "graded", "out", "fx", effect, local, n)
    return execute(graph, ["-f", "lavfi", "-i", src], frames)


class EffectsPack(unittest.TestCase):
    def test_every_new_effect_is_registered_and_renders(self):
        for effect in ("panLeft", "panRight", "panUp", "panDown", "shake", "strobe", "letterbox", "mirror", "pixelate", "glow"):
            with self.subTest(effect=effect):
                self.assertIn(effect, effects.SUPPORTED_EFFECTS)
                raw = render(effect, grad=True)
                self.assertEqual(len(raw), W * H * 4)

    def test_letterbox_bars_use_the_background_colour(self):
        raw = render("letterbox")
        self.assertEqual(pixel(raw, 32, 1)[:3], (10, 10, 12))
        self.assertEqual(pixel(raw, 32, H - 2)[:3], (10, 10, 12))
        self.assertEqual(pixel(raw, 32, 24)[:3], (105, 130, 155))

    def test_warm_tints_amber_and_cold_tints_blue(self):
        for temp, tint in ((50, COLORS["amber"]), (-50, COLORS["blue"])):
            got = pixel(render("none", temp=temp), 32, 24)
            for value, base, colour in zip(got, (105, 130, 155), tint):
                self.assertAlmostEqual(value, base * .8 + colour * .2, delta=2)

    def test_mirror_reflects_the_left_half(self):
        raw = render("mirror", grad=True)
        self.assertEqual(pixel(raw, 3, 10), pixel(raw, W - 4, 10))
        self.assertNotEqual(pixel(raw, 3, 10), pixel(raw, 20, 10))

    def test_strobe_alternates_brightness(self):
        bright = render("strobe", local=0.0)
        dark = render("strobe", local=0.07)
        self.assertGreater(pixel(bright)[0], pixel(dark)[0])
        self.assertEqual(pixel(dark)[:3], (105, 130, 155))

    def test_pan_moves_content_across_the_clip(self):
        start = render("panLeft", local=0.0, grad=True)
        end = render("panLeft", local=2.0, grad=True)
        self.assertNotEqual(pixel(start, 32, 24), pixel(end, 32, 24))
        self.assertEqual(geometry.pan_offset("panLeft", 0, 2.0), (0.04, 0.0))
        self.assertEqual(geometry.pan_offset("panLeft", 2.0, 2.0), (-0.04, 0.0))
        self.assertEqual(geometry.pan_offset("panDown", 1.0, 2.0), (0.0, 0.0))

    def test_shake_offsets_are_deterministic_and_bounded(self):
        a, b = geometry.shake_offset(0.1), geometry.shake_offset(0.1)
        self.assertEqual(a, b)
        self.assertTrue(all(abs(v) <= geometry.SHAKE_AMPLITUDE for v in a))
        self.assertNotEqual(geometry.shake_offset(0.1), geometry.shake_offset(0.2))


class TransitionsPack(unittest.TestCase):
    def test_descriptor_fields(self):
        iris = transitions.transition(dict(trans="iris", transDur=1), .5, 1280, 720)
        self.assertAlmostEqual(iris["clip_radius"], iris["ease"] * (1280 ** 2 + 720 ** 2) ** .5 / 2)
        down = transitions.transition(dict(trans="wipeDown", transDur=1), .5, 1280, 720)
        self.assertEqual(down["clip_rect"][3], 720 * down["ease"])
        push = transitions.transition(dict(trans="push", transDur=1), .5, 1280, 720)
        self.assertAlmostEqual(push["translate_x"], (1 - push["ease"]) * 1280)
        self.assertAlmostEqual(push["previous_translate_x"], -push["ease"] * 1280)

    def test_iris_wipe_down_and_push_render_through_the_graph(self):
        with tempfile.TemporaryDirectory() as folder:
            a = Path(folder) / "a.nut"; b = Path(folder) / "b.nut"
            subprocess.run([EXE, "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=64x48:r=30:d=3,format=rgb24", "-c:v", "rawvideo", str(a)], check=True)
            subprocess.run([EXE, "-v", "error", "-f", "lavfi", "-i", "color=c=blue:s=64x48:r=30:d=3,format=rgb24", "-c:v", "rawvideo", str(b)], check=True)
            for name in ("iris", "wipeDown", "push", "wipe", "slide", "zoom", "pixelate"):
                with self.subTest(trans=name):
                    clips = [dict(id="c1", mediaId="a", track="v", start=0, **{"in": 0, "out": 1}, speed=1),
                             dict(id="c2", mediaId="b", track="v", start=1, **{"in": 0, "out": 1}, speed=1, trans=name, transDur=1)]
                    request = dict(output=dict(width=64, height=48, fps="30", container="webm"),
                        range=dict(start=0, duration=2), render_context=dict(colors=COLORS),
                        media=[dict(id="a", kind="video", w=64, h=48, has_audio=False), dict(id="b", kind="video", w=64, h=48, has_audio=False)],
                        sequence=dict(lanes=[dict(id="v")], clips=clips))
                    plan = graphmod.compile_graph(request, {"a": str(a), "b": str(b)})
                    graph = plan["filter_complex"].rsplit(";", 1)[0] + ";[aout]anullsink;[mix1]trim=end_frame=60,format=rgb24[vout]"
                    raw = subprocess.run([EXE, "-v", "error", "-filter_complex_threads", "1", *plan["input_arguments"],
                        "-filter_complex", graph, "-map", "[vout]", "-frames:v", "60", "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"],
                        capture_output=True, check=True).stdout
                    self.assertEqual(len(raw), 60 * 64 * 48 * 3)
                    def px(frame, x, y):
                        i = (frame * 64 * 48 + y * 64 + x) * 3
                        return tuple(raw[i:i + 3])
                    # Frame 45 is half way through the second (transition) second.
                    mid = 45
                    if name == "iris":
                        self.assertEqual(px(mid, 32, 24)[2], 255)   # centre already blue
                        self.assertEqual(px(mid, 1, 1)[0], 255)     # corner still red
                    elif name == "wipeDown":
                        self.assertEqual(px(mid, 32, 2)[2], 255)    # top blue
                        self.assertEqual(px(mid, 32, 46)[0], 255)   # bottom red
                    elif name == "push":
                        self.assertEqual(px(mid, 62, 24)[2], 255)   # right edge: incoming blue
                        self.assertEqual(px(mid, 1, 24)[0], 255)    # left edge: pushed-out red still visible
                    elif name == "wipe":
                        self.assertEqual(px(mid, 2, 24)[2], 255)    # left blue
                        self.assertEqual(px(mid, 62, 24)[0], 255)   # right still red
                    elif name == "slide":
                        self.assertEqual(px(mid, 62, 24)[2], 255)   # incoming slid in from the right
                        self.assertEqual(px(mid, 1, 24)[0], 255)    # held red on the left
                    elif name == "pixelate":
                        # Pixel dissolve: half way the blocks show a red/blue mix everywhere.
                        self.assertGreater(px(mid, 32, 24)[2], 90)
                        self.assertGreater(px(mid, 32, 24)[0], 60)
                        self.assertGreater(px(mid, 1, 1)[2], 90)
                    else:
                        # zoom: the incoming layer is scaled about the centre and also dissolves in,
                        # so the centre is a blue/red mix and the corner is still the held red.
                        self.assertGreater(px(mid, 32, 24)[2], 90)
                        self.assertGreater(px(mid, 32, 24)[0], 90)
                        self.assertGreaterEqual(px(mid, 1, 1)[0], 250)  # bicubic edge bleed of the scaled layer
                    if name == "pixelate":
                        self.assertGreaterEqual(px(59, 32, 24)[2], 240)
                        continue
                    # The zoom's last window frame is still resampled (z = 1 through bicubic).
                    self.assertGreaterEqual(px(59, 32, 24)[2], 240 if name == "zoom" else 255)


if __name__ == "__main__":
    unittest.main()


class OutroPack(unittest.TestCase):
    def test_outros_fade_the_last_seconds(self):
        with tempfile.TemporaryDirectory() as folder:
            a = Path(folder) / "a.nut"
            subprocess.run([EXE, "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=64x48:r=30:d=3,format=rgb24", "-c:v", "rawvideo", str(a)], check=True)
            for outro in ("dipBlack", "dipWhite", "cross", "pixelate"):
                with self.subTest(outro=outro):
                    clips = [dict(id="c1", mediaId="a", track="v", start=0, **{"in": 0, "out": 2}, speed=1, transOut=outro, transOutDur=1)]
                    request = dict(output=dict(width=64, height=48, fps="30", container="webm"),
                        range=dict(start=0, duration=2), render_context=dict(colors=COLORS),
                        media=[dict(id="a", kind="video", w=64, h=48, has_audio=False)],
                        sequence=dict(lanes=[dict(id="v")], clips=clips))
                    plan = graphmod.compile_graph(request, {"a": str(a)})
                    graph = plan["filter_complex"].rsplit(";", 1)[0] + ";[aout]anullsink;[mix0]trim=end_frame=60,format=rgb24[vout]"
                    raw = subprocess.run([EXE, "-v", "error", "-filter_complex_threads", "1", *plan["input_arguments"],
                        "-filter_complex", graph, "-map", "[vout]", "-frames:v", "60", "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"],
                        capture_output=True, check=True).stdout
                    def px(frame, x=32, y=24):
                        i = (frame * 64 * 48 + y * 64 + x) * 3
                        return tuple(raw[i:i + 3])
                    self.assertEqual(px(15)[0], 255)                 # before the outro: untouched red
                    if outro == "dipWhite":
                        self.assertGreater(px(58)[1], 200)           # nearly white at the end
                    else:
                        self.assertLess(px(58)[0], 60)               # nearly the background at the end
                    self.assertTrue(40 < px(45)[0] < 250 or outro == "dipWhite")  # half way: a blend
