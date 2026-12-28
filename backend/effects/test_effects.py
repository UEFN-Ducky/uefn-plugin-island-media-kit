"""Effects: the settings list, what a stack stores, presets, and every effect in the preview against the export.

Run:   py -3 -m unittest discover -s backend/effects -p test_effects.py
After changing the list in ui/effects-draw.js:   py -3 backend/effects/test_effects.py --write
"""
import base64
from copy import deepcopy
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tests" / "render")]
from test_effects_blends import EXE  # noqa: E402  Ducky's own ffmpeg; also sets up render_checks, the plugin's backend
from test_effects_pack import COLORS  # noqa: E402

CATALOG = ROOT / "backend/effects/catalog.py"
DUMP = """const fs=require('fs'),window={};new Function('window','document',fs.readFileSync(process.argv[1],'utf8'))(window,{});
const F=window.IMKFx;process.stdout.write(JSON.stringify({groups:F.GROUPS,font:F.FONT,stacks:F.RECIPES,effects:F.LIST.map(({id,label,group,find,seeded,params})=>({id,label,group,find,...(seeded?{seeded}:{}),params:params.map(({off,...p})=>p)}))}))"""


def panel_list():
    done = subprocess.run(["node", "-e", DUMP, str(ROOT / "ui/effects-draw.js")], capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if done.returncode:
        raise AssertionError(done.stderr.decode(errors="replace")[-1500:])
    return json.loads(done.stdout.decode("utf-8"))


def catalog_text():
    found = panel_list()
    rows, stacks = (",\n".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) for row in found[key]) for key in ("effects", "stacks"))
    return ('"""Written from ui/effects-draw.js by test_effects.py --write; do not edit."""\nimport json\n\nGROUPS = json.loads(%r)\nFONT = json.loads(%r)\nEFFECTS = json.loads(r\'\'\'[\n%s\n]\'\'\')\nSTACKS = json.loads(r\'\'\'[\n%s\n]\'\'\')\n'
            % (json.dumps(found["groups"]), json.dumps(found["font"], separators=(",", ":")), rows, stacks))


if "--write" in sys.argv:
    CATALOG.write_text(catalog_text(), encoding="utf-8", newline="\n")
    print("wrote", CATALOG.name)
    raise SystemExit

import importlib  # noqa: E402

effects = importlib.import_module("render_checks.effects")
stack = importlib.import_module("render_checks.effects.stack")
registry = importlib.import_module("render_checks.effects.registry")
export = importlib.import_module("render_checks.effects.export")
fields = importlib.import_module("render_checks.edit.fields")
presets = importlib.import_module("render_checks.edit.presets")
graphmod = importlib.import_module("render_checks.render.graph")
W, H, FPS = 640, 360, 30


class Data:
    def __init__(self):
        self.docs, self.read_only = {}, False

    def get(self, key):
        return deepcopy(self.docs.get(key))

    def put(self, key, value):
        self.docs[key] = deepcopy(value)

    def delete(self, key):
        self.docs.pop(key, None)

    def items(self, prefix=""):
        return {k: deepcopy(v) for k, v in self.docs.items() if k.startswith(prefix)}

    def scope(self):
        return dict(readOnly=self.read_only)


