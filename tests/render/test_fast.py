"""The native effects draw the same picture as the per-pixel ones in effects.py, on every frame."""
import importlib
import math
import subprocess
import unittest
import numpy as np
from test_effects_blends import EXE, effects, graphmod, n

fast = importlib.import_module("render_checks.render.fast")
geometry = importlib.import_module("render_checks.render.geometry")
W, H, FPS, FRAMES = 320, 180, 30, 36
# Moving detail, a see-through corner and a soft edge.
SOURCE = "testsrc2=s=320x180:r=30:d=2,format=gbrap,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='255*min(1,max(0,(X+Y-60)/40))'"


def draw(graph, w=W, h=H):
    raw = subprocess.run([EXE, "-v", "error", "-filter_complex_threads", "8", "-filter_complex", ";".join([SOURCE + "[src]", *graph]),
        "-map", "[out]", "-frames:v", str(FRAMES), "-f", "rawvideo", "-pix_fmt", "rgba", "pipe:1"], capture_output=True, timeout=120)
    if raw.returncode:
        raise AssertionError(raw.stderr.decode(errors="replace")[:2000])
    picture = np.frombuffer(raw.stdout, np.uint8).reshape(-1, h, w, 4).astype(float)
    picture[..., :3] *= picture[..., 3:] / 255  # colour under a transparent pixel is never seen
    return picture


class SamePicture(unittest.TestCase):
    def same(self, old, new, w=W, h=H, limit=.01):
        a, b = draw(old, w, h), draw(new, w, h)
        self.assertEqual(a.shape, b.shape)
        worst = np.abs(a - b).mean(axis=(1, 2, 3)).max() / 255
        self.assertLess(worst, limit)

    def test_tones(self):
        for effect, w, h in (("shift", W, H), ("blur", W + 40, H + 40)):
            with self.subTest(effect=effect):
                self.same(["[src]" + ",".join(effects.effect_filters(effect, .4, n)) + "[out]"],
                          ["[src]" + ",".join(fast.filters(effect, .4, n, W, H, "t")) + "[out]"], w, h)

    def test_brightness_over_time(self):
        for effect in ("pulse", "strobe"):
            with self.subTest(effect=effect):
                old = []
                effects.gain_graph(old, "src", "out", "g", effect, .1, n, W, H, str(FPS), 2)
                self.same(old, ["[src]" + fast.gain(effect, .1, n, "g") + "[out]"])

    def test_whole_frame_effects(self):
        for effect in ("glow", "chroma", "glitch"):
            with self.subTest(effect=effect):
                old, new = [], []
                effects.effect_graph(old, "src", "out", "fx", effect, .4, n)
                self.assertTrue(fast.post(new, "src", "out", "fx", effect, .4, n, W, H))
                self.assertNotIn("geq", "".join(new))
                self.same(old, new)

    def test_opacity_keys(self):
        k = "if(lt(T,0.5),pow(T/0.5,3),1-0.4*(T-0.5))"
        self.same(["[src]geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='alpha(X,Y)*clip(" + k + ",0,1)'[out]"],
                  ["[src]" + fast.fade("f", k) + "[out]"])

    def test_mirror(self):
        x = "if(lt(X,W/2),X,W-1-X)"
        for w in (320, 319):
            old = "[src]crop=" + str(w) + ":180:0:0:exact=1,geq=r='r(" + x + ",Y)':g='g(" + x + ",Y)':b='b(" + x + ",Y)':a='alpha(" + x + ",Y)'[out]"
            new = "[src]crop=" + str(w) + ":180:0:0:exact=1," + geometry.zoom_filter("mirror", 0, 1, n, size=(w, 180), prefix="0") + "[out]"
            self.same([old], [new], w, limit=1e-9)

    def test_rotation_lands_where_the_formula_puts_it(self):
        w, h = 400, 300
        for degrees, x, y in ((17, 0, 0), (-90, 12.5, -30.25), (45, 90.4, 60), (180, 0, 0)):
            with self.subTest(degrees=degrees, x=x):
                co, si = n(math.cos(math.radians(degrees))), n(math.sin(math.radians(degrees)))
                dx, dy = "(X+0.5-" + n(w / 2 + x) + ")", "(Y+0.5-" + n(h / 2 + y) + ")"
                sx = "(" + co + "*" + dx + "+" + si + "*" + dy + "+" + n(W / 2 - .5) + ")"
                sy = "(-(" + si + ")*" + dx + "+" + co + "*" + dy + "+" + n(H / 2 - .5) + ")"
                inside = "gte(" + sx + ",-0.5)*lt(" + sx + "," + n(W - .5) + ")*gte(" + sy + ",-0.5)*lt(" + sy + "," + n(H - .5) + ")"
                at = "(" + sx + "," + sy + ")"
                old = "[src]pad=400:300:0:0:color=black@0,geq=r='r" + at + "':g='g" + at + "':b='b" + at + "':a='alpha" + at + "*" + inside + "':interpolation=bilinear[out]"
                turn, ox, oy = fast.turned(W, H, degrees, x, y, w, h)
                new = ["color=c=black@0:s=400x300:r=30:d=2,format=gbrap[blank]", "[src]" + turn + "[turned]",
                       "[blank][turned]overlay=x='(W-w)/2+" + n(ox) + "':y='(H-h)/2+" + n(oy) + "':format=auto[out]"]
                self.same([old], new, w, h, limit=.012)

    def test_a_turned_layer_draws_no_more_than_the_frame_shows(self):
        turn, _, _ = fast.turned(3000, 2000, 30, 0, 0, 1920, 1080)
        self.assertIn(":ow=1922:oh=1082", turn)


