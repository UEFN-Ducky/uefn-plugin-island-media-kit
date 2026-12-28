"""Ramps, reverse, freeze and repeats: the clip's length is the integral of its ramp, the panel's clock and the export's
are the same one, every exported frame is the right one, sound lands where its picture is, and recordings of
different frame rates stay in sync."""
import copy
from fractions import Fraction
import glob
import importlib
import json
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
import wave

ROOT = Path(__file__).resolve().parents[2]
pkg = types.ModuleType("retime_checks")
pkg.__path__ = [str(ROOT / "backend")]
sys.modules["retime_checks"] = pkg
retime = importlib.import_module("retime_checks.retime")
clock = importlib.import_module("retime_checks.retime.clock")
filters = importlib.import_module("retime_checks.retime.filters")
rates = importlib.import_module("retime_checks.retime.rates")
hooks = importlib.import_module("retime_checks.render.hooks")
graphmod = importlib.import_module("retime_checks.render.graph")
timing = importlib.import_module("retime_checks.edit.export_timing")
tl = importlib.import_module("retime_checks.edit.timeline")
contracts = importlib.import_module("retime_checks.contracts")
features = importlib.import_module("retime_checks.features")

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
FFMPEG = next(iter(sorted(glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "UEFN-Ducky", "tools", "ffmpeg", "*", "ffmpeg.exe")))), "") or shutil.which("ffmpeg")
SR, W, H = 48000, 32, 32
SLOW = [dict(t=1, v=1, e="smooth"), dict(t=1.7, v=.3, e="smooth"), dict(t=2.3, v=.3, e="smooth"), dict(t=3, v=1)]
CASES = [dict(ramp=SLOW), dict(ramp=SLOW, rev=True), dict(rev=True, speed=.5), dict(hold=[dict(t=2, d=1)]), dict(ramp=SLOW, hold=[dict(t=2, d=1)]),
         dict(rev=True, ramp=SLOW, hold=[dict(t=2, d=1), dict(t=1, d=.5)]), dict(ramp=[dict(t=1, v=2, e="hold"), dict(t=2, v=.5)]),
         dict(ramp=[dict(t=0, v=.5), dict(t=4, v=2)], speed=2)]


def clip(**kw):
    return {"id": "a", "mediaId": "m", "track": "V1", "start": 0, "in": 0, "out": 4, "speed": 1, **kw}


def run(args, **kw):
    done = subprocess.run([FFMPEG, "-nostdin", "-v", "error", *map(str, args)], capture_output=True, timeout=180, creationflags=NO_WINDOW, **kw)
    if done.returncode:
        raise AssertionError(done.stderr.decode(errors="replace")[-3000:])
    return done.stdout