class Listing(unittest.TestCase):
    def test_the_backend_list_is_the_panels(self):
        self.assertEqual(CATALOG.read_text(encoding="utf-8"), catalog_text(), "run: py -3 backend/effects/test_effects.py --write")

    def test_every_effect_can_be_exported(self):
        self.assertEqual(set(registry.BY) - set(export.DRAW), set())

    def test_agents_read_settings_with_limits(self):
        call = effects.build(SimpleNamespace(data=Data()), None, {})
        row = call["imk_effect_list"]("quake")["effects"][0]
        self.assertEqual((row["id"], row["seeded"]), ("shake", True))
        self.assertEqual(row["settings"][0], dict(key="amount", label="Amount", default=.6, unit="%", min=0, max=50, usual=[0, 5], keyframes=True, percent_of="frame width"))
        self.assertEqual({r["group"] for r in call["imk_effect_list"](group="light")["effects"]}, {"light"})

    def test_ready_made_stacks_are_valid_and_found(self):
        for row in registry.STACKS:
            self.assertEqual(stack.check(row["fx"]), row["fx"], row["id"])
        call = effects.build(SimpleNamespace(data=Data()), None, {})
        self.assertEqual([s["name"] for s in call["imk_effect_list"]("cinema")["stacks"]], ["Teal and orange"])

    def test_every_older_effect_has_an_entry(self):
        for name in (row[0] for row in presets.EFFECTS if row[0] != "none"):
            stack.check([registry.from_old(name)])


class Stacks(unittest.TestCase):
    def test_only_what_differs_is_stored(self):
        clip = fields.apply("clip", dict(id="a"), dict(fx=[dict(id="glow", on=True, mix=.4, seed=1, start=0, end=None, anim=[], params=dict(threshold=.75, radius=3))]))
        self.assertEqual(clip["fx"], [dict(id="glow", mix=.4, params=dict(radius=3))])
        self.assertNotIn("fx", fields.apply("clip", clip, dict(fx=[])))

    def test_wrong_values_are_named(self):
        for entry, says in ((dict(id="nope"), "Unknown effect"), (dict(id="glow", script="x"), "Unknown effect field"), (dict(id="glow", params=dict(size=1)), "has no setting size"), (dict(id="shake", params=dict(amount=900)), "goes from 0 to 50"),
                            (dict(id="pan", params=dict(way="round")), "is one of left"), (dict(id="grain", anim=[dict(t=0, size=1)]), "takes no keyframes"), (dict(id="glow", mix=2), "mix goes from 0 to 1"), (dict(id="glow", on=1), "true or false")):
            with self.assertRaisesRegex(ValueError, says):
                stack.check([entry])

    def test_values_follow_the_keys(self):
        entry = dict(id="blur", params=dict(radius=9), anim=[dict(t=0, radius=0), dict(t=2, radius=4), dict(t=3, mix=0)], mix=.5)
        self.assertEqual([stack.values(entry, p)["radius"] for p in (-1, 1, 5)], [0, 2, 4])
        self.assertEqual((stack.mix_at(entry, 1), stack.span(dict(start=3, end=9), 5)), (0, (3, 5)))

    def test_track_stays_close_in_few_pieces(self):
        zoom = [1 + .001 * i + (i > 40) * .3 for i in range(100)]
        text = export.track(zoom, "n")
        run = eval("lambda n: " + text.replace("if(", "IF("), {"IF": lambda a, b, c: b if a else c, "lt": lambda a, b: a < b})
        self.assertLess(max(abs(run(i) - v) for i, v in enumerate(zoom)), .0041)
        self.assertLess(text.count("if("), 4)


class Saved(unittest.TestCase):
    def setUp(self):
        self.data = Data()
        self.call = effects.build(SimpleNamespace(data=self.data), None, {})

    def test_a_preset_is_kept_replaced_by_name_and_deleted(self):
        impact = [dict(id="shake", params=dict(amount=2)), dict(id="flash", mix=.5)]
        self.assertEqual(self.call["imk_effect_preset_save"](" Impact ", impact)["presets"], [dict(name="Impact", fx=impact)])
        self.call["imk_effect_preset_save"]("Dream", [dict(id="glow")])
        rows = self.call["imk_effect_preset_save"]("impact", impact[:1])["presets"]
        self.assertEqual([(r["name"], len(r["fx"])) for r in rows], [("Dream", 1), ("impact", 1)])
        self.assertEqual([r["name"] for r in self.call["imk_effect_preset_delete"]("IMPACT")["presets"]], ["Dream"])
        self.assertFalse(self.call["imk_effect_preset_delete"]("Impact")["ok"])

    def test_what_is_not_a_stack_is_refused(self):
        save = self.call["imk_effect_preset_save"]
        for name, fx in (("", [dict(id="glow")]), ("A", []), ("A", None), ("A", [dict(on=True)]), ("A", [dict(id="glow", path="x")]), ("A", [dict(id="glow")] * 17)):
            self.assertEqual(save(name, fx).get("code"), "invalid_arguments", (name, fx))
        self.assertEqual(self.data.docs, {})

    def test_favorites_and_read_only(self):
        mark = self.call["imk_effect_favorite"]
        mark("glow")
        self.assertEqual(mark("shake")["favorites"], ["glow", "shake"])
        self.assertEqual(mark("glow", False)["favorites"], ["shake"])
        self.data.read_only = True
        self.assertEqual(mark("glow")["code"], "read_only")
        self.assertEqual(self.call["imk_effect_saved"]()["favorites"], ["shake"])


