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
import subprocess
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
                    [dict(t=0, x=float("nan"))], [dict(t=i, x=1) for i in range(40)], {"t": 0}):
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
