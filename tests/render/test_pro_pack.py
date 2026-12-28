"""Pro pack (Nov 2026) through real FFmpeg: twelve new transitions, three new effects, and keyframed
clip motion (anim) for position, scale, rotation and opacity."""
import importlib
import subprocess
import tempfile
import unittest
from pathlib import Path
from test_effects_blends import EXE, graphmod, W, H
from test_effects_pack import render, COLORS

transitions = importlib.import_module("render_checks.edit.export_transitions")
presets = importlib.import_module("render_checks.edit.presets")
anim = importlib.import_module("render_checks.edit.anim")
effects = importlib.import_module("render_checks.render.effects")
NEW = ("wipeLeft", "wipeUp", "split", "diagonal", "clock", "slideRight", "slideUp", "slideDown",
       "whip", "zoomOut", "spin", "blurDissolve")


def run(argv):
    done = subprocess.run(argv, capture_output=True, timeout=90)
    if done.returncode:
        raise AssertionError(done.stderr.decode(errors="replace")[-2000:])
    return done.stdout


class Lists(unittest.TestCase):
    def test_every_new_name_is_offered_and_exported(self):
        offered = {row[0] for row in presets.TRANS}
        for name in NEW:
            self.assertIn(name, transitions.TRANSITIONS)
            self.assertIn(name, offered)
        for name in ("grain", "blurIn", "punch"):
            self.assertIn(name, effects.SUPPORTED_EFFECTS)
            self.assertIn(name, {row[0] for row in presets.EFFECTS})
        panel = (Path(__file__).resolve().parents[2] / "ui" / "editor" / "model.js").read_text(encoding="utf-8")
        for name in NEW + ("grain", "blurIn", "punch"):
            self.assertIn("'" + name + "'", panel)


class Transitions(unittest.TestCase):
    def test_new_transitions_render_half_way(self):
        with tempfile.TemporaryDirectory() as folder:
            a = Path(folder) / "a.nut"; b = Path(folder) / "b.nut"
            run([EXE, "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=64x48:r=30:d=3,format=rgb24", "-c:v", "rawvideo", str(a)])
            run([EXE, "-v", "error", "-f", "lavfi", "-i", "color=c=blue:s=64x48:r=30:d=3,format=rgb24", "-c:v", "rawvideo", str(b)])
            red = lambda p: p[0] > 200 and p[2] < 60
            blue = lambda p: p[2] > 200 and p[0] < 60
            mixed = lambda p: p[0] > 70 and p[2] > 70
            expect = {
                "wipeLeft": [((60, 24), blue), ((2, 24), red)],
                "wipeUp": [((32, 46), blue), ((32, 2), red)],
                "split": [((32, 24), blue), ((1, 24), red)],
                "diagonal": [((2, 2), blue), ((63, 47), red)],
                "clock": [((52, 24), blue), ((30, 2), red)],
                "slideRight": [((30, 24), blue), ((62, 24), red)],
                "slideUp": [((32, 30), blue), ((32, 2), red)],
                "slideDown": [((32, 10), blue), ((32, 46), red)],
                "whip": [((32, 24), lambda p: p[2] > 150)],
                "zoomOut": [((32, 24), mixed)],
                "spin": [((32, 24), mixed), ((1, 1), red)],
                "blurDissolve": [((32, 24), mixed)],
            }
            for name in NEW:
                with self.subTest(trans=name):
                    clips = [dict(id="c1", mediaId="a", track="v", start=0, **{"in": 0, "out": 1}, speed=1),
                             dict(id="c2", mediaId="b", track="v", start=1, **{"in": 0, "out": 1}, speed=1, trans=name, transDur=1)]
                    request = dict(output=dict(width=64, height=48, fps="30", container="webm"), range=dict(start=0, duration=2),
                                   render_context=dict(colors=COLORS),
                                   media=[dict(id="a", kind="video", w=64, h=48, has_audio=False), dict(id="b", kind="video", w=64, h=48, has_audio=False)],
                                   sequence=dict(lanes=[dict(id="v")], clips=clips))
                    plan = graphmod.compile_graph(request, {"a": str(a), "b": str(b)})
                    graph = plan["filter_complex"].rsplit(";", 1)[0] + ";[aout]anullsink;[mix1]trim=end_frame=60,format=rgb24[vout]"
                    raw = run([EXE, "-v", "error", "-filter_complex_threads", "1", *plan["input_arguments"], "-filter_complex", graph,
                               "-map", "[vout]", "-frames:v", "60", "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"])
                    self.assertEqual(len(raw), 60 * 64 * 48 * 3)

                    def px(x, y, f=45):
                        i = (f * 64 * 48 + y * 64 + x) * 3
                        return tuple(raw[i:i + 3])
                    for (x, y), ok in expect[name]:
                        self.assertTrue(ok(px(x, y)), (name, (x, y), px(x, y)))
                    self.assertTrue(blue(px(32, 24, 59)), (name, "settled", px(32, 24, 59)))