class Clock(unittest.TestCase):
    def test_a_plain_clip_keeps_the_plain_clock(self):
        self.assertIsNone(hooks.clock_of(clip(speed=2)))
        self.assertIsNone(hooks.clock_of(clip(kind="text", rev=True)))
        self.assertEqual(timing.length(clip(speed=2)), 2)

    def test_length_is_the_integral_of_the_ramp(self):
        self.assertAlmostEqual(clock.length(clip(out=1, ramp=[dict(t=0, v=1), dict(t=1, v=2)])), math.log(2), 12)
        for case in CASES:
            c, n = clip(**case), 40000
            step = (c["out"] - c["in"]) / n
            whole = sum(step / clock.speed_at(c, c["in"] + (i + .5) * step) for i in range(n)) + sum(h["d"] for h in c.get("hold", []))
            self.assertAlmostEqual(clock.length(c), whole, 3)
            self.assertAlmostEqual(tl.length(c), clock.length(c), 12)

    def test_source_and_time_are_opposites(self):
        for case in CASES:
            c = clip(**case)
            for i in range(201):
                s = c["in"] + 4 * i / 200
                self.assertAlmostEqual(clock.source(c, clock.when(c, s)), s, 6)
        c = clip(hold=[dict(t=2, d=1)])
        self.assertEqual([round(clock.source(c, p), 6) for p in (1.5, 2.5, 3.5)], [1.5, 2, 2.5])
        self.assertEqual(clock.rate(c, 2.5), 0)

    def test_the_parts_of_a_cut_play_what_the_whole_played(self):
        for case in CASES:
            c = clip(**case)
            whole = clock.length(c)
            for part in (.2, .45, .5, .8):
                p = whole * part
                one, two = (dict(c, **patch) for patch in clock.cut(c, p))
                self.assertAlmostEqual(clock.length(one) + clock.length(two), whole, 2)
                for i in range(1, 20):
                    q = whole * i / 20
                    if abs(q - p) > .02:
                        self.assertAlmostEqual(clock.source(one, q) if q < p else clock.source(two, q - p), clock.source(c, q), delta=.01)

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_panel_has_the_same_clock(self):
        cases = [clip(**case) for case in CASES]
        code = ("const w={};new Function('window',require('fs').readFileSync(process.argv[1],'utf8'))(w);const R=w.IMKRetime;"
                "console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0,'utf8')).map(c=>{const L=R.length(c);"
                "return[L,...[.03,.2,.41,.5,.66,.97].map(f=>[R.source(c,L*f),R.rate(c,L*f)])]})))")
        done = subprocess.run(["node", "-e", code, str(ROOT / "ui/retime.js")], input=json.dumps(cases), capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW)
        self.assertEqual(done.returncode, 0, done.stderr)
        for c, (length, *points) in zip(cases, json.loads(done.stdout)):
            self.assertAlmostEqual(clock.length(c), length, 9)
            for f, (s, v) in zip((.03, .2, .41, .5, .66, .97), points):
                self.assertAlmostEqual(clock.source(c, length * f), s, 8)
                self.assertAlmostEqual(clock.rate(c, length * f), v, 7)


class Fields(unittest.TestCase):
    def patch(self, **kw):
        state = dict(lanes=[dict(id="V1", main=True)], media=[dict(id="m", kind="video", duration=10)], clips=[clip()])
        tl.clip_patch(state, "a", kw)
        return state["clips"][0]

    def test_checked_and_defaults_not_stored(self):
        self.assertEqual(self.patch(ramp=[dict(t=3, v=1, e="linear"), dict(t=1.00004, v=.3, e="smooth")])["ramp"], [dict(t=1, v=.3, e="smooth"), dict(t=3, v=1)])
        self.assertEqual({k: v for k, v in self.patch(rev=False, ramp=[], hold=[], sampling="sharp").items() if k not in clip()}, {})
        for bad in (dict(ramp=[dict(t=1, v=1)]), dict(ramp=[dict(t=1, v=0), dict(t=2, v=1)]), dict(ramp=[dict(t=1, v=1), dict(t=1, v=2)]), dict(hold=[dict(t=1, d=0)]),
                    dict(sampling="best"), dict(rev="yes"), dict(hold=[dict(t=1, d=float("nan"))])):
            with self.subTest(bad), self.assertRaises(ValueError):
                self.patch(**bad)


