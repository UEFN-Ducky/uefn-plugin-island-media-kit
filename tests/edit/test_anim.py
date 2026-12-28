import sys as _sys, types as _types
from pathlib import Path as _Path
if "imk_runtime" not in _sys.modules:
    _pkg = _types.ModuleType("imk_runtime")
    _pkg.__path__ = [str(_Path(__file__).resolve().parents[2] / "backend")]
    _sys.modules["imk_runtime"] = _pkg
"""Keyframed clip motion: presets, validation, the export expression and the panel's copy agree."""
import json
import math
import re
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from imk_runtime.edit import anim
from imk_runtime.edit import timeline

ROOT = Path(__file__).resolve().parents[2]


def evaluate(expression, clock_value):
    """Evaluate an FFmpeg expression made of if/lt/pow/numbers in Python."""
    py = expression.replace("if(", "_if(").replace("lt(", "_lt(")
    return eval(py, {"_if": lambda a, b, c: b if a else c, "_lt": lambda a, b: a < b, "pow": math.pow, "T": clock_value, "t": clock_value})


class Keys(unittest.TestCase):
    def test_presets_expand_for_the_clip_length(self):
        for name in anim.PRESET_NAMES:
            keys = anim.normalize(name, 4)
            self.assertTrue(keys, name)
            self.assertLessEqual(len(keys), anim.MAX_KEYS)
            self.assertEqual([k["t"] for k in keys], sorted(k["t"] for k in keys))
        self.assertAlmostEqual(anim.normalize("fadeOut", 6)[-1]["t"], 6)

    def test_bad_keys_are_refused(self):
        for bad in ("nope", [dict(t=-1, x=1)], [dict(t=0, colour=1)], [dict(t=0, x="a")], [dict(t=0, x=1, ease="springy")],
                    [dict(t=0, x=float("nan"))], [dict(t=i, x=1) for i in range(anim.MAX_KEYS + 1)], {"t": 0},
                    *[[dict(t=0, x=1, ease="bezier(%s)" % q)] for q in ("0,0,1", "-.1,0,1,1", "0,0,1.2,1", "0,4,1,1", "0,0,1,-3", "a,0,1,1", "nan,0,1,1", "0,inf,1,1")]):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    anim.normalize(bad)
        self.assertEqual(anim.normalize(None), [])
        self.assertEqual(anim.normalize("none"), [])
        self.assertEqual(anim.normalize([dict(t=0, scale=99)])[0]["scale"], 6)  # clamped to range

    def test_values_hold_ease_and_hold(self):
        keys = anim.normalize([dict(t=1, x=10), dict(t=2, x=20, ease="out")])
        self.assertEqual(anim.value(keys, "x", 0), 10)
        self.assertEqual(anim.value(keys, "x", 3), 20)
        self.assertAlmostEqual(anim.value(keys, "x", 1.5), 10 + 10 * (1 - .5 ** 3))
        self.assertEqual(anim.value(keys, "scale", 1.5), 1)  # unkeyed: identity

    def test_export_expression_matches_values(self):
        keys = anim.normalize("spinIn") + [dict(t=1.2, x=0), dict(t=2, x=30, ease="inOut")]
        keys = anim.normalize(keys)
        for prop in ("x", "scale", "rot", "opacity"):
            expr = anim.expression(keys, prop, "T")
            for t in (0, .1, .3, .59, .6, 1, 1.5, 1.99, 2.5):
                with self.subTest(prop=prop, t=t):
                    self.assertAlmostEqual(evaluate(expr, t), anim.value(keys, prop, t), places=6)
        self.assertIsNone(anim.expression(keys, "y", "T"))

    def test_a_bezier_is_the_css_curve(self):
        self.assertEqual(anim.normalize([dict(t=0, x=0), dict(t=1, x=1, ease="bezier(.42, 0,.580004,1)")])[1]["ease"], "bezier(0.42,0,0.58,1)")
        for p in ((.42, 0, .58, 1), (.34, 1.56, .64, 1), (0, 1, 1, 0), (1, 0, 0, 1)):
            keys = [dict(t=0, x=0), dict(t=1, x=100, ease="bezier(%g,%g,%g,%g)" % p)]
            # On the curve itself where two pieces meet; in between only checked for curves that never go
            # straight up (there a tiny step in time is a big one in value).
            steep = (p[0], p[1]) == (0, 1) or (p[0], p[2]) == (1, 0)
            for i in range(1, anim.PIECES * 5):
                u = i / (anim.PIECES * 5)
                a, b, c = 3 * (1 - u) ** 2 * u, 3 * (1 - u) * u * u, u ** 3
                if i % 5 == 0 and i != anim.PIECES * 5 // 2:
                    self.assertAlmostEqual(anim.value(keys, "x", a * p[0] + b * p[2] + c), 100 * (a * p[1] + b * p[3] + c), places=6)
                elif not steep:
                    self.assertAlmostEqual(anim.value(keys, "x", a * p[0] + b * p[2] + c), 100 * (a * p[1] + b * p[3] + c), delta=.7)
        # It never leaves what the value may be, and the export makes room for how far it goes.
        self.assertEqual(max(anim.value([dict(t=0, opacity=0), dict(t=1, opacity=1, ease="bezier(0,3,1,3)")], "opacity", i / 50) for i in range(51)), 1)
        far = [dict(t=0, scale=1), dict(t=1, scale=2, ease="bezier(0,3,1,3)")]
        self.assertGreaterEqual(anim.bounds(far)["scale"], max(anim.value(far, "scale", i / 200) for i in range(201)))
        self.assertAlmostEqual(anim.bounds([dict(t=0, scale=1), dict(t=1, scale=2)])["scale"], 2.24)

    def test_ffmpeg_works_out_the_same_values(self):
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            self.skipTest("ffmpeg is not installed")
        eases = ["linear", "in", "out", "inOut", "back", "bezier(0.42,0,0.58,1)", "bezier(0.34,1.56,0.64,1)", "bezier(1,0,0,1)"]
        many = [dict(t=round(i * .02, 4), scale=1 + (i * 7 % 11) / 10, rot=i * 13 % 90, ease=eases[i % len(eases)]) for i in range(anim.MAX_KEYS)]
        few = [dict(t=.5, scale=1), dict(t=2.5, scale=1.2, ease="in"), dict(t=2.5, scale=.5), dict(t=4, scale=2, ease="bezier(0.2,-1,0.4,2)")]
        for keys in (anim.normalize(many), anim.normalize(few)):
            for prop in ("scale", "rot") if len(keys) > 9 else ("scale",):
                with self.subTest(keys=len(keys), prop=prop), tempfile.TemporaryDirectory() as folder:
                    graph = Path(folder) / "graph.txt"
                    graph.write_text("aevalsrc=exprs='%s':s=300:d=11[a]" % anim.expression(keys, prop, "(t+0)"), encoding="utf-8")
                    done = subprocess.run([ffmpeg, "-v", "error", "-/filter_complex", str(graph), "-map", "[a]", "-f", "f64le", "pipe:1"], capture_output=True, timeout=120)
                    self.assertEqual(done.returncode, 0, done.stderr[-400:])
                    got = struct.unpack("<%dd" % (len(done.stdout) // 8), done.stdout)
                    self.assertEqual(len(got), 3300)
                    # Exactly on a key both sides are right; rounding decides which one it is.
                    times = {k["t"] for k in keys}
                    for i, v in enumerate(got):
                        if min(abs(i / 300 - t) for t in times) > 1e-6:
                            self.assertAlmostEqual(v, anim.value(keys, prop, i / 300), delta=1e-6)

    def test_a_rendered_clip_follows_the_curve(self):
        if not shutil.which("ffmpeg"):
            self.skipTest("ffmpeg is not installed")
        _sys.path.insert(0, str(ROOT / "tests" / "render"))
        try:
            import test_pro_pack as pack
        finally:
            _sys.path.pop(0)
        keys = [dict(t=0, x=-30), dict(t=1, x=10, ease="bezier(0.3,1.8,0.6,1)")] + [dict(t=round(i / 44, 4), scale=1 + abs(i % 22 - 11) / 11) for i in range(45)]
        self.assertGreater(len(anim.normalize(keys)), 32)
        frames = pack.Keyframes("test_position_moves_with_the_keys").render(keys)
        self.assertGreater(max(f["cx"] for f in frames), 32 + 64 * .1 + 2, "the curve goes past its last key")
        for i, frame in enumerate(frames):  # a 12 px square on 64 x 48
            self.assertAlmostEqual(frame["cx"], 31.5 + .64 * anim.value(keys, "x", i / 30), delta=1.5, msg="x in frame %d" % i)
            self.assertAlmostEqual(frame["w"], 12 * anim.value(keys, "scale", i / 30), delta=2.5, msg="size in frame %d" % i)

    def test_clip_patch_takes_a_preset_or_keys(self):
        state = dict(clips=[dict(id="c", mediaId="m", track="V1", start=0, **{"in": 0, "out": 5}, speed=1)],
                     lanes=[dict(id="V1", main=True)], media=[dict(id="m", kind="image", duration=5)])
        timeline.clip_patch(state, "c", {"anim": "fadeOut"})
        self.assertEqual(state["clips"][0]["anim"][-1]["t"], 5)
        timeline.clip_patch(state, "c", {"anim": [dict(t=0, y=-30), dict(t=.5, y=0, ease="back")]})
        self.assertEqual(state["clips"][0]["anim"][1], dict(t=.5, y=0, ease="back"))
        timeline.clip_patch(state, "c", {"anim": []})
        self.assertEqual(state["clips"][0]["anim"], [])
        with self.assertRaises(ValueError):
            timeline.clip_patch(state, "c", {"anim": "teleport"})

    def test_panel_draws_the_same_bezier(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        keys = anim.normalize([dict(t=0, x=-20, opacity=0), dict(t=1.3, x=40, opacity=1, ease="bezier(0.34,1.56,0.64,1)"), dict(t=2, x=0, ease="bezier(1,0,0,1)"),
                               dict(t=3, x=140, ease="bezier(0,3,1,3)"), dict(t=3.5, x=0, ease="back")])
        script = ("const vm=require('vm'),fs=require('fs');const w={};vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'),{window:w});"
                  "const k=JSON.parse(process.argv[2]),out=[];for(let i=0;i<=400;i++)out.push(['x','opacity'].map(p=>w.IMKAnim.value(k,p,i/100)));"
                  "process.stdout.write(JSON.stringify({out,max:w.IMKAnim.MAX_KEYS,bad:['bezier(0,4,1,1)','bezier(2,0,1,1)','in'].map(w.IMKAnim.bezier)}))")
        done = subprocess.run([node, "-e", script, str(ROOT / "ui" / "anim.js"), json.dumps(keys)], capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        js = json.loads(done.stdout)
        self.assertEqual((js["max"], js["bad"]), (anim.MAX_KEYS, [None] * 3))
        for i, row in enumerate(js["out"]):
            for prop, v in zip(("x", "opacity"), row):
                self.assertAlmostEqual(v, anim.value(keys, prop, i / 100), places=9)

    def test_panel_copy_matches_the_backend(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        probe = [dict(name=n, length=L) for n in anim.PRESET_NAMES for L in (1, 4.2)]
        script = ("const vm=require('vm'),fs=require('fs');const w={};vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'),{window:w});"
                  "const q=JSON.parse(process.argv[2]);const out=q.map(p=>{const k=w.IMKAnim.preset(p.name,p.length);"
                  "return {keys:k,values:[0,.2,.5,1,2,3.9].map(t=>['x','y','scale','rot','opacity'].map(pr=>w.IMKAnim.value(k,pr,t)))}});"
                  "process.stdout.write(JSON.stringify(out))")
        done = subprocess.run([node, "-e", script, str(ROOT / "ui" / "anim.js"), json.dumps(probe)], capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        for p, js in zip(probe, json.loads(done.stdout)):
            keys = anim.normalize(p["name"], p["length"])
            with self.subTest(preset=p["name"], length=p["length"]):
                self.assertEqual(len(js["keys"]), len(keys))
                for t, row in zip((0, .2, .5, 1, 2, 3.9), js["values"]):
                    for prop, v in zip(("x", "y", "scale", "rot", "opacity"), row):
                        self.assertAlmostEqual(v, anim.value(keys, prop, t), places=3)


if __name__ == "__main__":
    unittest.main()
