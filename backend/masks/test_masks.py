"""Masks, green screen, steadying and tracking: preview against export, on generated pictures and videos.

Run: py -3 -m unittest discover -s backend/masks -p "test_*.py"
FFmpeg: the app's copy, IMK_FFMPEG or the PATH. Node compares the panel's math, Playwright its pixels; without them those are skipped."""
import base64
import copy
import hashlib
import importlib
import io
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageChops, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
pkg = types.ModuleType("mask_checks")
pkg.__path__ = [str(ROOT / "backend")]
sys.modules["mask_checks"] = pkg
load = lambda name: importlib.import_module("mask_checks." + name)
masks, shapes, keying, cleanup, track = load("masks"), load("masks.shapes"), load("masks.keying"), load("masks.cleanup"), load("masks.track")
graph, hooks, runtime, timeline, contracts, linked = load("render.graph"), load("render.hooks"), load("render.runtime"), load("edit.timeline"), load("contracts"), load("media.linked")
HIDE = dict(creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
CLIP = dict(speed=1, volume=1, muted=False, fadeIn=0, fadeOut=0, opacity=1, scale=1, x=0, y=0, rot=0, flip=False, fit="contain", exp=1, con=1, sat=1,
            temp=0, blend="source-over", effect="none", trans="none", transDur=.5, transOut="none", transOutDur=.5)
W, H, FPS = 640, 360, 25   # 25: every frame time is a whole number of microseconds, the clock of the export's graph


def find_ffmpeg():
    base = Path(os.environ.get("LOCALAPPDATA") or "")
    rows = [Path(os.environ.get("IMK_FFMPEG") or "none"), base / "Programs/UEFN Ducky/_internal/tools/ffmpeg/ffmpeg.exe"]
    rows += sorted((base / "UEFN-Ducky/versions").glob("*/host/_internal/tools/ffmpeg/ffmpeg.exe")) if (base / "UEFN-Ducky/versions").is_dir() else []
    return next((str(p) for p in rows if p.is_file()), None) or shutil.which("ffmpeg")


FFMPEG, NODE = find_ffmpeg(), shutil.which("node")


def clip(ident="a", media="m", lane="V1", start=0., end=2., **more):
    return {**CLIP, "id": ident, "mediaId": media, "track": lane, "start": start, "in": 0., "out": end, **more}


def request(clips, media, duration=1., w=W, h=H):
    lanes = [dict(id=k, main=k == "V1") for k in ("V2", "V1")]
    return dict(output=dict(width=w, height=h, fps=str(FPS), container="mov"), range=dict(start=0., duration=duration),
                sequence=dict(lanes=lanes, clips=clips), media=media)


def row(ident, kind="video", w=W, h=H, duration=2.):
    return dict(id=ident, kind=kind, w=w, h=h, duration=duration, has_audio=False, fps=str(FPS))


def export(req, paths, folder):
    """The export's own graph, as frames before any encoder."""
    plan = graph.compile_graph(req, paths)
    text = Path(folder) / "graph.txt"
    text.write_text(plan["filter_complex"], encoding="utf-8")
    w, h = req["output"]["width"], req["output"]["height"]
    run = subprocess.run([FFMPEG, "-nostdin", "-y", "-v", "error", *plan["input_arguments"], "-/filter_complex", str(text), "-map", "[vout]", "-map", "[aout]",
                          "-frames:v", str(plan["frame_count"]), "-c:a", "pcm_s16le", "-c:v", "rawvideo", "-pix_fmt", "yuv422p10le", "-f", "nut", str(Path(folder) / "out.nut")],
                         capture_output=True, **HIDE)
    if run.returncode:
        raise AssertionError(run.stderr.decode(errors="replace")[:1500])
    raw = subprocess.run([FFMPEG, "-v", "error", "-i", str(Path(folder) / "out.nut"), "-vf", "scale=in_color_matrix=bt709:in_range=tv,format=rgb24",
                          "-f", "rawvideo", "pipe:1"], capture_output=True, check=True, **HIDE).stdout
    size = w * h * 3
    return [Image.frombytes("RGB", (w, h), raw[n:n + size]) for n in range(0, len(raw) - size + 1, size)]


def film(path, pictures, w=W, h=H, *options):
    proc = subprocess.Popen([FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (w, h), "-r", str(FPS), "-i", "pipe:0",
                             *(options or ("-c:v", "ffv1", "-pix_fmt", "gbrp")), str(path)], stdin=subprocess.PIPE, **HIDE)
    for p in pictures:
        proc.stdin.write(p.tobytes())
    proc.stdin.close()
    assert proc.wait() == 0
    return str(path)


def scenery(w, h, seed=4):
    """A picture with something to hold on to everywhere."""
    dice, img = random.Random(seed), Image.new("RGB", (w, h), (70, 80, 90))
    pen = ImageDraw.Draw(img)
    for _ in range(w * h // 1500):
        x, y, s = dice.randrange(w), dice.randrange(h), dice.randrange(6, 40)
        pen.rectangle((x, y, x + s, y + s * dice.uniform(.4, 1.6)), fill=tuple(dice.randrange(30, 220) for _ in range(3)))
    return img


def middle(img, test):
    """Centre of the pixels that pass ``test``, or None."""
    found = [(n % img.width, n // img.width) for n, p in enumerate(zip(*[iter(img.tobytes())] * 3)) if test(p)]
    return (sum(p[0] for p in found) / len(found) + .5, sum(p[1] for p in found) / len(found) + .5) if len(found) > 20 else None


SHAPES = dict(
    ellipse=[dict(shape="ellipse", x=.4, y=.5, w=.4, h=.7)],
    turned=[dict(shape="rect", x=.55, y=.45, w=.5, h=.4, rot=25, round=.5)],
    soft=[dict(shape="rect", x=.5, y=.5, w=.5, h=.5, feather=12)],
    pen=[dict(shape="pen", points=[dict(x=.2, y=.3, ox=.1, oy=-.3), dict(x=.8, y=.25, ix=-.1, iy=-.2, ox=.1, oy=.3), dict(x=.5, y=.9, ix=.25, iy=0, ox=-.25, oy=0)])],
    joined=[dict(shape="rect", x=.35, y=.5, w=.4, h=.6), dict(shape="ellipse", x=.6, y=.5, w=.4, h=.6), dict(shape="ellipse", mode="subtract", x=.45, y=.5, w=.15, h=.3)],
    overlap=[dict(shape="rect", x=.4, y=.5, w=.5, h=.6), dict(shape="polygon", mode="intersect", points=[[.3, .1], [.9, .5], [.3, .9]])],
    grown=[dict(shape="polygon", points=[[.3, .3], [.7, .35], [.5, .75]], grow=5, invert=True, opacity=.8)],
    shrunk=[dict(shape="rect", x=.5, y=.5, w=.7, h=.7, grow=-6)],
    animated=[dict(shape="ellipse", w=.3, h=.5, keys=[dict(t=0, x=.2), dict(t=1, x=.8, rot=30, ease="inOut")])])


BENT = dict(crop=dict(crop=dict(l=.2, t=0, r=0, b=0)), skew=dict(skx=20, sky=-8), anchor=dict(ax=0), corners=dict(corners=[[.1, .05], [-.2, .15], [.05, -.1], [-.15, .1]]),
            all=dict(crop=dict(l=.05, t=.1, r=0, b=0), sx=1.3, ax=.2, skx=12, corners=[[0, 0], [.1, .1], [0, 0], [0, -.1]], rot=-15, scale=.7, flip=True, x=4))


class Stored(unittest.TestCase):
    def state(self, **more):
        return dict(lanes=[dict(id="V1", main=True)], media=[row("m")], clips=[clip(**more)])

    def test_checked_and_defaults_not_stored(self):
        s = self.state()
        timeline.clip_patch(s, "a", dict(masks=[dict(shape="ellipse", x=.5, w=.4, on=True, mode="add")], key=dict(type="chroma", tol=35, color="#00FF00")))
        self.assertEqual({k: v for k, v in s["clips"][0]["masks"][0].items() if k != "id"}, dict(shape="ellipse", w=.4))
        self.assertEqual(s["clips"][0]["key"], dict(type="chroma"))
        timeline.clip_patch(s, "a", dict(masks=[], key={}, stab={}, tracked={}))
        self.assertEqual(set(s["clips"][0]), set(clip()))
        for bad in (dict(masks=[dict(shape="star")]), dict(masks=[dict(shape="polygon", points=[[0, 0]])]), dict(masks=[dict(w=True)]), dict(key=dict(color="green")),
                    dict(masks=[dict(shape="rect", feather=float("nan"))]), dict(tracked=dict(items=[dict(id="a", keys=[])])), dict(stab=dict(path="@@"))):
            with self.assertRaises(ValueError, msg=str(bad)):
                timeline.clip_patch(s, "a", bad)

    def test_a_split_keeps_the_shape_on_its_content(self):
        s = self.state(masks=shapes.checked(SHAPES["animated"]))
        whole = copy.deepcopy(s["clips"][0])
        parts = timeline.reduce(s, "split", dict(clip_ids=["a"]), dict(tNow=.7))["state"]["clips"]
        self.assertEqual(len(parts), 2)
        for t in (.2, .69, .71, .95):
            part = parts[0] if t < .7 else parts[1]
            self.assertEqual(shapes.state(part["masks"][0], hooks.source_at(part, t - part["start"])), shapes.state(whole["masks"][0], hooks.source_at(whole, t)))

    def test_a_plain_clip_exports_as_before(self):
        rows = [row("m", "image")]
        plain = graph.compile_graph(request([clip()], rows), dict(m="x.png"))["filter_complex"]
        kept = {k: list(v) for k, v in hooks._layers.items()}
        for k in hooks._layers:
            hooks._layers[k][:] = []
        try:
            self.assertEqual(graph.compile_graph(request([clip()], rows), dict(m="x.png"))["filter_complex"], plain)
        finally:
            for k in kept:
                hooks._layers[k][:] = kept[k]

    def test_a_hand_set_place_stays(self):
        item = dict(id="i", name="Car", kind="area", keys=[[t / 10, t / 100, .5, .1, .1] for t in range(21)], lost=[[.55, 1.45]])
        item["keys"] = [k for k in item["keys"] if not .55 < k[0] < 1.45]
        one = track.corrected(item, 1., .3, .4)
        self.assertEqual((track.position(one, 1.)["x"], one["lost"]), (.3, [[.55, 1.], [1., 1.45]]))
        two = track.corrected(track.corrected(one, .8, .2, .4), 1.2, .2, .4)
        self.assertNotIn("lost", two)
        again = track.merge(two, dict(keys=[[t / 10, .9, .9, .1, .1] for t in range(21)], lost=[]), 0, 2)
        self.assertEqual([round(track.position(again, t)["x"], 3) for t in (.8, 1., 1.2)], [.2, .3, .2])


@unittest.skipUnless(NODE, "no Node on this PC")
class PanelMath(unittest.TestCase):
    """ui/masks.js and the backend give the same numbers."""
    def node(self, body, data):
        script = ("const fs=require('fs'),window={IMKExt:null};global.window=window;const c=q=>q;" +
                  "window.IMKExt={at:(c,p)=>c.in+p*c.speed,length:c=>(c.out-c.in)/c.speed};const d=JSON.parse(fs.readFileSync(0,'utf8'));" +
                  "for(const f of ['anim.js','gizmo.js','masks.js'])new Function('window','IMKAnim',fs.readFileSync(" + json.dumps(str(ROOT / "ui")) + "+'/'+f,'utf8'))(window);" +
                  "const M=window.IMKMasks;process.stdout.write(JSON.stringify((()=>{" + body + "})()))")
        run = subprocess.run([NODE, "-e", script], input=json.dumps(data), capture_output=True, text=True, encoding="utf-8", **HIDE)
        self.assertEqual(run.returncode, 0, run.stderr[-1500:])
        return json.loads(run.stdout)

    def close(self, a, b, tolerance, note=""):
        if isinstance(a, (list, tuple)):
            self.assertEqual(len(a), len(b), note)
            for x, y in zip(a, b):
                self.close(x, y, tolerance, note)
        else:
            self.assertAlmostEqual(float(a), float(b), delta=tolerance, msg=note)

    def test_outlines_and_paths(self):
        item = dict(id="i", name="T", kind="area", keys=[[0, .2, .3, .1, .1], [1, .6, .5, .2, .15], [2, .7, .5, .2, .15]])
        c = clip(tracked=dict(items=[item]), masks=shapes.checked([m for rows in SHAPES.values() for m in rows] + [dict(shape="rect", x=.3, y=.3, w=.1, h=.1, follow=dict(item="i", ref=.5))]))
        times = [0, .25, .5, .99, 1.7]
        got = self.node("return d.c.masks.map(m=>d.times.map(t=>M.outline(m,M.stateOf(m,t,d.c),640,360)))", dict(c=c, times=times))
        self.close([[[list(p) for p in shapes.outline(m, shapes.state(m, t, c), 640, 360)] for t in times] for m in c["masks"]], got, 1e-6)

    def test_places_in_the_frame(self):
        dice = random.Random(3)
        path = cleanup.pack([(dice.gauss(0, .004), dice.gauss(0, .006), dice.gauss(0, .003)) for _ in range(60)])
        item = dict(id="i", name="T", kind="point", keys=[[0, .2, .3, .1, .1], [1, .8, .5, .1, .1]], lost=[[.4, .5]])
        base = dict(tracked=dict(items=[item]), stab=dict(path=path, fps=30, t0=0, strength=60))
        hosts = [clip(**base), clip(**base, x=12, y=-5, rot=20, scale=.6, flip=True, speed=2), clip(**{**base, "stab": {}}, fit="cover", crop=dict(l=.1, t=.05, r=.2, b=0), anim=[dict(t=0, x=-20, scale=1), dict(t=1, x=10, scale=1.4, rot=9, ease="out")]),
                 clip(**{**base, "tracked": dict(items=[item], zoom=dict(item="i", amount=2.2))}),
                 *(clip(**base, **look) for look in BENT.values()), clip(**{**base, "tracked": dict(items=[item], zoom=dict(item="i", amount=1.7))}, **BENT["all"])]
        md, label = dict(w=1920, h=1200), clip("b", start=.2, end=.9, tracked=dict(follow=dict(clip="a", item="i", at=[.4, .4])))
        got = self.node("return d.hosts.map(h=>[0,.2,.45,.8].map(p=>[...M.toFrame(h,d.md,p,.3,.6,640,360),...M.shift(d.label,h,d.md,p,640,360).map(Number)]))", dict(hosts=hosts, md=md, label=label))
        want = [[[*track.to_frame(h, md, p, .3, .6, 640, 360), *track.shift(label, h, md, p, 640, 360)] for p in (0, .2, .45, .8)] for h in hosts]
        self.close(want, got, 1e-6)

    def test_corrections_by_hand(self):
        item = dict(id="i", name="Car", kind="area", keys=[[0, .1, .5, .1, .1], [.5, .2, .5, .1, .1], [1.5, .4, .5, .1, .1], [2, .5, .5, .1, .1]], lost=[[.55, 1.45]])
        got = self.node("let i=d;return [1,.8,1.2,1.9].map(t=>i=M.corrected(i,t,.33,.44))", item)
        for t, want in zip((1, .8, 1.2, 1.9), got):
            item = track.corrected(item, t, .33, .44)
            self.assertEqual(json.loads(json.dumps(item)), want)
        self.assertEqual(self.node("return M.gaps(d,0,3)", item), [list(g) for g in track.gaps(item, 0, 3)])


@unittest.skipUnless(FFMPEG, "no FFmpeg on this PC")
class Export(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.temp.name)
        shapes.FOLDER[0] = lambda: cls.dir / "drawn"
        Image.new("RGB", (W, H), (255, 255, 255)).save(cls.dir / "white.png")
        scenery(W, H).save(cls.dir / "busy.png")

    @classmethod
    def tearDownClass(cls):
        shapes.FOLDER[0] = None
        cls.temp.cleanup()

    def picture(self, name, **fields):
        return export(request([clip(**fields)], [row("m", "image")], .034), dict(m=self.dir / name), self.dir)[0]

    def preview(self, jobs):
        """The panel's own drawing in a hidden Edge: [(picture, clip, second)] -> pictures."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("no Playwright")
        out = []
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True, channel="msedge")
            except Exception:
                self.skipTest("no Edge")
            page = browser.new_page()
            page.set_content("<style>:root{--fg:#fff;--bg:#000}</style>")
            for f in ("ext.js", "anim.js", "gizmo.js", "masks.js"):
                page.add_script_tag(content=(ROOT / "ui" / f).read_text(encoding="utf-8").replace("'var(--fg)'", "'#fff'").replace("'var(--bg)'", "'#000'"))
            for name, c, t in jobs:
                data = base64.b64encode((self.dir / name).read_bytes()).decode()
                url = page.evaluate("""async([data,clip,p,W,H])=>{const i=new Image();i.src='data:image/png;base64,'+data;await i.decode();
                    const f=IMKExt.source({src:i,sw:i.naturalWidth,sh:i.naturalHeight},clip,{W,H,p},{state:{clips:[clip]},md:()=>({w:W,h:H}),pool:{}});
                    const o=document.createElement('canvas');o.width=W;o.height=H;const x=o.getContext('2d');x.fillStyle='#000';x.fillRect(0,0,W,H);x.drawImage(f.src,0,0,W,H);return o.toDataURL()}""", [data, c, t, W, H])
                out.append(Image.open(io.BytesIO(base64.b64decode(url.split(",")[1]))).convert("RGB"))
            browser.close()
        return out

    def apart(self, a, b):
        """Mean difference, 0..1, and the share of pixels further apart than a tenth."""
        diff = ImageChops.difference(a, b).convert("L").histogram()
        total = sum(diff)
        return sum(n * v for n, v in enumerate(diff)) / total / 255, sum(diff[26:]) / total

    def test_preview_and_export_agree(self):
        cases = {k: ("white.png", dict(masks=shapes.checked(v))) for k, v in SHAPES.items()}
        cases.update({use: ("busy.png", dict(masks=shapes.checked([dict(shape="ellipse", use=use, w=.6, h=.7, amount=60, feather=3)]))) for use in ("blur", "pixelate", "dim")})
        cases["key"] = ("busy.png", dict(key=dict(type="chroma", color="#46505a", tol=8, soft=4, choke=0)))
        cases["dark"] = ("busy.png", dict(key=dict(type="luma", tol=30, soft=20)))
        cases["bright"] = ("busy.png", dict(key=dict(type="luma", tol=40, soft=20, bright=True)))
        rows = list(cases.items())
        seen = self.preview([(name, clip(**fields), 0.) for _, (name, fields) in rows])
        for (case, (name, fields)), drawn in zip(rows, seen):
            mean, off = self.apart(self.picture(name, **fields), drawn)
            with self.subTest(case=case, mean=round(mean, 4), off=round(off, 4)):
                self.assertLess(mean, .02)
                self.assertLess(off, .02)

    def test_a_moving_shape_follows_its_keys(self):
        frames = export(request([clip(masks=shapes.checked([dict(shape="rect", w=.1, h=.2, keys=[dict(t=0, x=.2), dict(t=1, x=.8)])]))], [row("m", "image")], 1), dict(m=self.dir / "white.png"), self.dir)
        self.assertEqual(len(frames), FPS)
        for n in (0, 7, 15, 24):
            self.assertAlmostEqual(middle(frames[n], lambda p: p[0] > 128)[0], (.2 + .6 * n / FPS) * W, delta=1.5)

    def test_a_place_on_a_bent_clip_is_where_it_is_drawn(self):
        """A dot at (.3, .3) of the picture, found again in the exported frame."""
        w, h = 1280, 720
        dot = Image.new("RGB", (w, h))
        dot.paste((255, 255, 255), (376, 208, 392, 224))
        dot.save(self.dir / "dot.png")
        media, item = row("m", "image", w, h), dict(id="i", name="Dot", kind="point", keys=[[0, .3, .3, .05, .05]])
        zoom = dict(tracked=dict(items=[item], zoom=dict(item="i", amount=1.8)))
        known = dict(plain=(384, 216), crop=(384, 216), anchor=(1024, 216))
        for name, look in {"plain": {}, **BENT, **{"zoom, " + k: {**BENT[k], **zoom} for k in ("crop", "corners", "all")}}.items():
            c = clip(**look)
            seen = export(request([c], [media], .034, w, h), dict(m=self.dir / "dot.png"), self.dir)[0].convert("L")
            light = [(v, n % w, n // w) for n, v in enumerate(seen.tobytes()) if v > 24]
            total = sum(v for v, _, _ in light)
            drawn = sum(v * x for v, x, _ in light) / total + .5, sum(v * y for v, _, y in light) / total + .5
            said = track.to_frame(c, media, 0., .3, .3, w, h)
            with self.subTest(look=name, drawn=drawn, said=said):
                self.assertLess(math.dist(drawn, said), .5 * (1.8 if "zoom" in name else 1) + .1)
                if name in known:
                    self.assertLess(math.dist(said, known[name]), 1e-6)

    def test_round_picture_in_picture(self):
        Image.new("RGB", (W, H), (200, 40, 40)).save(self.dir / "red.png")
        face = clip("b", "r", "V2", scale=.4, x=25, y=25, masks=shapes.checked([dict(shape="ellipse", w=.5, h=.5 * W / H)]))
        out = export(request([clip(), face], [row("m", "image"), row("r", "image")], .034), dict(m=self.dir / "white.png", r=self.dir / "red.png"), self.dir)[0]
        self.assertGreater(out.getpixel((W * 3 // 4, H * 3 // 4))[0] - out.getpixel((W * 3 // 4, H * 3 // 4))[1], 100)
        self.assertGreater(min(out.getpixel((W * 3 // 4 - 84, H * 3 // 4 - 60))), 240)   # the corner of the small picture is gone

    def test_no_green_edge_stays(self):
        big = Image.new("RGB", (W * 3, H * 3), (20, 190, 40))
        pen = ImageDraw.Draw(big)
        pen.ellipse((600, 180, 1320, 1000), fill=(205, 150, 120))
        pen.rectangle((820, 200, 1100, 420), fill=(60, 40, 35))
        cam = film(self.dir / "cam.mp4", [big.resize((W, H), Image.LANCZOS)] * 4, W, H, "-c:v", "mpeg4", "-q:v", "3", "-pix_fmt", "yuv420p")
        Image.new("RGB", (W, H), (120, 60, 160)).save(self.dir / "game.png")
        clips = [clip("g", "g"), clip("c", "c", "V2", end=.13, key=keying.checked(dict(type="chroma", color="#14be28")))]
        out = export(request(clips, [row("g", "image"), row("c")], .1), dict(g=self.dir / "game.png", c=cam), self.dir)[1]
        green = [p for p in zip(*[iter(out.tobytes())] * 3) if p[1] > max(p[0], p[2]) + 6]
        self.assertEqual(len(green), 0, green[:5])
        self.assertLess(max(abs(a - b) for a, b in zip(out.getpixel((W // 2, H * 3 // 4)), (205, 150, 120))), 14)     # the face stays as it was
        self.assertLess(max(abs(a - b) for a, b in zip(out.getpixel((20, 20)), (120, 60, 160))), 6)                   # the gameplay shows

    def test_cleaning_runs_and_sharpens(self):
        path = film(self.dir / "busy.mkv", [scenery(W, H)] * 12, W, H, "-c:v", "ffv1", "-pix_fmt", "yuv420p")

        def edges(**fields):
            img = export(request([clip(end=.4, **fields)], [row("m")], .3), dict(m=path), self.dir)[5].convert("L")
            return sum(n * v for n, v in enumerate(ImageChops.difference(img, ImageChops.offset(img, 1, 0)).histogram()))
        plain = edges()
        self.assertGreater(edges(stab=cleanup.checked(dict(sharpen=80))), plain * 1.1)
        self.assertLess(edges(stab=cleanup.checked(dict(denoise=80, deflicker=50))), plain * .95)
        self.assertEqual(self.picture("busy.png", stab=dict(sharpen=50)).size, (W, H))


@unittest.skipUnless(FFMPEG, "no FFmpeg on this PC")
class Following(unittest.TestCase):
    """A patterned square of 60 px on a busy ground at 1280 x 720; it goes behind a post in one of the films."""
    VW, VH, SECONDS = 1280, 720, 3

    @classmethod
    def place(cls, t):
        return 260 + 240 * t, 360 + 150 * math.sin(t * 2)

    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.temp.name)
        shapes.FOLDER[0] = lambda: cls.dir / "drawn"
        ground, badge, dice = scenery(cls.VW, cls.VH, 9), Image.new("RGB", (60, 60)), random.Random(2)
        for n in range(16):
            badge.paste((dice.randrange(20, 160),) * 3, (n % 4 * 15, n // 4 * 15, n % 4 * 15 + 15, n // 4 * 15 + 15))
        badge.paste((255, 255, 0), (18, 18, 42, 42))

        def shot(n, post):
            img, (x, y) = ground.copy(), cls.place(n / FPS)
            img.paste(badge, (round(x - 30), round(y - 30)))
            if post:
                img.paste((40, 44, 50), (560, 0, 700, cls.VH))
            return img
        cls.open, cls.post = (film(cls.dir / name, [shot(n, post) for n in range(cls.SECONDS * FPS)], cls.VW, cls.VH, "-c:v", "mpeg4", "-q:v", "2", "-pix_fmt", "yuv420p")
                              for name, post in (("open.mp4", False), ("post.mp4", True)))
        cls.media = row("m", w=cls.VW, h=cls.VH, duration=3.)

    @classmethod
    def tearDownClass(cls):
        shapes.FOLDER[0] = None
        cls.temp.cleanup()

    def box(self, t):
        x, y = self.place(math.floor(t * FPS + 1e-6) / FPS)     # drawn on the frame that is on screen
        return dict(x=x / self.VW, y=y / self.VH, w=60 / self.VW, h=60 / self.VH)

    def tracked(self, path, at=1.):
        made = track.follow_target(FFMPEG, path, self.media, self.box(at), at, 0., 3.)
        return track.checked(dict(items=[dict(id="i", name="Car", kind="area", keys=made["keys"], lost=made["lost"])]))["items"][0]

    def off(self, item, t):
        got, (x, y) = track.position(item, t), self.place(t)
        return math.hypot(got["x"] * self.VW - round(x), got["y"] * self.VH - round(y))

    def test_error_stays_under_3_px(self):
        begun = time.monotonic()
        item = self.tracked(self.open)
        self.assertLess(time.monotonic() - begun, 30)
        self.assertNotIn("lost", item)
        worst = max(self.off(item, n / FPS) for n in range(self.SECONDS * FPS - 1))
        self.assertLess(worst, 3)
        self.assertLess(max(abs(k[3] * self.VW - 60) for k in item["keys"]), 8)

    def test_behind_a_post_and_out_again(self):
        item = self.tracked(self.post, at=.3)
        self.assertEqual(len(item["lost"]), 1, item["lost"])
        a, b = item["lost"][0]
        hidden = [n / FPS for n in range(self.SECONDS * FPS) if 560 <= self.place(n / FPS)[0] - 30 and self.place(n / FPS)[0] + 30 <= 700]
        self.assertTrue(a <= hidden[0] + .05 and b >= hidden[-1] - .05, (a, b, hidden[0], hidden[-1]))
        self.assertLess(max(self.off(item, t) for t in [n / FPS for n in range(self.SECONDS * FPS - 1)] if t < a or t > b), 4)
        # A privacy blur on it stops the export with a reason, also for a part of the video that shows the gap ...
        blur = shapes.checked([dict(shape="ellipse", use="blur", privacy=True, name="Plate", follow=dict(item="i", ref=.3), **self.box(.3))])
        c = clip(end=3., masks=blur, tracked=dict(items=[item]))
        with self.assertRaisesRegex(graph.UnsupportedComposition, "Plate.*loses its target"):
            graph.compile_graph(request([c], [self.media], 3), dict(m="x"))
        early = dict(c, out=a - .1)
        graph.compile_graph(request([early], [self.media], a - .1), dict(m="x"))
        # ... until its place is corrected; an artistic blur never stops it.
        fixed, places = item, 0
        while fixed.get("lost"):
            t, places = sum(fixed["lost"][0]) / 2, places + 1
            fixed = track.corrected(fixed, t, self.place(t)[0] / self.VW, self.place(t)[1] / self.VH)
        self.assertLess(places, 6)
        self.assertLess(max(self.off(fixed, n / FPS) for n in range(self.SECONDS * FPS - 1)), 8)
        graph.compile_graph(request([dict(c, tracked=dict(items=[fixed]))], [self.media], 3), dict(m="x"))
        graph.compile_graph(request([dict(c, masks=[{k: v for k, v in blur[0].items() if k != "privacy"}])], [self.media], 3), dict(m="x"))
        gone = dict(c, tracked={})
        with self.assertRaisesRegex(graph.UnsupportedComposition, "no target"):
            graph.compile_graph(request([gone], [self.media], 3), dict(m="x"))

    def test_label_mask_and_zoom_stay_on_it(self):
        item, k = self.tracked(self.open), W / self.VW
        Image.new("RGB", (40, 40), (0, 255, 0)).save(self.dir / "tag.png")
        host = clip(end=3., tracked=dict(items=[item]))
        at = track.to_frame(host, self.media, 0., *(track.position(item, 0.)[n] for n in "xy"), W, H)
        tag = clip("t", "t", "V2", end=3., scale=40 / H, x=(at[0] / W - .5) * 100, y=(at[1] / H - .5) * 100 - 15, tracked=dict(follow=dict(clip="a", item="i", at=[at[0] / W, at[1] / H])))
        rows = [self.media, row("t", "image", 40, 40)]
        frames = export(request([host, tag], rows, 2.5), dict(m=self.open, t=self.dir / "tag.png"), self.dir)
        for n in (0, 20, 45, 62):
            x, y = middle(frames[n], lambda p: p[1] > 235 and p[0] < 60)
            wx, wy = self.place(n / FPS)
            self.assertLess(math.hypot(x - wx * k, y - (wy * k - .15 * H)), 3, n)
        # Twice as fast, trimmed and split it is still on it.
        fast = dict(host, speed=2., **{"in": .4, "out": 2.8})
        cut = shapes.checked([dict(shape="rect", follow=dict(item="i", ref=0.), **{**self.box(0.), "w": .03, "h": .05})])
        frames = export(request([dict(fast, masks=cut)], [self.media], 1.), dict(m=self.open), self.dir)
        for n in (0, 12, 24):
            x, y = middle(frames[n], lambda p: max(p) > 40)
            wx, wy = self.place(.4 + 2 * n / FPS)
            self.assertLess(math.hypot(x - wx * k, y - wy * k), 3.5, n)
        # The zoom keeps it in the middle while there is picture left on both sides.
        frames = export(request([dict(host, tracked=dict(items=[item], zoom=dict(item="i", amount=2.)))], [self.media], 2.5), dict(m=self.open), self.dir)
        for n in (12, 40, 60):
            x, y = middle(frames[n], lambda p: p[0] > 235 and p[1] > 235 and p[2] < 60)
            wx, wy = self.place(n / FPS)
            left, top = (min(self.VW / 2, max(0, wx - self.VW / 4)), min(self.VH / 2, max(0, wy - self.VH / 4)))
            self.assertLess(math.hypot(x - (wx - left) * 2 * k, y - (wy - top) * 2 * k), 12, n)

    def test_steady(self):
        dice, wide = random.Random(8), scenery(900, 560, 5)
        wide.paste((255, 0, 255), (430, 260, 470, 300))
        sway = [(6 * math.sin(n * .9) + dice.uniform(-3, 3), 5 * math.cos(n * 1.3) + dice.uniform(-3, 3), 1.2 * math.sin(n * .7)) for n in range(2 * FPS)]
        shots = [wide.rotate(-r, Image.BICUBIC, center=(450 - x, 280 - y), translate=(x, y)).crop((130, 100, 130 + W, 100 + H)) for x, y, r in sway]
        path, media = film(self.dir / "shaky.mp4", shots, W, H, "-c:v", "mpeg4", "-q:v", "2", "-pix_fmt", "yuv420p"), row("s")
        stab = cleanup.checked(dict(cleanup.measure(FFMPEG, path, media, 0., 2.), strength=70))

        def wobble(**fields):
            frames = export(request([clip(media="s", **fields)], [media], 2.), dict(s=path), self.dir)
            spots = [middle(f, lambda p: p[0] > 232 and p[2] > 232 and p[1] < 60) for f in frames[4:-4]]
            return sum(math.dist(a, b) for a, b in zip(spots, spots[1:])) / len(spots), frames
        before, _ = wobble()
        after, frames = wobble(stab=stab)
        self.assertLess(after, before / 3, (before, after))
        for f in frames[::10]:       # the moving edges are out of sight
            self.assertTrue(all(max(f.getpixel(p)) > 12 for p in ((0, 0), (W - 1, 0), (0, H - 1), (W - 1, H - 1))))

    def test_the_tools_on_a_project(self):
        data = Data()
        api = types.SimpleNamespace(data=data, plugin_id="fixture", is_enabled=lambda: True, changeset=types.SimpleNamespace(record=lambda **kw: None))
        core = contracts.Core(api)
        core.emit = lambda *a, **kw: None
        actions = {**contracts.build(api, core), **load("edit").build(api, core)}
        call = types.SimpleNamespace(**masks.build(api, core, actions))
        shapes.FOLDER[0] = lambda: self.dir / "drawn"
        pid, aid = actions["imk_project_create"]("Track")["item"]["id"], "a" * 32
        sha, stat = hashlib.sha256(Path(self.post).read_bytes()).hexdigest(), linked._identity(Path(self.post))
        data.put("link." + aid, dict(path=self.post, source_stat=stat))
        data.put("asset." + aid, dict(id=aid, status="ready", sha256=sha, storage="linked", linked_source_id=aid, source_stat=stat))
        def fill(doc):
            video = doc["video"] if doc["video"].get("seqs") else timeline.normalize_video(doc["video"])
            video.update(media=[dict(self.media, asset_ref=aid, name="Drive")], lanes=[dict(id="V2"), dict(id="V1", main=True)],
                         clips=[clip(end=3.), {**clip("t", None, "V2", end=3.), "kind": "text", "text": "Car", "ty": .5}])
            video["seqs"] = timeline.sequence_list(video)
            return dict(doc, video=video)
        made = core.mutate(pid, core.get_project(pid)["revision"], "fixture", fill)
        self.assertTrue(made["ok"], made)

        def read(ident):
            return next(c for c in core.get_project(pid)["video"]["clips"] if c["id"] == ident)
        with patch.object(runtime, "_helper", return_value=(lambda: (Path(FFMPEG), None), None)):
            job = call.imk_track_start(pid, "a", box=self.box(.3), time_s=.3, name="Car")
            self.assertTrue(job["ok"], job)
            for _ in range(600):
                state = call.imk_track_status(job["item"]["id"])["item"]
                if state["status"] not in ("queued", "running"):
                    break
                time.sleep(.05)
        self.assertEqual(state["status"], "completed", state)
        item = read("a")["tracked"]["items"][0]
        self.assertEqual(item, state["item"])
        blur = call.imk_track_attach(pid, "a", item["id"], "blur")
        self.assertTrue(blur["ok"] and blur["stops_export"], blur)
        bad = call.imk_mask_check(pid)
        self.assertFalse(bad["ready"])
        self.assertAlmostEqual(bad["items"][0]["at"], item["lost"][0][0], delta=.05)
        self.assertTrue(call.imk_track_attach(pid, "a", item["id"], "clip", "t", offset=[0, -12])["ok"])
        self.assertEqual(read("t")["tracked"]["follow"]["clip"], "a")
        self.assertAlmostEqual(read("t")["x"], (self.place(0)[0] / self.VW - .5) * 100, delta=.5)
        self.assertTrue(call.imk_track_fix(pid, "a", item["id"], 1.5, accept=True)["ok"])
        self.assertTrue(call.imk_mask_check(pid)["ready"])
        self.assertEqual(call.imk_key_set(pid, "a", dict(color="#00b140"))["item"], dict(type="chroma", color="#00b140"))
        self.assertTrue(call.imk_key_set(pid, "a")["ok"])
        self.assertNotIn("key", read("a"))
        self.assertTrue(call.imk_clean_set(pid, "a", dict(sharpen=30))["ok"])
        ring = call.imk_mask_set(pid, "a", dict(id="ring", shape="ellipse"))
        self.assertEqual(len(ring["items"]), 2)
        self.assertEqual(call.imk_mask_set(pid, "a", dict(id="ring", feather=4))["items"][1], dict(id="ring", shape="ellipse", feather=4))
        self.assertEqual(len(call.imk_mask_set(pid, "a", remove="ring")["items"]), 1)
        for refused in (call.imk_mask_set(pid, "t", dict(shape="rect")), call.imk_track_start(pid, "a"), call.imk_track_attach(pid, "a", "nobody"), call.imk_mask_set(pid, "a", dict(shape="star"))):
            self.assertEqual((refused["ok"], refused["code"]), (False, "mask_failed"))


PARENT = """<iframe id=p sandbox="allow-scripts" style="width:1500px;height:1000px;border:0" src="/plugin-ui/island-media-kit/ui/index.html"></iframe><script>
const P=%s,T=%s,LOOK=%s;let left=2;addEventListener('message',e=>{const m=e.data;if(!m?.method)return;const say=result=>e.source.postMessage({channel:'uefn-plugin-ui',id:m.id,ok:true,result},'*');
 if(m.method!=='plugin.call')return say(m.method==='theme.get'?{vars:LOOK}:{ok:true});const {method,args}=m.params;window.calls=(window.calls||[]).concat([method]);
 if(method==='imk_project_list')return say({ok:true,items:[{id:P.id,name:P.name,updated:1,revision:4,summary:{}}]});
 if(method==='imk_project_open')return say({ok:true,item:P,links:{},missing:[],later:[],ingest:{}});
 if(method==='imk_track_start')return say({ok:true,item:{id:'j',status:'queued',progress:0,what:'target'}});
 if(method==='imk_track_status')return say({ok:true,item:left-->0?{id:'j',status:'running',progress:50,what:'target'}:{id:'j',status:'completed',progress:100,what:'target',item:T}});
 say({ok:true,items:[],item:{...P,revision:5},revision:5})});</script>"""
LOOK = {"--bg": "#101216", "--bg-panel": "#16191f", "--sidebar": "#13161b", "--card": "#1b1f26", "--bg-hover": "#262b34", "--bg-elevated": "#20252d", "--fg": "#f2f4f7", "--fg-dim": "#c3c8d1", "--fg-inverse": "#ffffff",
        "--muted": "#8b93a1", "--border": "#2c323d", "--border-light": "#3a4250", "--border-subtle": "#22272f", "--accent": "#3b82f6", "--btn-bg": "#262b34", "--input-bg": "#12151a", "--red": "#ef4444", "--green": "#22c55e",
        "--blue": "#3b82f6", "--amber": "#f59e0b", "--yellow": "#eab308", "--purple": "#a855f7", "--purple-dim": "#4c2a6b", "--blue-dim": "#1e3a6b"}
FIND = """() => { const r=document.getElementById('imk-root'),k=Object.keys(r).find(k=>k.startsWith('__reactContainer$'));
 let f=r[k].stateNode.current; while(f&&!(f.stateNode&&f.stateNode.renderVals))f=f.child; window.c=f.stateNode }"""


class Panel(unittest.TestCase):
    """The Mask tab and its handles in the real panel, in a hidden Edge."""
    def test_the_tab(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("no Playwright")
        clips = [clip("a", "vid", end=5.), {**clip("t", None, "T1", end=3.), "kind": "text", "text": "HELLO", "font": "Geist", "weight": 800, "size": 56, "color": "var(--fg-inverse)"}]
        seq = dict(id="s1", name="Trailer 1", clips=clips, markers=[], inPt=None, outPt=None, vMode="trailer", target=24, ga={}, aspect="16:9",
                   lanes=[dict(id=k, main=k == "V1", hide=False, mute=False, lock=False) for k in ("T1", "V1")])
        project = dict(id="p1", name="Test island", revision=4, vCur="A", policy={}, variants={}, thumbs=dict(vCur="A"),
                       video=dict(seqCur="s1", seqs=[seq], media=[dict(id="vid", name="Drive", kind="video", demo=True, w=1280, h=720, duration=5, hue=200)]))
        target = dict(id="i1", name="Target 1", kind="area", keys=[[0, .3, .5, .1, .15], [2, .5, .5, .1, .15], [5, .7, .5, .1, .15]], lost=[[1.5, 2.5]])
        page_html, site, kinds = PARENT % (json.dumps(project), json.dumps(target), json.dumps(LOOK)), "http://kit.test", dict(js="text/javascript", css="text/css", html="text/html", json="application/json")

        def serve(route):
            path = route.request.url[len(site):].split("?")[0]
            if path == "/":
                return route.fulfill(body=page_html, content_type="text/html")
            file = ROOT / path.split("/plugin-ui/island-media-kit/")[-1]
            if file.name != "diagnostics.js" and "/plugin-ui/island-media-kit/" in path and file.is_file():
                return route.fulfill(body=file.read_bytes(), content_type=kinds.get(file.suffix[1:], "application/octet-stream"), headers={"Access-Control-Allow-Origin": "*"})
            route.fulfill(status=200, body="", content_type="text/javascript")
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True, channel="msedge", args=["--disable-features=IsolateSandboxedIframes", "--disable-site-isolation-trials"])
            except Exception:
                self.skipTest("no Edge")
            page, errors = browser.new_page(viewport=dict(width=1500, height=1000)), []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "Island Media Kit" in m.text else None)
            page.route("**/*", serve)
            page.goto(site + "/")
            frame = page.frames[1]
            frame.wait_for_function("document.body.innerText.includes('Test island')")
            frame.evaluate(FIND)
            frame.evaluate("()=>{c.openProject(c.state.projects[0])}")
            frame.wait_for_function("c.state.pid==='p1'&&!c.state.projectLoading")

            def show(sel, part, t=1.):
                frame.evaluate("([sel,part,t])=>new Promise(r=>{c.seek(t);c.setState({tab:'video',sel:[sel],rOpen:true,rTab:'masks',maskPart:part},r)})", [sel, part, t])
                page.wait_for_timeout(350)

            def of(ident="a"):
                return frame.evaluate("i=>c.state.clips.find(q=>q.id===i)", ident)

            def at(u, v):
                """A place of the picture on the screen."""
                box = frame.locator("canvas").first.bounding_box()
                return box["x"] + u * box["width"], box["y"] + v * box["height"]

            def drag(a, b, steps=5):
                page.mouse.move(*at(*a))
                page.mouse.down()
                page.mouse.move(*at(*b), steps=steps)
                page.mouse.up()
                page.wait_for_timeout(80)
            press = lambda text: (frame.get_by_role("button", name=text, exact=True).last.click(), page.wait_for_timeout(120))
            show("a", "shapes")
            press("Rectangle")
            box = of()["masks"][0]
            self.assertEqual((box["shape"], round(box.get("h", .5), 2)), ("rect", .5))
            before = frame.evaluate("c.state.clips.find(q=>q.id==='a').x")
            drag((.4, .5), (.3, .4))
            self.assertAlmostEqual(of()["masks"][0]["x"], .4, delta=.01)
            self.assertEqual(of()["x"], before, "the clip itself does not move")
            m = of()["masks"][0]
            corner = (m["x"] + m["w"] / 2, m["y"] + .25)
            drag(corner, (corner[0] + .05, corner[1] + .05))
            self.assertAlmostEqual(of()["masks"][0]["w"], m["w"] + .1, delta=.012)
            press("Animate from here")
            show("a", "shapes", 3.)
            drag((of()["masks"][0]["x"], .5), (.7, .6))
            keys = of()["masks"][0]["keys"]
            self.assertEqual([k["t"] for k in keys], [1, 3])
            self.assertAlmostEqual(keys[1]["x"], .7, delta=.02)
            field = frame.get_by_label("Feather", exact=True).last
            field.click()
            field.fill("8")
            field.press("Enter")
            self.assertEqual(of()["masks"][0]["keys"][1]["feather"], 8)
            press("Pen")
            for u, v in ((.2, .2), (.5, .15), (.45, .6)):
                page.mouse.click(*at(u, v))
            page.keyboard.press("Enter")
            page.wait_for_timeout(120)
            pen = of()["masks"][1]
            self.assertEqual((pen["shape"], len(pen["points"])), ("pen", 3))
            drag((.5, .15), (.6, .2))
            self.assertAlmostEqual(of()["masks"][1]["points"][1]["x"], .6, delta=.01)
            page.wait_for_timeout(250)
            if os.environ.get("IMK_SHOTS"):
                page.screenshot(path=os.path.join(os.environ["IMK_SHOTS"], "shapes.png"))
            # What is stored is what the backend accepts, and undo takes it back.
            shapes.checked(of()["masks"])
            frame.evaluate("()=>c.undo()")
            page.wait_for_timeout(100)
            self.assertNotIn(.6, [round(q["x"], 1) for m in of()["masks"][1:] for q in m["points"]])
            show("a", "key")
            press("A colour")
            self.assertEqual(of()["key"], dict(type="chroma"))
            press("Pick it from the picture")
            page.mouse.click(*at(.06, .9))
            page.wait_for_timeout(150)
            self.assertRegex(of()["key"].get("color", ""), "^#[0-9a-f]{6}$")
            press("On")
            page.wait_for_timeout(150)
            if os.environ.get("IMK_SHOTS"):
                page.screenshot(path=os.path.join(os.environ["IMK_SHOTS"], "key.png"))
            keying.checked(of()["key"])
            press("Nothing")
            self.assertNotIn("key", of())
            show("a", "track")
            press("Follow something")
            drag((.2, .4), (.35, .6))
            frame.wait_for_function("(c.state.clips.find(q=>q.id==='a').tracked?.items||[]).length===1", timeout=8000)
            press("Lost for 1.0 s · go there")
            self.assertAlmostEqual(frame.evaluate("c.tNow"), 2., delta=.05)
            drag((.5, .5), (.52, .56))
            self.assertEqual(len(of()["tracked"]["items"][0]["lost"]), 2)
            press("Blur it")
            blur = of()["masks"][-1]
            self.assertTrue(blur["privacy"] and blur["follow"]["item"] == "i1")
            self.assertTrue(frame.get_by_text("The export stops until its place is corrected.").first.is_visible())
            show("a", "track")
            if os.environ.get("IMK_SHOTS"):
                page.screenshot(path=os.path.join(os.environ["IMK_SHOTS"], "track.png"))
            press("Add a name tag")
            tag = frame.evaluate("c.state.clips.find(q=>q.tracked&&q.tracked.follow)")
            self.assertEqual((tag["text"], tag["tracked"]["follow"]["clip"]), ("Target 1", "a"))
            track.checked(tag["tracked"])
            show("t", "track")
            frame.locator("select").last.select_option("a/i1")
            page.wait_for_timeout(100)
            self.assertEqual(of("t")["tracked"]["follow"]["item"], "i1")
            # On a skewed, pinned and turned clip a handle still lands under the pointer.
            frame.evaluate("look=>new Promise(r=>c.setState(s=>({clips:s.clips.map(q=>q.id==='a'?{...q,...look,masks:[{id:'z',shape:'rect',w:.3,h:.3}]}:q),maskSel:'z'}),r))", BENT["all"])
            show("a", "shapes")

            def spot(u, v):
                x, y = track.to_frame(clip(**BENT["all"]), row("vid", w=1280, h=720), 0., u, v, 1280, 720)
                return x / 1280, y / 720
            drag(spot(.5, .5), spot(.6, .4))
            m = of()["masks"][0]
            self.assertLess(math.hypot(m["x"] - .6, m.get("y", .5) - .4), .006, m)
            drag(spot(.75, .55), spot(.8, .6))
            m = of()["masks"][0]
            self.assertLess(math.hypot(m["w"] - .4, m["h"] - .4), .012, m)
            frame.evaluate("look=>new Promise(r=>c.setState(s=>({clips:s.clips.map(q=>{if(q.id!=='a')return q;const n={...q};for(const k in look)delete n[k];return{...n,rot:0,scale:1,flip:false,x:0}})}),r))", BENT["all"])
            # The clip as the export takes it.
            state = dict(lanes=[dict(id="V1", main=True)], media=[row("vid", duration=5.)], clips=[clip(media="vid", end=5.)])
            timeline.clip_patch(state, "a", {k: of()[k] for k in ("masks", "tracked")})
            self.assertEqual(errors, [])
            browser.close()


class Data:
    def __init__(self):
        self.docs = {}
    def scope(self): return dict(kind="local", readOnly=False)
    def get(self, key, **kw): return copy.deepcopy(self.docs.get(key))
    def put(self, key, value, **kw): self.docs[key] = copy.deepcopy(value)
    def items(self, prefix=""): return {k: copy.deepcopy(v) for k, v in self.docs.items() if k.startswith(prefix)}
    def delete(self, key): self.docs.pop(key, None)


if __name__ == "__main__":
    unittest.main()