@unittest.skipUnless(FFMPEG, "needs FFmpeg")
class Export(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.dir.cleanup)
        folder = Path(cls.dir.name)
        # Every frame has its number as its brightness; a 1 kHz click sounds at every half second.
        cls.videos = {}
        for fps in ("30", "60", "24", "30000/1001"):
            seconds = 4
            count = int(Fraction(fps) * seconds)
            raw = b"".join(bytes([20 + n * 230 // count] * (W * H * 3)) for n in range(count))
            path = folder / ("v" + fps.replace("/", "_") + ".nut")
            run(["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H), "-r", fps, "-i", "pipe:0", "-c:v", "rawvideo", "-y", path], input=raw)
            cls.videos[fps] = path
        cls.clicks = folder / "clicks.wav"
        cls.sound(cls.clicks, lambda t: math.sin(2 * math.pi * 1000 * t) * .5 if t >= .25 and (t - .25) % .5 < .02 else 0)
        cls.tone = folder / "tone.wav"
        cls.sound(cls.tone, lambda t: math.sin(2 * math.pi * 440 * t) * .5)

    @staticmethod
    def sound(path, at):
        with wave.open(str(path), "wb") as out:
            out.setnchannels(2)
            out.setsampwidth(2)
            out.setframerate(SR)
            out.writeframes(b"".join(struct.pack("<hh", *[int(32000 * at(i / SR))] * 2) for i in range(4 * SR)))

    def frames(self, clips, fps="30", start=0, seconds=None, media=("30",)):
        """The brightness of every exported frame."""
        seconds = seconds or max(tl.end(c) for c in clips) - start
        rows = [dict(id="m" + (str(i) if i else ""), kind="video", w=W, h=H, fps=rate, has_audio=False) for i, rate in enumerate(media)]
        request = dict(output=dict(width=W, height=H, fps=fps, container="webm"), range=dict(start=start, duration=seconds), media=rows,
                       sequence=dict(lanes=[dict(id="V1")], clips=clips))
        plan = graphmod.compile_graph(request, {m["id"]: str(self.videos[m["fps"]]) for m in rows})
        last = len(clips) - 1
        graph = plan["filter_complex"].rsplit(";", 1)[0] + ";[aout]anullsink;[mix%d]trim=end_frame=%d,format=rgb24[vout]" % (last, plan["frame_count"])
        raw = run([*plan["input_arguments"], "-filter_complex", graph, "-map", "[vout]", "-an", "-f", "rawvideo", "pipe:1"])
        self.assertEqual(len(raw), plan["frame_count"] * W * H * 3)
        return [raw[i * W * H * 3 + (W * (H // 2) + W // 2) * 3] for i in range(plan["frame_count"])]

    def number(self, value, fps="30"):
        return round((value - 20) * int(Fraction(fps) * 4) / 230 + .49)

    def right(self, got, c, start=0, fps="30"):
        """Each frame shows the source frame on screen at its time."""
        for i, value in enumerate(got):
            if i == len(got) - 1 and clock.length(c) * float(Fraction(fps)) % 1:
                continue   # the export ends any clip that is not whole frames long on an empty one
            t = start + i / Fraction(fps) - c["start"]
            s = clock.source(c, float(t))
            low, high = (max(0, min(119, math.floor(s * 30 + d))) for d in (-.02, .02))
            self.assertIn(self.number(value), range(low, high + 1), (i, float(t), s, value))

    def test_every_frame_is_the_right_one(self):
        for case in CASES:
            with self.subTest(case):
                c = clip(**case)
                self.right(self.frames([c]), c)

    def test_the_picture_held_under_a_transition_is_the_last_one_played(self):
        for case in (dict(rev=True), dict(hold=[dict(t=2, d=1)], out=2.5), dict(ramp=SLOW), {}):
            with self.subTest(case):
                one = clip(**case)
                end = hooks.clip_length(one)
                two = clip(id="b", start=end, trans="cross", transDur=.5, out=1)
                got = self.frames([one, two], start=max(0, end - .5), seconds=1)
                self.assertAlmostEqual(self.number(got[15]), hooks.source_at(one, end) * 30, delta=2.1)

    def test_a_part_of_the_timeline_from_the_middle_of_the_clip(self):
        for case in (dict(ramp=SLOW, start=1), dict(rev=True, ramp=SLOW, start=1, **{"in": 1.5}), dict(hold=[dict(t=2, d=1)], start=1, **{"in": 1.2})):
            with self.subTest(case):
                c = clip(**case)
                self.right(self.frames([c], start=2.5, seconds=1), c, start=2.5)

    def test_many_points_and_other_rates(self):
        ramp = [dict(t=round(.1 + i * .19, 2), v=.5 + (i % 3) * .6, e="smooth") for i in range(20)]
        c = clip(ramp=ramp)
        self.right(self.frames([c]), c)
        self.right(self.frames([c], fps="60"), c, fps="60")

    def test_blend_and_flow_make_pictures_in_between(self):
        plain = self.frames([clip(speed=.25, out=1, sampling="sharp")])
        for how in ("blend", "flow"):
            got = self.frames([clip(speed=.25, out=1, sampling=how)])
            self.assertEqual(len(got), len(plain))
            self.assertGreater(len(set(got)), len(set(plain)))
            self.assertTrue(all(abs(a - b) <= 4 for a, b in zip(got, plain)), (got, plain))
        self.assertEqual(filters.blended(clip(sampling="blend", hold=[dict(t=1, d=1)])), "sharp")

    def pcm(self, c, source, start=0, seconds=None):
        audio = importlib.import_module("retime_checks.media.export_audio")
        seconds = seconds or clock.length(c) - start
        count = round(seconds * SR)
        request = dict(range=dict(start=start), media=[dict(id="m", kind="audio", has_audio=True, audio_channels=2)], sequence=dict(lanes=[dict(id="V1")], clips=[c]))
        plan = audio.compile_audio(request, {"m": 0}, count, count / SR)
        raw = run(["-i", source, "-filter_complex", ";".join(plan["graph"]), "-map", "[aout]", "-f", "s16le", "pipe:1"])
        self.assertEqual(len(raw), count * 4)
        return [v[0] for v in struct.iter_unpack("<hh", raw)]

    def test_sound_lands_where_its_picture_is(self):
        for case in CASES:
            with self.subTest(case):
                c = clip(**case)
                got = self.pcm(c, self.clicks)
                for n in range(8):
                    middle = clock.when(c, .26 + n * .5)
                    low, high = max(0, int((middle - .3) * SR)), int((middle + .3) * SR)
                    near = [(abs(v), i) for i, v in enumerate(got[low:high]) if abs(v) > 4000]
                    self.assertTrue(near, (n, middle))
                    # The loudest stretch around the time the click should sound; other clicks may be in the window too.
                    self.assertLess(min(abs(low + i - middle * SR) for _, i in near) / SR, .02, (n, middle))

    def test_a_freeze_is_silent_and_the_pitch_stays(self):
        got = self.pcm(clip(hold=[dict(t=2, d=1)]), self.tone)
        self.assertLess(max(map(abs, got[int(2.02 * SR):int(2.98 * SR)])), 40)
        self.assertGreater(max(map(abs, got[int(3.1 * SR):int(3.2 * SR)])), 8000)
        for case in (dict(speed=.5, rev=True), dict(ramp=[dict(t=0, v=.4), dict(t=4, v=1.6)])):
            got = self.pcm(clip(**case), self.tone)
            part = got[SR // 2:SR // 2 + SR * 2]
            crossings = sum((a < 0) != (b < 0) for a, b in zip(part, part[1:]))
            self.assertAlmostEqual(crossings / 4, 440, delta=9)
            # No click where one stretch of sound meets the next.
            self.assertLess(max(abs(a - b) for a, b in zip(part, part[1:])), 2600)

    def test_a_30_and_a_60_fps_recording_stay_in_sync_after_a_minute(self):
        clips = [clip(id="c%d" % i, mediaId="m1" if i % 2 else "m", start=i * 4) for i in range(16)]
        fps = rates.output_rate(["30", "60"])
        self.assertEqual(fps, "60")
        got = self.frames(clips, fps=fps, media=("30", "60"), start=56, seconds=8)
        for i, value in enumerate(got):
            source = "30" if i < 240 else "60"
            self.assertAlmostEqual(self.number(value, source) / int(source), (i % 240) / 60, delta=1 / int(source) + .02)
        # 24 and 29.97 on a 30 fps video.
        for rate in ("24", "30000/1001"):
            got = self.frames([clip()], media=(rate,))
            for i, value in enumerate(got[:118]):
                self.assertAlmostEqual(self.number(value, rate) / float(Fraction(rate)), i / 30, delta=1 / float(Fraction(rate)) + .02)

    def test_too_long_to_turn_around_is_said_before_the_export(self):
        ctx = hooks.Context(prefix="x", origin=0, extent=600, length=600, local=0, fps=Fraction(60), w=1920, h=1080, num=lambda v: format(float(v), ".12g"), media=dict(kind="video", w=1920, h=1080))
        with self.assertRaisesRegex(ValueError, "too long to export"):
            filters.video(clip(out=600, rev=True), ctx)


class Rates(unittest.TestCase):
    def test_one_rate_is_kept_and_several_get_the_highest(self):
        self.assertEqual(rates.output_rate(["30000/1001"]), "30000/1001")
        self.assertEqual(rates.output_rate(["24", "30000/1001"]), "30000/1001")
        self.assertEqual(rates.output_rate(["60000/1001", "30", "2983/100"]), "60000/1001")
        self.assertEqual(rates.output_rate(["2983/100", "24"]), "30000/1001")   # a phone's average
        self.assertEqual(rates.output_rate(["2983/100"]), "30000/1001")   # no MP4 can say 29.83 exactly
        self.assertEqual(rates.output_rate(["2983/100"], kind="prores"), "30000/1001")
        self.assertEqual([rates.output_rate([v]) for v in ("144", "15", "14401/100", "1507/100")], ["144", "15", "144", "15"])
        self.assertEqual(rates.output_rate([]), "30")
        self.assertEqual(rates.output_rate(["60", "30"], "24"), "24")
        with self.assertRaises(ValueError):
            rates.output_rate(["30"], "31")

    def test_an_export_asks_for_the_rate(self):
        spec = importlib.import_module("retime_checks.render.spec")

        def fps(kind, *sources, **seq):
            media = [dict(id="m%d" % i, kind="video", asset_ref="a%d" % i, fps=v) for i, v in enumerate(sources)]
            clips = [clip(id="c%d" % i, mediaId=m["id"], start=4 * i) for i, m in enumerate(media)]
            row = dict(id="s", clips=clips, lanes=[dict(id="V1")], **seq)
            return spec.make_request(dict(id="p", revision=1, video=dict(seqs=[row], media=media)), "s", kind)["output"]["fps"]
        self.assertEqual((fps("mp4", "30000/1001"), fps("mp4", "30", "60"), fps("mp4", "30", "60", fps="30")), ("30000/1001", "60", "30"))
        self.assertEqual((fps("webm", "60"), fps("webm", "60", fps="60"), fps("prores", "60")), ("30", "60", "60"))
        with self.assertRaisesRegex(ValueError, "Epic wants"):
            fps("prores", "30", "60")

    def test_epic_keeps_its_own_check(self):
        self.assertEqual(rates.output_rate(["60"], kind="prores"), "60")
        self.assertEqual(rates.output_rate(["60"], "60", kind="prores"), "60")
        for sources, chosen in ((["30", "60"], ""), (["60"], "30")):
            with self.assertRaisesRegex(ValueError, "Epic wants"):
                rates.output_rate(sources, chosen, kind="prores")


class Data:
    def __init__(self):
        self.docs = {}
    def scope(self): return dict(kind="local", readOnly=False)
    def get(self, key, **kw): return copy.deepcopy(self.docs.get(key))
    def put(self, key, value, **kw): self.docs[key] = copy.deepcopy(value)
    def items(self, prefix=""): return {k: copy.deepcopy(v) for k, v in self.docs.items() if k.startswith(prefix)}
    def delete(self, key): self.docs.pop(key, None)


class Tools(unittest.TestCase):
    def setUp(self):
        api = types.SimpleNamespace(data=Data(), plugin_id="fixture", changeset=types.SimpleNamespace(record=lambda **kw: None))
        self.core = contracts.Core(api)
        self.pid = contracts.build(api, self.core)["imk_project_create"]("Ride")["item"]["id"]
        self.tools = retime.build(api, self.core, {})

        def fill(doc):
            video = doc["video"]
            if not video.get("seqs"):
                video = doc["video"] = tl.normalize_video(video)
            video["media"] = [dict(id="m", kind="video", duration=10, fps="30"), dict(id="n", kind="video", duration=10, fps="60000/1001")]
            state = dict(clips=[clip(link="x"), clip(id="s", track="A1", link="x"), clip(id="b", mediaId="n", start=4), clip(id="t", track="T", start=5)],
                         lanes=[dict(id="V1", main=True), dict(id="A1"), dict(id="T", sync=True)], markers=[1, 3, 6])
            video.update(copy.deepcopy(state))
            next(q for q in video["seqs"] if q["id"] == video["seqCur"]).update(state)
            return doc
        assert self.core.mutate(self.pid, self.core.get_project(self.pid)["revision"], "test", fill)["ok"]

    def do(self, **kw):
        return self.tools["imk_clip_retime"](self.pid, "a", **kw)

    def state(self):
        video = self.core.get_project(self.pid)["video"]
        row = next(q for q in video["seqs"] if q["id"] == video["seqCur"])
        self.assertEqual((row["clips"], row["markers"]), (video["clips"], video["markers"]))
        return {c["id"]: c for c in video["clips"]}, video["markers"]

    def test_a_freeze_moves_everything_behind_it(self):
        made = self.do(freeze_at=2)
        self.assertTrue(made["ok"], made)
        self.assertAlmostEqual(made["length"], 5)
        clips, markers = self.state()
        self.assertEqual((clips["a"]["hold"], clips["s"]["hold"]), ([dict(t=2, d=1)],) * 2)
        self.assertEqual([round(clips[k]["start"], 4) for k in "bt"], [5, 6])
        self.assertEqual(markers, [1, 4, 7])
        self.assertTrue(self.do(reset=True)["ok"])
        clips, markers = self.state()
        self.assertNotIn("hold", clips["a"])
        self.assertEqual((round(clips["b"]["start"], 4), markers), (4, [1, 3, 6]))

    def test_curves_points_and_direction(self):
        made = self.do(curve_name="slow", at=2)
        self.assertTrue(made["ok"], made)
        self.assertEqual(made["before"], {})
        clips, markers = self.state()
        self.assertAlmostEqual(clock.speed_at(clips["a"], 2), .3)
        self.assertAlmostEqual(clips["b"]["start"], made["length"], 4)
        self.assertAlmostEqual(clock.source(clips["a"], markers[1]), 3, 3)
        made = self.do(reverse=True, ramp=[dict(at=0, speed=1), dict(at=1, speed=2, ease="jump")], sampling="flow")
        self.assertTrue(made["ok"], made)
        self.assertEqual([q["e"] for q in made["clip"]["ramp"]], ["smooth", "hold"])
        self.assertEqual(len(made["notes"]), 2)
        self.assertIn("ramp", made["before"])

    def test_repeats_back_and_forth(self):
        made = self.do(plays=3, ping_pong=True)
        self.assertTrue(made["ok"], made)
        clips = self.core.get_project(self.pid)["video"]["clips"]
        row = sorted((c for c in clips if c["track"] == "V1"), key=lambda c: c["start"])
        self.assertEqual([bool(c.get("rev")) for c in row], [False, True, False, False])
        self.assertEqual([round(c["start"], 4) for c in row], [0, 4, 8, 12])
        self.assertEqual(sum(c["track"] == "A1" for c in clips), 3)

    def test_what_is_refused_changes_nothing(self):
        before = self.core.get_project(self.pid)
        for bad in (dict(), dict(freeze_at=9), dict(curve_name="wild"), dict(ramp=[dict(at=1)]), dict(plays=99), dict(reverse=True, expected_revision=0)):
            with self.subTest(bad):
                self.assertFalse(self.do(**bad)["ok"])
        self.assertEqual(self.core.get_project(self.pid), before)

    def test_a_frame_rate_for_the_video(self):
        got = self.tools["imk_video_rate"](self.pid)
        self.assertEqual((got["fps"], got["mixed"], got["epic_ok"]), ("59.94", True, False))
        self.assertEqual([r["effect"] for r in got["sources"]], ["some frames show longer", "kept"])
        self.assertEqual(self.tools["imk_video_rate"](self.pid, fps="30")["fps"], "30")
        self.assertEqual(self.tools["imk_video_rate"](self.pid)["chosen"], "30")
        self.assertFalse(self.tools["imk_video_rate"](self.pid, fps="31")["ok"])
        self.tools["imk_video_rate"](self.pid, fps="")
        self.assertNotIn("fps", self.core.get_project(self.pid)["video"]["seqs"][0])

    def test_every_tool_registers_by_itself(self):
        self.assertIn("retime", features.LANES)
        self.assertTrue(all(name.startswith("imk_") and fn.__doc__ for name, fn in self.tools.items()))


if __name__ == "__main__":
    unittest.main()
