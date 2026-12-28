"""The mixer in the export, measured: tones go through ffmpeg and come out at the level, side and time they should."""
import array
import base64
import copy
import hashlib
import importlib
import io
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock
import wave

pkg = types.ModuleType("audio_checks")
pkg.__path__ = [str(Path(__file__).resolve().parents[1])]
sys.modules["audio_checks"] = pkg
contracts = importlib.import_module("audio_checks.contracts")
edit = importlib.import_module("audio_checks.edit")
media = importlib.import_module("audio_checks.media")
audio = importlib.import_module("audio_checks.audio")
route = importlib.import_module("audio_checks.audio.route")
duck = importlib.import_module("audio_checks.audio.duck")
inserts = importlib.import_module("audio_checks.audio.inserts")
fields = importlib.import_module("audio_checks.edit.fields")
hooks = importlib.import_module("audio_checks.render.hooks")
engines = importlib.import_module("audio_checks.speech.engines")
export_audio = importlib.import_module("audio_checks.media.export_audio")

SR = 48000
FFMPEG = os.environ.get("IMK_FFMPEG") or shutil.which("ffmpeg")


def tone(hz, level, seconds, rate=SR, on=None):
    """A stereo sine as WAV; on: [(from, to)] where it sounds."""
    raw = array.array("h")
    for i in range(int(seconds * rate)):
        t = i / rate
        v = round(32767 * level * math.sin(2 * math.pi * hz * t)) if on is None or any(a <= t < b for a, b in on) else 0
        raw.extend((v, v))
    out = io.BytesIO()
    with wave.open(out, "wb") as f:
        f.setnchannels(2), f.setsampwidth(2), f.setframerate(rate), f.writeframes(raw.tobytes())
    return out.getvalue()


def lane(ident, **more):
    return dict(dict(id=ident, hide=False, mute=False, lock=False), **more)


def clip(ident, track, mid, start=0, a=0, b=4, **more):
    return dict(dict(id=ident, track=track, mediaId=mid, start=start, speed=1, volume=1, **{"in": a, "out": b}), **more)


def db(v):
    return 20 * math.log10(v) if v > 0 else -200.