class WholeTimeline(unittest.TestCase):
    def test_picture_and_sound_can_be_made_apart(self):
        request = dict(output=dict(width=320, height=180, fps="30", container="mp4"), range=dict(start=0, duration=2),
            media=[dict(id="m", kind="video", w=320, h=180, has_audio=True), dict(id="v", kind="audio", has_audio=True)],
            sequence=dict(lanes=[dict(id="v"), dict(id="a")], clips=[dict(id="c", mediaId="m", track="v", start=0, speed=1, **{"in": 0, "out": 2}),
                dict(id="n", mediaId="v", track="a", start=0, speed=1, **{"in": 0, "out": 2}), dict(id="q", mediaId="v", track="a", start=0, muted=True, **{"in": 0, "out": 2})]))
        paths = dict(m="x.mp4", v="voice.wav")
        picture = graphmod.compile_graph(request, paths, sound=False)
        self.assertNotIn("[aout]", picture["filter_complex"])
        self.assertNotIn("voice.wav", picture["input_arguments"])
        sound = graphmod.compile_sound(request, paths)
        self.assertTrue(sound["filter_complex"].endswith("[aout]"))
        self.assertEqual((sound["inputs"], sound["sample_count"], sound["frame_count"]), (2, 96000, 60))

    def test_no_per_pixel_expression_on_a_full_frame(self):
        colors = {"bg": [10, 10, 12, 1], "fg-inverse": [255, 255, 255, 1], "amber": [255, 176, 0, 1]}
        for effect in effects.SUPPORTED_EFFECTS:
            for extra in (dict(rot=12), dict(anim=[dict(t=0, opacity=0, rot=0), dict(t=1, opacity=1, rot=20)])):
                with self.subTest(effect=effect, extra=list(extra)):
                    clip = dict(id="c", mediaId="m", track="v", start=0, speed=1, effect=effect, **{"in": 0, "out": 2}, **extra)
                    request = dict(output=dict(width=320, height=180, fps="30", container="mp4"), range=dict(start=0, duration=1),
                        render_context=dict(colors=colors), media=[dict(id="m", kind="video", w=320, h=180, has_audio=False)],
                        sequence=dict(lanes=[dict(id="v")], clips=[clip]))
                    graph = graphmod.compile_graph(request, {"m": "x.mp4"})["filter_complex"]
                    for stage in graph.split(";"):
                        if "geq=" in stage:
                            self.assertTrue(stage.startswith("color="), stage[:200])
                    graph = graph.replace("[0:v:0]", "testsrc2=s=320x180:r=30:d=3,", 1) + ";[aout]anullsink"
                    done = subprocess.run([EXE, "-v", "error", "-filter_complex", graph, "-map", "[vout]", "-f", "null", "-"], capture_output=True, timeout=60)
                    self.assertEqual(done.returncode, 0, done.stderr.decode(errors="replace")[:1000])


if __name__ == "__main__":
    unittest.main(verbosity=2)