class Effects(unittest.TestCase):
    def frames(self, raw, n):
        size = W * H * 4
        return [raw[i * size:(i + 1) * size] for i in range(n)]

    def test_grain_moves_and_keeps_alpha(self):
        f = self.frames(render("grain", frames=3, grad=True), 3)
        self.assertNotEqual(f[0], f[1])
        self.assertTrue(all(f[0][i] == 255 for i in range(3, len(f[0]), 4)))

    def test_blur_in_sharpens(self):
        raw, wide = render("blurIn", frames=10, grad=True), W + 40   # 20 pixels of room for the blur on each side
        size = wide * (H + 40) * 4
        self.assertEqual(len(raw), 10 * size)

        def edge(frame):
            """The steepest step from one pixel to the next, in from the left and down from the top."""
            at = lambda x, y: raw[frame * size + (y * wide + x) * 4 + 3]
            return max(abs(at(x + 1, 44) - at(x, 44)) for x in range(40)), max(abs(at(52, y + 1) - at(52, y)) for y in range(40))
        steps = [edge(n) for n in (0, 3, 5, 9)]
        for way in (0, 1):
            self.assertEqual(sorted(s[way] for s in steps), [s[way] for s in steps], steps)
            self.assertLess(steps[0][way], 40)
            self.assertEqual(steps[-1][way], 255, "sharp after 0.6 s")

    def test_punch_kicks_every_half_second(self):
        f = self.frames(render("punch", frames=10, grad=True), 10)
        self.assertNotEqual(f[0], f[3])   # 0.0 s: +8 %, 0.3 s: settled
        self.assertEqual(f[0], f[5])      # 0.5 s: the next kick


class Keyframes(unittest.TestCase):
    def render(self, keys, frames=31):
        with tempfile.TemporaryDirectory() as folder:
            bg = Path(folder) / "bg.nut"; square = Path(folder) / "sq.png"
            run([EXE, "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=64x48:r=30:d=2,format=rgb24", "-c:v", "rawvideo", str(bg)])
            run([EXE, "-v", "error", "-f", "lavfi", "-i", "color=c=blue:s=16x16,format=rgba", "-frames:v", "1", str(square)])
            clips = [dict(id="bg", mediaId="g", track="v", start=0, **{"in": 0, "out": 1.1}, speed=1),
                     dict(id="sq", mediaId="s", track="top", start=0, **{"in": 0, "out": 1.1}, speed=1, scale=.25, anim=anim.normalize(keys))]
            request = dict(output=dict(width=64, height=48, fps="30", container="webm"), range=dict(start=0, duration=1.1),
                           render_context=dict(colors=COLORS),
                           media=[dict(id="g", kind="video", w=64, h=48, has_audio=False), dict(id="s", kind="image", w=16, h=16, has_audio=False)],
                           sequence=dict(lanes=[dict(id="top"), dict(id="v")], clips=clips))
            plan = graphmod.compile_graph(request, {"g": str(bg), "s": str(square)})
            graph = plan["filter_complex"].rsplit(";", 1)[0] + ";[aout]anullsink;[mix1]trim=end_frame=" + str(frames) + ",format=rgb24[vout]"
            raw = run([EXE, "-v", "error", "-filter_complex_threads", "1", *plan["input_arguments"], "-filter_complex", graph,
                       "-map", "[vout]", "-frames:v", str(frames), "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"])
        size = 64 * 48 * 3
        out = []
        for f in range(frames):
            fr = raw[f * size:(f + 1) * size]
            pts = [(i // 3 % 64, i // 3 // 64) for i in range(0, size, 3) if fr[i + 2] > 120]
            out.append(dict(n=len(pts), cx=sum(p[0] for p in pts) / len(pts) if pts else None,
                            w=(max(p[0] for p in pts) - min(p[0] for p in pts) + 1) if pts else 0))
        return out

    def test_position_moves_with_the_keys(self):
        r = self.render([dict(t=0, x=-30), dict(t=1, x=30)])
        self.assertAlmostEqual(r[0]["cx"], 32 - 19.2, delta=1.5)
        self.assertAlmostEqual(r[15]["cx"], 32, delta=1.5)
        self.assertAlmostEqual(r[30]["cx"], 32 + 19.2, delta=1.5)

    def test_scale_grows(self):
        r = self.render([dict(t=0, scale=1), dict(t=1, scale=2)])
        self.assertAlmostEqual(r[0]["n"], 12 * 12, delta=30)
        self.assertAlmostEqual(r[30]["n"], 24 * 24, delta=80)

    def test_opacity_fades_in(self):
        r = self.render([dict(t=0, opacity=0), dict(t=1, opacity=1)])
        self.assertEqual(r[0]["n"], 0)
        self.assertGreater(r[30]["n"], 100)

    def test_rotation_turns_about_the_centre(self):
        r = self.render([dict(t=0, rot=0), dict(t=1, rot=45)])
        self.assertAlmostEqual(r[30]["cx"], 32, delta=1.5)
        self.assertGreater(r[30]["w"], r[0]["w"] + 2)  # a turned square is wider


if __name__ == "__main__":
    unittest.main()