@unittest.skipUnless(FFMPEG, "No FFmpeg on this PC")
class Measured(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.box = tempfile.TemporaryDirectory()
        cls.files = {}
        # A 1000 Hz voice at -6 dB, 100 Hz music at -12 dB.
        for name, raw in dict(voice=tone(1000, .5, 4), music=tone(100, .25, 4), burst=tone(1000, .5, 4, on=[(1, 1.1)])).items():
            cls.files[name] = Path(cls.box.name) / (name + ".wav")
            cls.files[name].write_bytes(raw)

    @classmethod
    def tearDownClass(cls):
        cls.box.cleanup()

    def render(self, clips, lanes=None, mixer=None, length=4, start=0, **more):
        used = list(dict.fromkeys(c["mediaId"] for c in clips))
        seq = dict(lanes=lanes or [lane("V1", main=True), lane("A1"), lane("A2")], clips=clips, **({"audio": mixer} if mixer else {}))
        request = dict(range=dict(start=start), sequence=seq, media=[dict(id=m, kind="audio", has_audio=True, audio_channels=2, **({"vo": {}} if m == "voice" else {})) for m in used])
        before = copy.deepcopy(request)
        plan = export_audio.compile_audio(request, {m: i for i, m in enumerate(used)}, int(length * SR), length, **more)
        self.assertEqual(request, before)
        argv = [FFMPEG, "-nostdin", "-v", "error"] + [x for m in used for x in ("-i", str(self.files[m]))]
        done = subprocess.run(argv + ["-filter_complex", ";".join(plan["graph"]), "-map", "[aout]", "-f", "f32le", "-"], capture_output=True, timeout=120,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.assertEqual(done.returncode, 0, done.stderr.decode(errors="replace")[-1500:])
        self.assertEqual(done.stderr, b"")
        out = array.array("f", done.stdout)
        self.assertEqual(len(out), int(length * SR) * 2, "exactly as long as the video")
        self.graph = ";".join(plan["graph"])
        return out

    @staticmethod
    def peak(out, a, b, side=None):
        part = out[int(a * SR) * 2:int(b * SR) * 2]
        return db(max(map(abs, part if side is None else part[side::2])))

    def level(self, out, a, b, want, tol=.1, side=None):
        self.assertAlmostEqual(self.peak(out, a, b, side), want, delta=tol)

    def test_an_old_video_is_untouched(self):
        clips = [clip("a", "A1", "voice", volume=.5, fadeIn=1, fadeOut=.5), clip("b", "A2", "music", start=1, b=3, speed=1.5)]
        self.render(clips)
        plain = self.graph
        self.assertNotIn("hkmix", plain)
        self.assertIn("aeval=exprs='val(0)*(min(1,max(0,0.5*min(1,max(0,(n/48000+0)/1))*min(1,max(0,(4-n/48000)/0.5)))))|", plain)
        # Defaults written out change nothing either.
        for c in clips:
            c.update(gainDb=0, pan=0, inserts=[], gainEnv=[], fadeInCurve="linear", fadeOutCurve="linear")
        self.render(clips)
        self.assertEqual(self.graph, plain)

    def test_neutral_buses_sound_the_same(self):
        clips = [clip("a", "A1", "voice", fadeIn=1), clip("b", "A2", "music", start=.5, b=3)]
        plain = self.render(clips)
        routed = self.render(clips, [lane("V1", main=True), lane("A1", bus="effects"), lane("A2", bus="game")])
        self.assertIn("hkmix", self.graph)
        self.assertLess(max(abs(a - b) for a, b in zip(plain, routed)), 1e-5)

    def test_gain_pan_and_buses(self):
        self.level(self.render([clip("a", "A1", "voice", gainDb=-10)]), 1, 2, -16.02)
        self.level(self.render([clip("a", "A1", "voice", gainDb=6)]), 1, 2, 0)
        self.assertEqual(self.peak(self.render([clip("a", "A1", "voice", gainDb=-60)]), 0, 4), -200.)
        # The music bus alone at -6 dB.
        pair = [clip("a", "A1", "voice"), clip("b", "A2", "music", start=2, b=2)]
        out = self.render([dict(pair[0], out=2), pair[1]], mixer=dict(buses=dict(music=dict(gainDb=-6))))
        self.level(out, .5, 1.5, -6.02)
        self.level(out, 2.5, 3.5, -18.06)
        # All the way: clip -1, track -2, bus -3, master -4.
        strips = dict(tracks=dict(A1=dict(gainDb=-2)), buses=dict(dialogue=dict(gainDb=-3), master=dict(gainDb=-4)))
        self.level(self.render([clip("a", "A1", "voice", gainDb=-1)], mixer=strips), 1, 2, -16.02)
        # Off: a bus, a track at the floor. The rest goes on.
        out = self.render(pair[:1] + [clip("b", "A2", "music")], mixer=dict(buses=dict(dialogue=dict(mute=True))))
        self.level(out, 1, 2, -12.04)
        self.assertEqual(self.peak(self.render(pair[:1], mixer=dict(tracks=dict(A1=dict(gainDb=-60)))), 0, 4), -200.)
        # Solo is for listening.
        out = self.render([clip("b", "A2", "music")], [lane("A1", solo=True), lane("A2")], dict(buses=dict(dialogue=dict(solo=True))))
        self.level(out, 1, 2, -12.04)
        # Hard right carries both sides, as the browser does it.
        for place in (dict(clip=1), dict(track=1)):
            out = self.render([clip("a", "A1", "voice", pan=place.get("clip", 0))], mixer=dict(tracks=dict(A1=dict(pan=place.get("track", 0)))) if "track" in place else None)
            self.assertLess(self.peak(out, 1, 2, 0), -140)
            self.level(out, 1, 2, 0, side=1)
        out = self.render([clip("a", "A1", "voice", pan=-.5)])
        self.level(out, 1, 2, db(.5 + .5 * math.cos(math.pi / 4)), side=0)
        self.level(out, 1, 2, db(.5 * math.sin(math.pi / 4)), side=1)

    def test_volume_points_follow_the_source(self):
        env = [dict(t=1, db=0), dict(t=2, db=-20), dict(t=3, db=-20)]
        out = self.render([clip("a", "A1", "voice", gainEnv=env)])
        self.level(out, .2, .8, -6.02)
        self.level(out, 1.499, 1.501, -16.02, .3)
        self.level(out, 2.2, 3.8, -26.02)
        # Trimmed by a second and twice as fast, the same words have the same level.
        out = self.render([clip("a", "A1", "voice", a=1, gainEnv=env, speed=2)], length=1.5)
        self.level(out, .6, 1.4, -26.02, .5)
        # A part of the video keeps the clock.
        self.level(self.render([clip("a", "A1", "voice", gainEnv=env)], start=2.2, length=1), .1, .9, -26.02)
        # Reversed: the loud start is now at the end.
        self.addCleanup(lambda: hooks._clocks.clear())
        hooks.timing(lambda c: c.get("rev"), lambda c: c["out"] - c["in"], lambda c, p: c["out"] - p, audio=lambda c, ctx: ["areverse"])
        out = self.render([clip("a", "A1", "voice", gainEnv=env, rev=True)])
        self.level(out, .2, 1.8, -26.02)
        self.level(out, 3.1, 3.8, -6.02)

    def test_fade_shapes_and_even_crossfade(self):
        for shape, want in (("linear", .5), ("equal", math.sqrt(.5)), ("s", .5), ("slow", .25)):
            out = self.render([clip("a", "A1", "voice", fadeIn=2, fadeInCurve=shape)])
            self.level(out, .999, 1.001, db(.5 * want), .15)
        # Two different sounds, a crossfade of one second: the power in the middle is that of the ends.
        clips = [clip("a", "A1", "voice", b=2.5, fadeOut=1, fadeOutCurve="equal"), clip("b", "A2", "voice", start=1.5, b=2.5, fadeIn=1, fadeInCurve="equal", pan=0)]
        gains = [[route.curved("equal", str(x)) for x in (p, 1 - p)] for p in (0, .3, .5, 1)]
        for a, b in gains:
            self.assertAlmostEqual(sum(eval(v, dict(sin=math.sin, PI=math.pi)) ** 2 for v in (a, b)), 1)
        self.render(clips)

    def test_no_click_at_a_hard_cut(self):
        # Cut at the top of the wave: without softCuts it jumps from silence to full, with it it rises.
        hard = [clip("a", "A1", "music", start=1, a=.0025, b=1)]
        jump = lambda out, at: max(abs(out[i + 2] - out[i]) for i in range(int((at - .001) * SR) * 2, int((at + .001) * SR) * 2, 2))  # noqa: E731
        self.assertGreater(jump(self.render(hard), 1), .2)
        self.assertLess(jump(self.render(hard, mixer=dict(softCuts=True)), 1), .02)
        # A split leaves no hole.
        halves = [clip("a", "A1", "music", b=2), clip("b", "A1", "music", start=2, a=2)]
        plain, soft = self.render(halves), self.render(halves, mixer=dict(softCuts=True))
        self.assertLess(max(abs(a - b) for a, b in list(zip(plain, soft))[SR * 2:SR * 6]), 1e-5)

    def test_effects(self):
        def put(kind, name="voice", **params):
            return self.render([clip("a", "A1", name)], mixer=dict(tracks=dict(A1=dict(inserts=inserts.checked([dict(kind=kind, params=params)])))))
        self.level(put("eq", mid=6), 1, 3, 0)
        self.level(put("eq", low=-12, name="music", lowHz=400), 1, 3, -24, .6)
        self.level(put("highpass", freq=1000), 1, 3, -9.03)
        self.level(put("lowpass", freq=1000), 1, 3, -9.03)
        self.level(put("lowpass", name="music"), 1, 3, -12.04)
        self.assertLess(self.peak(put("hum", name="music"), 2, 3.5), -35, "100 Hz is the first overtone of 50 Hz mains")
        self.level(put("hum"), 1, 3, -6.02, .2)
        self.level(put("comp", threshold=-26), 2, 3, -18.9, .3)
        self.level(put("limit", ceiling=-12), 1, 3, -12, .2)
        self.level(put("gate", threshold=-3, range=-20, ratio=20), 2, 3, -26, .6)
        self.level(put("gate"), 2, 3, -6.02)
        self.level(put("deess", freq=8000, threshold=-40), 1, 3, -6.02, .3)
        self.assertLess(self.peak(put("deess", freq=2000, threshold=-60, ratio=20), 1, 3), -4.4)
        # Noise removal leaves what is loud and closes on what is under the line.
        self.level(put("denoise"), 1, 3, -6.02, .2)
        quiet = self.render([clip("a", "A1", "voice", gainDb=-50)], mixer=dict(tracks=dict(A1=dict(inserts=[dict(id="d", kind="denoise", params=dict(threshold=-40, amount=20))]))))
        self.level(quiet, 2, 3, -76, 1.5)

    def test_echo_and_reverb_ring_out(self):
        burst = [clip("a", "A1", "burst", b=1.1)]  # the clip ends with the sound
        def put(kind, **params):  # noqa: E306
            return self.render(burst, mixer=dict(buses=dict(master=dict(inserts=[dict(id="x", kind=kind, params=params)]))))
        out = put("delay", time=500, feedback=50, mix=50)
        self.level(out, 1.02, 1.08, -6.02)
        self.level(out, 1.52, 1.58, -12.04)
        self.level(out, 2.02, 2.08, -18.06)
        self.assertLess(self.peak(out, 1.2, 1.45), -80)
        # Louder than full scale on the way, and nothing is cut off.
        loud = self.render([clip("a", "A1", "voice", gainDb=12)], mixer=dict(buses=dict(master=dict(gainDb=-12, inserts=[dict(id="x", kind="delay", params=dict(time=500, feedback=0, mix=50))]))))
        self.level(loud, 1, 3, -6.02 + db(1.5))
        out = put("reverb", time=1, mix=50)
        self.level(out, 1.02, 1.08, -6.02, 7)
        self.assertGreater(self.peak(out, 1.15, 1.3), -40)
        self.assertLess(self.peak(out, 2.4, 3), self.peak(out, 1.15, 1.3) - 20)
        self.assertNotEqual(out[int(1.2 * SR) * 2:int(1.25 * SR) * 2:2], out[int(1.2 * SR) * 2 + 1:int(1.25 * SR) * 2:2], "left and right differ")

    def test_bypass(self):
        plain = self.render([clip("a", "A1", "voice")])
        for kind in inserts.KINDS:
            out = self.render([clip("a", "A1", "voice", inserts=[dict(id="x", kind=kind, on=False)])])
            self.assertLess(max(abs(a - b) for a, b in zip(plain, out)), 1e-5, kind)

    def test_music_dips_under_a_line(self):
        clips = [clip("say", "A1", "voice", start=1, b=1), clip("song", "A2", "music")]
        settings = dict(db=8, lead=.08, hold=.2, release=.35)
        # Only the music is measured: the dialogue bus goes down to the floor behind the dip.
        out = self.render(clips, mixer=dict(duck=settings, tracks=dict(A1=dict(gainDb=-59.9))))
        self.level(out, .3, .9, -12.04)
        self.level(out, 1.02, 2.18, -20.04, .15)
        self.level(out, 2.7, 3.9, -12.04)
        self.assertEqual([(round(t, 2), v) for t, v in duck.curve(clips[:1], settings)], [(.92, 0), (1, -8), (2.2, -8), (2.55, 0)])
        # A later start keeps the place of the dip.
        self.level(self.render(clips, mixer=dict(duck=settings, tracks=dict(A1=dict(gainDb=-59.9))), start=1.5, length=2), .1, .6, -20.04, .15)

    def test_loudness_setting(self):
        want = dict(integrated=-14, true_peak=-1.5, lra=11)
        self.render([clip("a", "A1", "voice")], loudness=want)
        self.assertIn("loudnorm=I=-14:TP=-1.5", self.graph)
        self.render([clip("a", "A1", "voice")], mixer=dict(loudness=dict(lufs=-18, peak=-1)), loudness=want)
        self.assertIn("loudnorm=I=-18:TP=-1", self.graph)
        out = self.render([clip("a", "A1", "voice")], mixer=dict(loudness=dict(off=True)), loudness=want)
        self.assertNotIn("loudnorm", self.graph)
        self.level(out, 1, 2, -6.02)


class Rules(unittest.TestCase):
    def test_what_is_stored(self):
        row = fields.apply("clip", {}, dict(gainDb=-3, pan=0, inserts=[dict(kind="comp", params=dict(threshold=-20, ratio=5))], fadeInCurve="linear"))
        self.assertEqual(row, dict(gainDb=-3, inserts=[dict(id="fx1", kind="comp", params=dict(ratio=5))]))
        for bad in (dict(gainDb=30), dict(pan=2), dict(fadeInCurve="x"), dict(inserts=[dict(kind="x")]), dict(inserts=[dict(kind="comp", params=dict(ratio=99))]),
                    dict(gainEnv=[dict(t=1)]), dict(gainEnv=[dict(t=float("nan"), db=0)])):
            with self.assertRaises(ValueError, msg=bad):
                fields.apply("clip", {}, bad)
        self.assertEqual(fields.apply("sequence", {}, dict(audio=dict(tracks=dict(A=dict(gainDb=0)), buses=dict(music=dict(pan=0))))), {})
        for bad in (dict(buses=dict(other={})), dict(x=1), dict(buses=dict(master=dict(mute=True))), dict(duck=dict(db=8, bus="dialogue"))):
            with self.assertRaises(ValueError, msg=bad):
                fields.apply("sequence", {}, dict(audio=bad))

    def test_the_bus_nobody_chose(self):
        rows = dict(v=dict(kind="video"), s=dict(kind="audio"), o=dict(kind="audio", vo={}))
        for mid, want in (("v", "game"), ("s", "music"), ("o", "dialogue")):
            self.assertEqual(route.bus_of(lane("A"), [clip("a", "A", mid)], rows), want)
        self.assertEqual(route.bus_of(lane("A", bus="effects"), [clip("a", "A", "v")], rows), "effects")
        self.assertEqual(route.bus_of(lane("V", main=True), [], rows), "game")

    def test_dips_follow_cuts_and_do_not_pump(self):
        speech = dict(speech=dict(m=[[0, 1], [1.5, 2], [5, 6], [8, 9, 0]]))
        # Half a second between two lines is no reason to come up; a line left out is no dip.
        self.assertEqual(duck.spoken([clip("a", "A", "m", start=10, b=10)], {**duck.DEFAULTS, **speech}), [[10, 12], [15, 16]])
        # Cut in the middle of a line, twice as fast.
        self.assertEqual(duck.spoken([clip("a", "A", "m", start=0, a=5.5, b=8, speed=2)], {**duck.DEFAULTS, **speech}), [[0, .25]])

    def test_a_long_curve_stays_small(self):
        rows = [(i, -(i % 3)) for i in range(4000)]
        text = route.line(rows, "t", lambda v: format(v, ".12g"))
        depth = most = 0
        for ch in text:
            depth += (ch == "(") - (ch == ")")
            most = max(most, depth)
        self.assertLess(most, 40)

    def test_panel_and_export_know_the_same_effects(self):
        text = (Path(__file__).resolve().parents[2] / "ui" / "mixer.js").read_text(encoding="utf-8")
        node = shutil.which("node")
        if not node:
            self.skipTest("No Node.js on this PC")
        code = "const window={};" + text + ";process.stdout.write(JSON.stringify([Object.fromEntries(Object.entries(window.IMKMixer.KINDS).map(([k,[,p]])=>[k,Object.fromEntries(Object.entries(p).map(([n,d])=>[n,d.slice(1,4)]))])),window.IMKMixer.taps(11,.25,24,17,1.2),window.IMKMixer.CURVES.map(c=>c[0])]))"
        got = subprocess.run([node, "-"], input=code.encode(), capture_output=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.assertEqual(got.returncode, 0, got.stderr.decode()[-800:])
        kinds, taps, curves = __import__("json").loads(got.stdout)
        self.assertEqual(kinds, {k: {n: list(v) for n, v in p.items()} for k, p in inserts.KINDS.items()})
        self.assertEqual(curves, list(route.CURVES))
        for (a, x), (b, y) in zip(taps, inserts.taps(11, .25, 24, 17, 1.2)):
            self.assertAlmostEqual(a, b, places=9)
            self.assertAlmostEqual(x, y, places=9)


class Data:
    def __init__(self):
        self.docs, self.files = {}, {}
    def scope(self): return dict(kind="local", readOnly=False)  # noqa: E301,E704
    def get(self, key, **kw): return copy.deepcopy(self.docs.get(key))  # noqa: E301,E704
    def put(self, key, value, **kw): self.docs[key] = copy.deepcopy(value)  # noqa: E301,E704
    def items(self, prefix=""): return {k: copy.deepcopy(v) for k, v in self.docs.items() if k.startswith(prefix)}  # noqa: E301,E704
    def delete(self, key): self.docs.pop(key, None)  # noqa: E301,E704
    def put_file(self, path, raw): self.files[path] = bytes(raw)  # noqa: E301,E704
    def get_file(self, path): return self.files.get(path)  # noqa: E301,E704


class Tools(unittest.TestCase):
    def setUp(self):
        api = types.SimpleNamespace(data=Data(), plugin_id="fixture", changeset=types.SimpleNamespace(record=lambda **kw: None))
        self.core = contracts.Core(api)
        self.pid = contracts.build(api, self.core)["imk_project_create"]("Mix")["item"]["id"]
        self.edit, self.media = edit.build(api, self.core), media.build(api, self.core)
        self.tools = audio.build(api, self.core, {**self.edit, **self.media})

    def call(self, name, **kw):
        out = self.tools["imk_audio_" + name](project_id=self.pid, **kw)
        self.assertTrue(out["ok"], out)
        return out

    def add(self, mid, raw, seconds):
        sha = hashlib.sha256(raw).hexdigest()
        aid = self.media["imk_asset_begin"](self.pid, mid, "audio/wav", len(raw), sha)["item"]["id"]
        self.media["imk_asset_putchunk"](aid, 0, base64.b64encode(raw).decode(), sha)
        self.assertTrue(self.media["imk_asset_commit"](aid)["ok"])
        rev = lambda: self.core.get_project(self.pid)["revision"]  # noqa: E731
        self.assertTrue(self.media["imk_media_put"](self.pid, mid, dict(asset_ref=aid, name=mid, kind="audio", duration=seconds), rev())["ok"])

    def place(self, *rows):
        def put(doc):
            doc["video"]["lanes"] = [lane("V1", main=True)] + [lane(r["track"]) for r in rows]
            doc["video"]["clips"] = [{**export_audio.CLIP_DEFAULTS, **r} for r in rows]
            return doc
        self.assertTrue(self.core.mutate(self.pid, self.core.get_project(self.pid)["revision"], "test", put)["ok"])

    def test_strips(self):
        self.add("m", tone(100, .2, 1, 16000), 1)
        self.place(clip("a", "A1", "m", b=1))
        self.assertEqual(self.call("set", target="music", gain_db=-6)["audio"], dict(buses=dict(music=dict(gainDb=-6))))
        self.call("set", target="A1", pan=.5, bus="effects", mute=True, effects=[dict(kind="comp")])
        got = self.call("mix")
        self.assertEqual((got["buses"]["music"], got["tracks"][1]["bus"], got["tracks"][1]["muted"], got["tracks"][1]["pan"]), (dict(gainDb=-6), "effects", True, .5))
        self.assertIn("comp", got["effects"])
        self.call("set", target="music", gain_db=0)
        self.assertNotIn("buses", self.call("set", soft_cuts=True)["audio"])
        for bad in (dict(target="nope", gain_db=1), dict(target="music", gain_db=99), dict(gain_db=1), dict(target="master", mute=True), dict(target="A1", bus="x")):
            self.assertFalse(self.tools["imk_audio_set"](project_id=self.pid, **bad)["ok"], bad)
        self.call("set", target="A1", pan=0, effects=[])
        self.assertNotIn("audio", self.core.get_project(self.pid)["video"]["seqs"][0] if not self.call("set", soft_cuts=False)["audio"] else {"audio": 1})

    @unittest.skipUnless(FFMPEG, "No FFmpeg on this PC")
    def test_duck_listens_once(self):
        self.add("say", tone(300, .3, 4, 16000, on=[(1, 1.5), (3, 3.4)]), 4)
        self.add("song", tone(100, .3, 4, 16000), 4)
        self.place(clip("a", "A1", "say"), clip("b", "A2", "song"))
        self.assertIn("dialogue", self.tools["imk_audio_duck"](project_id=self.pid)["error"])
        self.call("set", target="A1", bus="dialogue")
        with mock.patch.object(engines, "ffmpeg", lambda: FFMPEG):
            got = self.call("duck")
        self.assertEqual(got["count"], 2, got["dips"])
        for (a, b), (x, y) in zip(got["dips"], ((1, 1.5), (3, 3.4))):
            self.assertAlmostEqual(a, x, delta=.05)
            self.assertAlmostEqual(b, y, delta=.05)
        with mock.patch.object(duck, "listen", side_effect=AssertionError("asked again")):
            self.assertEqual(self.call("duck", db=12)["audio"]["duck"]["db"], 12)
        self.assertNotIn("audio", self.call("duck", on=False)["audio"])

    def test_crossfade(self):
        self.add("m", tone(100, .2, 4, 16000), 4)
        self.place(clip("a", "A1", "m", b=3), clip("b", "A2", "m", start=2, b=4))
        self.assertEqual(self.call("crossfade", first_clip="b", second_clip="a")["seconds"], 1)
        a, b = self.core.get_project(self.pid)["video"]["clips"]
        self.assertEqual((a["fadeOut"], a["fadeOutCurve"], b["fadeIn"], b["fadeInCurve"]), (1, "equal", 1, "equal"))


if __name__ == "__main__":
    unittest.main()