def picture(alpha=False, level=False):
    """A bright spot, soft colors and lines; with alpha only a disc and a bar, like a title. level: lines that lie flat."""
    rows = bytearray()
    for y in range(H):
        rows.append(0)
        for x in range(W):
            spot = (x - 440) ** 2 + (y - 100) ** 2 < 2000
            rows += bytes((250, 246, 230) if spot else (30, 30, 40) if (y if level else x) % 80 < 6 else (40 + x // 6, 90 + y // 4, 200 - x // 6))
            if alpha:
                rows.append(255 if spot or 200 < y < 260 and 100 < x < 540 else 0)

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xffffffff)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 6 if alpha else 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(bytes(rows))) + chunk(b"IEND", b"")


def exported(png, fx, frames, length=1.5, start=0., origin=0.):
    """The chosen frames of a real export, before it is turned into video colors."""
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "p.png"
        source.write_bytes(png)
        clip = dict(id="c", mediaId="p", track="v", start=start, speed=1, fx=fx, **{"in": 0, "out": length})
        request = dict(output=dict(width=W, height=H, fps=str(FPS), container="mp4"), range=dict(start=origin, duration=length), render_context=dict(colors=COLORS),
                       media=[dict(id="p", kind="image", w=W, h=H, has_audio=False)], sequence=dict(lanes=[dict(id="v")], clips=[clip]))
        plan = graphmod.compile_graph(request, dict(p=str(source)))
        pick = "+".join("eq(n,%d)" % f for f in frames)
        graph = Path(folder) / "graph.txt"
        graph.write_text(plan["filter_complex"].rsplit(";", 1)[0] + ";[aout]anullsink;[mix0]select='" + pick + "',format=rgb24[vout]", encoding="utf-8")
        done = subprocess.run([EXE, "-v", "error", *plan["input_arguments"], "-/filter_complex", str(graph), "-map", "[vout]", "-fps_mode", "passthrough", "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"], capture_output=True, timeout=240, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if done.returncode or done.stderr:
            raise AssertionError(done.stderr.decode(errors="replace")[-2500:])
        size = W * H * 3
        if len(done.stdout) != size * len(frames):
            raise AssertionError("%d frames instead of %d" % (len(done.stdout) // size, len(frames)))
        return [done.stdout[i * size:(i + 1) * size] for i in range(len(frames))]


class Preview:
    """ui/effects-draw.js in a hidden Edge."""

    def __init__(self):
        from playwright.sync_api import sync_playwright
        self.tool = sync_playwright().start()
        self.browser = self.tool.chromium.launch(headless=True, channel="msedge")
        self.page = self.browser.new_page()
        self.page.set_content("<canvas></canvas>")
        self.page.evaluate("""colors=>{const d=Object.getOwnPropertyDescriptor(CanvasRenderingContext2D.prototype,'fillStyle');Object.defineProperty(CanvasRenderingContext2D.prototype,'fillStyle',{...d,
          set(v){const m=typeof v==='string'&&v.match(/^var\\(--(.+)\\)$/);d.set.call(this,m?'rgb('+colors[m[1]].slice(0,3).join(' ')+')':v)}});window.BG='rgb('+colors.bg.slice(0,3).join(' ')+')';window.IMKExt={draw(){},guard(_,fn){fn()}}}""", COLORS)
        for name in ("anim.js", "effects-draw.js"):
            self.page.add_script_tag(content=(ROOT / "ui" / name).read_text(encoding="utf-8"))

    def frames(self, png, fx, times, length=1.5):
        out = self.page.evaluate("""async([src,W,H,fx,times,len])=>{if(window.SRC!==src){window.IM=new Image();IM.src=src;await IM.decode();window.SRC=src}const make=()=>{const c=document.createElement('canvas');c.width=W;c.height=H;return c.getContext('2d',{willReadFrequently:true})};
          const x=make(),y=make(),out=[];for(const p of times){x.setTransform(1,0,0,1,0,0);x.clearRect(0,0,W,H);x.drawImage(IM,0,0);IMKFx.run(x,fx,W,H,p,len);y.fillStyle=BG;y.fillRect(0,0,W,H);y.drawImage(x.canvas,0,0);
           const d=y.getImageData(0,0,W,H).data,o=new Uint8Array(W*H*3);for(let i=0,j=0;i<d.length;i+=4){o[j++]=d[i];o[j++]=d[i+1];o[j++]=d[i+2]}let s='';for(let i=0;i<o.length;i+=32768)s+=String.fromCharCode(...o.subarray(i,i+32768));out.push(btoa(s))}return out}""",
                                 ["data:image/png;base64," + base64.b64encode(png).decode(), W, H, fx, times, length])
        return [base64.b64decode(v) for v in out]

    def close(self):
        self.browser.close()
        self.tool.stop()


def apart(a, b, step=7):
    """Mean difference of two pictures, 0..255."""
    return sum(abs(p - q) for p, q in zip(a[::step], b[::step])) / (len(a) // step)


# Settings that show an effect clearly where its defaults are gentle.
CLEAR = dict(shake=dict(amount=3, rotation=4), glow=dict(threshold=.4, intensity=1.2), glitch=dict(chance=80, shift=6, split=.8), grain=dict(strength=30), chroma=dict(shift=2, angle=30), flash=dict(repeat=.5), slow=dict(speed=12), punch=dict(amount=20),
             shadow=dict(distance=5, color="var(--red)"), dust=dict(amount=100, size=.8, scratches=4), tape=dict(jitter=1, tear=12, drops=6, comb=.5), blocks=dict(chance=60, shift=15), signal=dict(chance=100, size=.6), timecode=dict({"from": 3661}, size=10), badge=dict(size=12, place="bc"), whip=dict(time=.5))
FRAMES = [0, 2, 5, 9, 20]


class Pictures(unittest.TestCase):
    """The preview draws what the export writes."""

    @classmethod
    def setUpClass(cls):
        try:
            cls.preview = Preview()
        except Exception as error:
            raise unittest.SkipTest("no hidden Edge here: %s" % error)
        cls.solid, cls.title = picture(), picture(alpha=True)

    @classmethod
    def tearDownClass(cls):
        cls.preview.close()

    def compare(self, png, fx, limit, frames=FRAMES):
        want = self.preview.frames(png, fx, [f / FPS for f in frames])
        got = exported(png, fx, frames)
        off = [round(apart(a, b), 2) for a, b in zip(want, got)]
        if os.environ.get("EFFECTS_TABLE"):
            print("%-12s %s" % ("+".join(e["id"] for e in fx), off))
        self.assertLessEqual(max(off), limit, (fx, off))
        return want, got

    def test_every_effect_matches(self):
        only = os.environ.get("EFFECTS_ONLY", "").split()
        for row in registry.EFFECTS:
            if only and row["id"] not in only:
                continue
            for name, png in (("solid", self.solid), ("title", self.title)):
                with self.subTest(effect=row["id"], picture=name):
                    want, _ = self.compare(png, [dict(id=row["id"], seed=5, params=CLEAR.get(row["id"], {}))], 3)
                    bare = self.preview.frames(png, [], [0])[0]
                    if (name == "title") == (row["id"] == "shadow"):
                        self.assertGreater(max(apart(w, bare) for w in want), .05, "it shows")

    def test_every_choice_matches(self):
        """The other choices of an effect are other drawings."""
        only = os.environ.get("EFFECTS_ONLY", "").split()
        for row in registry.EFFECTS[24:]:
            if only and row["id"] not in only:
                continue
            for p in row["params"]:
                for value, _ in p.get("options", [])[: 8 if p["key"] != "place" else 1]:
                    if value != p["def"]:
                        with self.subTest(effect=row["id"], setting=p["key"], value=value):
                            self.compare(self.solid, [dict(id=row["id"], seed=5, params={**CLEAR.get(row["id"], {}), p["key"]: value})], 3, [1, 12])

    def test_keyframes_on_every_setting(self):
        """Each number of the library moves at once, from one end of its slider towards the middle."""
        only = os.environ.get("EFFECTS_ONLY", "").split()
        for row in registry.EFFECTS[24:]:
            keys = [p for p in row["params"] if p["kind"] == "num" and not p.get("still") and p["key"] not in ("rate", "time", "every")]
            if not keys or only and row["id"] not in only:
                continue
            anim = [dict(t=0, **{p["key"]: p["def"] for p in keys}), dict(t=1, **{p["key"]: round((p["def"] + p["hi"]) / 2, 4) for p in keys})]
            with self.subTest(effect=row["id"]):
                self.compare(self.solid, [dict(id=row["id"], seed=5, params=CLEAR.get(row["id"], {}), anim=anim)], 4, [0, 7, 19])

    def test_ready_made_stacks_match(self):
        for row in registry.STACKS:
            if not os.environ.get("EFFECTS_ONLY"):
                with self.subTest(stack=row["id"]):
                    self.compare(self.solid, row["fx"], 4, [1, 8])

    def test_order_counts(self):
        glow, grain = dict(id="glow", mix=.4, params=dict(threshold=.3, intensity=1.5)), dict(id="pixelate", params=dict(size=8))
        _, one = self.compare(self.solid, [glow, grain], 3, [4])
        _, two = self.compare(self.solid, [grain, glow], 3, [4])
        self.assertGreater(apart(one[0], two[0]), 1)

    def test_keyframes_mix_and_a_window(self):
        self.compare(self.solid, [dict(id="blur", start=.1, end=.8, mix=.7, anim=[dict(t=.1, radius=0), dict(t=.6, radius=5, ease="inOut")]),
                                  dict(id="bw", anim=[dict(t=0, mix=0), dict(t=.5, mix=1)]), dict(id="shake", seed=9, start=.2, params=dict(amount=4, edge="mirror"))], 3, [0, 2, 3, 6, 15, 23, 24, 40])

    def test_a_blur_that_changes_clears_up_in_both_directions(self):
        """Lines that stand and lines that lie: each is as sharp at the end as the preview."""
        def key(**ends):
            return [dict(t=0, **{k: v[0] for k, v in ends.items()}), dict(t=.5, **{k: v[1] for k, v in ends.items()})]
        for entry in (dict(id="blurIn", params=dict(time=.5)), dict(id="blur", anim=key(radius=(4, 0))), dict(id="tiltShift", params=dict(size=0, soft=1), anim=key(radius=(4, 0))),
                      dict(id="glow", params=dict(threshold=.2, intensity=1.5), anim=key(radius=(6, .1))), dict(id="sharpen", params=dict(amount=200), anim=key(radius=(3, .1))),
                      dict(id="redact", params=dict(how="blur", wide=80, tall=80), anim=key(strength=(12, .2)))):
            for png in (self.solid, picture(level=True)):
                with self.subTest(effect=entry["id"], level=png is not self.solid):
                    want, got = self.compare(png, [entry], 2, [0, 6, 18])
                    self.assertLess(apart(want[2], got[2]), 1, "as sharp at the end")
        self.compare(self.title, [dict(id="shadow", params=dict(color="var(--red)", distance=5), anim=key(blur=(6, 0)))], 1.5, [0, 6, 18])

    def test_a_long_stack_on_a_title(self):
        fx = [dict(id="blur", mix=.5), dict(id="grain", seed=3, params=dict(strength=20)), dict(id="glow", params=dict(threshold=.2, tint="var(--amber)", protect=40)), dict(id="chroma", mix=.6),
              dict(id="vignette", anim=[dict(t=0, amount=0), dict(t=.5, amount=90)]), dict(id="vhs", anim=[dict(t=0, lines=60, band=0), dict(t=.6, lines=10, band=50)]), dict(id="letterbox", anim=[dict(t=0, size=0), dict(t=.5, size=20)]),
              dict(id="pixelate", start=.4, anim=[dict(t=.4, size=1), dict(t=.7, size=6)])]
        for png in (self.solid, self.title):
            self.compare(png, fx, 3, [0, 4, 11, 16, 20])

    def test_a_clip_cut_by_the_export_range(self):
        fx = [dict(id="crash", params=dict(blur=0)), dict(id="glitch", seed=4, params=dict(chance=90, shift=8))]
        got = exported(self.solid, fx, [0, 4], start=0., origin=.2)
        want = self.preview.frames(self.solid, fx, [.2, .2 + 4 / FPS])
        self.assertLess(max(apart(a, b) for a, b in zip(want, got)), 3)

    def test_the_last_frame_held_under_a_transition(self):
        fx = [dict(id="bw"), dict(id="glitch", params=dict(chance=100)), dict(id="glow"), dict(id="grain"), dict(id="shake"), dict(id="vhs", start=.2)]
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "p.png"
            source.write_bytes(self.solid)
            clips = [dict(id="a", mediaId="p", track="v", start=0, speed=1, fx=fx, **{"in": 0, "out": .5}), dict(id="b", mediaId="p", track="v", start=.5, speed=1, trans="wipe", transDur=.4, **{"in": 0, "out": .5})]
            request = dict(output=dict(width=W, height=H, fps=str(FPS), container="mp4"), range=dict(start=0., duration=1.), render_context=dict(colors=COLORS),
                           media=[dict(id="p", kind="image", w=W, h=H, has_audio=False)], sequence=dict(lanes=[dict(id="v")], clips=clips))
            plan = graphmod.compile_graph(request, dict(p=str(source)))
            graph = plan["filter_complex"].rsplit(";", 1)[0] + ";[aout]anullsink;[mix1]select='eq(n,16)',format=rgb24[vout]"
            done = subprocess.run([EXE, "-v", "error", *plan["input_arguments"], "-filter_complex", graph, "-map", "[vout]", "-fps_mode", "passthrough", "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"], capture_output=True, timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.assertEqual((done.returncode, done.stderr, len(done.stdout)), (0, b"", W * H * 3))
        at = (300 * W + 600) * 3
        r, g, b = done.stdout[at:at + 3]
        self.assertLess(max(r, g, b) - min(r, g, b), 40, "the clip going out still has its effects")

    def test_an_effect_that_is_off_or_unknown(self):
        plain = exported(self.solid, [], [3])
        self.assertEqual(exported(self.solid, [dict(id="bw", on=False), dict(id="fromTheFuture", on=False)], [3]), plain)
        with self.assertRaisesRegex(graphmod.UnsupportedComposition, "can't export the effect fromTheFuture"):
            exported(self.solid, [dict(id="fromTheFuture")], [3])


if __name__ == "__main__":
    unittest.main()  # EFFECTS_TABLE=1 prints how far each frame is from the preview, EFFECTS_ONLY="glow blur" checks these alone
