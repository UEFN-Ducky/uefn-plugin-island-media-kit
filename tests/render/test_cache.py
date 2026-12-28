"""An export made of kept parts shows the same frames as one made in one go, and only draws what changed. Real FFmpeg."""
import copy
from fractions import Fraction
import hashlib
import importlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = Path(__file__).resolve()
_spec = importlib.util.spec_from_file_location("cache_checks_tools", HERE.with_name("test_effects_blends.py"))
kit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(kit)
parts = importlib.import_module("render_checks.render.parts")
graph = importlib.import_module("render_checks.render.graph")
hooks = importlib.import_module("render_checks.render.hooks")
vp9 = importlib.import_module("render_checks.render.vp9")
for lane in ("transitions", "effects", "speech", "retime", "masks"):
    importlib.import_module("render_checks." + lane)
from PIL import Image, ImageDraw  # noqa: E402

HIDE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
W, H = 160, 90
MOV = ("prores_ks", ["-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le", "-tag:v", "apch", "-c:a", "pcm_s16le", "-movflags", "+faststart"])


def ff(*words):
    done = subprocess.run([kit.EXE, "-v", "error", "-y", *map(str, words)], capture_output=True, creationflags=HIDE)
    if done.returncode:
        raise AssertionError(done.stderr.decode(errors="replace")[-1500:])
    return done.stdout


def clip(ident, start, a, b, media="v", track="V1", **more):
    return {**graph.CLIP_DEFAULTS, "id": ident, "mediaId": media, "track": track, "start": start, "in": a, "out": b, **more}


class Cache(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.temp.name)
        for name, rate in (("v", "30"), ("n", "30000/1001"), ("s", "60")):
            ff("-f", "lavfi", "-i", "testsrc2=s=%dx%d:r=%s:d=45" % (W, H, rate), "-f", "lavfi", "-i", "sine=440:d=45", "-c:v", "mpeg4", "-q:v", "2", "-g", "24", "-c:a", "aac", cls.dir / (name + ".mp4"))
        Image.linear_gradient("L").resize((200, 120)).convert("RGB").save(cls.dir / "i.png")
        cls.paths = {m: cls.dir / (m + (".png" if m == "i" else ".mp4")) for m in "vnsi"}
        cls.media = [dict(id=m, kind="image" if m == "i" else "video", w=200 if m == "i" else W, h=120 if m == "i" else H, duration=45, has_audio=m != "i",
                          fps=dict(v="30", n="30000/1001", s="60").get(m), sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for m, p in cls.paths.items()]

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(dir=self.dir))
        self.drawn, self.why = [], []

    def request(self, clips, fps="30", container="mov", start=0., length=None, **sequence):
        ends = max(c["start"] + hooks.clip_length(c) for c in clips)
        length = length or ends - start
        output = dict(container=container, width=W, height=H, fps=fps, **({"lossless": True} if container == "webm" else {}))
        colors = {k: [0, 0, 0, 1] for k in ("bg", "fg", "blue", "red", "purple", "amber")}
        colors.update({"fg-inverse": [255, 255, 255, 1], "blue": [40, 90, 220, 1], "red": [200, 30, 30, 1], "purple": [150, 60, 200, 1], "amber": [240, 160, 20, 1]})
        texts = [c for c in clips if c.get("kind") == "text"]
        return dict(schema_version=1, output=output, range=dict(start=start, end=start + length, duration=length), media=self.media,
                    sequence=dict(lanes=[dict(id="T"), dict(id="V2"), dict(id="V1", main=True), dict(id="A")], clips=clips, **sequence),
                    render_context=dict(version=1, colors=colors, fonts=[], text_metrics=[dict(clip_id=c["id"], lines=[]) for c in texts]))

    def titles(self, request):
        """Stands in for the title painter, which needs a browser."""
        out = {}
        for c in request["sequence"]["clips"]:
            if c.get("kind") == "text":
                self.drawn.append(c["text"])
                path = self.folder / (hashlib.sha256(c["text"].encode()).hexdigest() + ".png")
                image = Image.new("RGBA", (W, H))
                ImageDraw.Draw(image).text((20, 30), c["text"], fill=(255, 255, 0, 255))
                image.save(path)
                out[c["id"]] = dict(path=str(path), width=W, height=H, metrics_basis="output-base", zoom=1., sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        return dict(resources=out, observations=[dict(clip_id=i) for i in out])

    def codecs(self, request):
        return [MOV] if request["output"]["container"] == "mov" else [("libvpx-vp9", vp9.arguments(request["output"], lossless=True) + ["-c:a", "libopus", "-b:a", "128k"])]

    def make(self, request, check=lambda: None, tell=lambda share: None, codecs=None, paths=None):
        out = self.folder / ("joined." + request["output"]["container"])
        return parts.make(request, paths or self.paths, self.folder, (kit.EXE, kit.PROBE), codecs or self.codecs(request), out, self.titles, check, tell, say=self.why.append), out

    def one_go(self, request):
        plan = graph.compile_graph(request, self.paths, text_resources=self.titles(request)["resources"])
        script, out = self.folder / "whole.txt", self.folder / ("whole." + request["output"]["container"])
        script.write_text(plan["filter_complex"], encoding="utf-8")
        ff(*plan["input_arguments"], "-/filter_complex", script, "-map", "[vout]", "-map", "[aout]", "-frames:v", plan["frame_count"], *self.codecs(request)[0][1],
           "-ar", "48000", "-ac", "2", "-fps_mode", "passthrough", out)
        return out

    def frames(self, path):
        raw, size = ff("-i", path, "-map", "0:v:0", "-fps_mode", "passthrough", "-pix_fmt", "gray", "-f", "rawvideo", "-"), W * H
        return [raw[n:n + size] for n in range(0, len(raw), size)]

    def facts(self, path):
        told = json.loads(subprocess.run([kit.PROBE, "-v", "error", "-show_entries", "stream=codec_name,codec_tag_string,profile,pix_fmt,width,height,color_space,color_range,"
                                          "color_primaries,color_transfer,r_frame_rate,avg_frame_rate,sample_rate,channels,nb_frames", "-of", "json", str(path)],
                                         capture_output=True, creationflags=HIDE).stdout)["streams"]
        return told

    def same(self, request, least=2):
        made, joined = self.make(request)
        self.assertIsNotNone(made, self.why)
        self.assertGreaterEqual(made["parts"], least)
        whole = self.one_go(request)
        a, b = self.frames(whole), self.frames(joined)
        self.assertEqual(len(a), len(b))
        wrong = [n for n, (x, y) in enumerate(zip(a, b)) if x != y and max(abs(p - q) for p, q in zip(x, y)) > 1]
        self.assertEqual(wrong, [], "frames that differ, of %d in %d parts" % (len(a), made["parts"]))
        plain = request["output"]["container"] == "mov"
        told = [[{k: v for k, v in s.items() if not (plain and s["codec_name"].startswith("pcm") and k == "nb_frames")} for s in self.facts(p)] for p in (whole, joined)]
        self.assertEqual(*told)
        if plain:
            # FFmpeg stops at the last picture and may leave out the last block of sound; the joined file has all of it.
            sound = [ff("-i", p, "-map", "0:a:0", "-f", "s16le", "-") for p in (whole, joined)]
            self.assertEqual(sound[0], sound[1][:len(sound[0])])
            self.assertLessEqual(len(sound[1]) - len(sound[0]), 1024 * 4)
            self.assertEqual(len(sound[1]) // 4, round(Fraction(len(a) * 48000) / Fraction(request["output"]["fps"])))
        return made

    # ---------- the same video ----------
    def test_one_long_recording(self):
        self.assertGreaterEqual(self.same(self.request([clip("a", 0, 3.4, 40.2)]))["parts"], 6)

    def test_cuts_transitions_fades_and_a_picture_on_top(self):
        self.same(self.request([
            clip("a", 0, 0, 8.5, fadeIn=1.), clip("b", 8.5, 12, 20, trans="cross", transDur=.6), clip("c", 16.5, 2, 9, trans="push", transDur=.5, transOut="cross", transOutDur=1.),
            clip("d", 23.5, 30, 37, trans="zoom", transDur=.7, fadeOut=.8),
            clip("p", 3.2, 0, 15, media="i", track="V2", scale=.4, x=20, opacity=.7, rot=12)]), least=4)

    def test_clips_that_start_between_frames(self):
        self.same(self.request([clip("a", 0, .0137, 9.0437), clip("b", 9.03, 11.111, 31.2), clip("o", 4.4567, 3.3, 14.1, track="V2", scale=.5, x=-20, y=10)]), least=3)

    def test_the_last_frame_of_clips_that_start_between_frames(self):
        # A picture and a recording that end between frames too, one of them where the video ends.
        self.same(self.request([clip("a", 0, 0, 8.0151), clip("b", 8.0151, 2, 21.0203), clip("o", 4.65139, 0, 9, media="i", track="V2", scale=.35)]), least=4)

    def test_a_fade_out_just_before_a_cut(self):
        rows = self.request([clip("a", 0, 0, 5.0151, fadeOut=.5), clip("b", 5.0151, 2, 24), clip("o", 3.0151, 0, 14, media="i", track="V2", scale=.35)])
        cutter = parts.Cutter(hooks.prepared(rows))
        self.assertFalse([n for n in cutter.cuts() if 0 < n - 5.0151 * 30 < cutter.lead])
        self.same(rows)

    def test_keyframes_effects_and_colours(self):
        self.same(self.request([clip("a", 1, 2, 24, exp=1.2, sat=1.4, temp=20, anim=[dict(t=0, x=-10), dict(t=6, x=12, rot=8, ease="inOut"), dict(t=14, scale=1.4), dict(t=20, opacity=.4)]),
                                clip("b", 0, 0, 20, media="i", track="V2", scale=.3, y=-25, effect="vignette")]), least=3)

    def test_speed_and_other_rates(self):
        self.same(self.request([clip("a", 0, 1, 31, speed=1.5), clip("b", 20, 2, 7, media="s")]), least=3)
        self.same(self.request([clip("n", 0, 0, 24.5, media="n")], fps="30000/1001"), least=3)
        self.same(self.request([clip("s", 0, 2.5, 22.5, media="s")], fps="60"), least=3)

    def test_native_effects_with_a_clock(self):
        rows = [clip("c%d" % n, n * 6, n, n + 6, effect=effect) for n, effect in enumerate(("shift", "glitch", "strobe", "pulse", "mirror", "blurIn", "glow"))]
        self.same(self.request([*rows, clip("o", 1.21, 0, 38, media="i", track="V2", scale=.3, x=30, rot=17)]), least=4)

    def test_a_chosen_bitrate_makes_longer_parts(self):
        rows = self.request([clip("a", 0, 0, 44)], container="mp4")
        self.assertEqual(len(parts.Cutter(rows).cuts()), 9)
        rows["output"]["video_bitrate"] = 4000000
        self.assertEqual(parts.Cutter(rows).cuts(), [0, 600, 1200])

    def test_a_range_and_a_lossless_webm(self):
        self.same(self.request([clip("a", 0, 0, 30)], start=2.5, length=20, container="webm"), least=3)

    def test_a_reverse_and_a_ramp_stay_whole(self):
        rows = self.request([clip("a", 0, 0, 7), clip("r", 7, 5, 11, rev=True), clip("b", 13, 20, 33)])
        cutter = parts.Cutter(hooks.prepared(rows))
        self.assertFalse([n for n in cutter.cuts() if 7 * 30 < n < 13 * 30])
        self.same(rows)

    def test_titles_and_captions(self):
        cues = [dict(id="c%d" % n, at=1000 + n * 2300, to=2900 + n * 2300, text="Words %d here" % n, w=[0, 500, 900]) for n in range(8)]
        self.same(self.request([clip("a", 0, 0, 21), clip("t", 2, 0, 9, media=None, track="T", kind="text", text="Hello", fadeIn=.5), clip("u", 14, 0, 3, media=None, track="T", kind="text", text="Bye")],
                               captions=dict(tracks=[dict(id="k", name="K", lang="", kind="import", show=True, style=dict(mode="word"), cues=cues)])), least=3)

    # ---------- what is made again ----------
    def test_a_changed_title_draws_only_its_part(self):
        def video(word):
            return self.request([clip("a", 0, 0, 30), clip("t", 11, 0, 2, media=None, track="T", kind="text", text=word), clip("u", 26, 0, 2, media=None, track="T", kind="text", text="End")])
        first, _ = self.make(video("One"))
        self.assertEqual((first["reused"], self.drawn), (0, ["One", "End"]))
        self.drawn.clear()
        shares = []
        second, joined = self.make(video("Two"), tell=shares.append)
        self.assertEqual((second["reused"], self.drawn), (first["parts"] - 1, ["Two"]))
        self.assertGreater(shares[0], .7, "kept parts count as done")
        self.assertEqual(shares, sorted(shares))
        self.assertEqual(self.frames(joined), self.frames(self.one_go(video("Two"))))
        self.assertEqual(self.make(video("One"))[0]["reused"], first["parts"])

    def test_a_clip_elsewhere_or_the_sound_changes_no_picture(self):
        base = [clip("a", 0, 0, 30)]
        count = self.make(self.request(base))[0]["parts"]
        louder = self.make(self.request([dict(base[0], volume=.3), clip("m", 0, 0, 30, track="A", media="n", muted=False)]))[0]
        self.assertEqual(louder["reused"], 0, "a picture was added below")
        quiet = self.make(self.request([dict(base[0], volume=.3)]))[0]
        self.assertEqual(quiet["reused"], count)
        added = self.make(self.request([clip("i", 1, 0, 2, media="i", track="V2", scale=.3), *base]))[0]
        self.assertEqual(added["reused"], count - 1)

    def test_a_stopped_export_goes_on(self):
        request = self.request([clip("a", 0, 0, 28)])
        class Cancel(Exception):
            pass
        done = []

        def check():
            if len(list((self.folder / "parts").glob("*.mov"))) - len(list((self.folder / "parts").glob("*.making.mov"))) >= 2:
                raise InterruptedError
        with self.assertRaises(InterruptedError):
            self.make(request, check=check)
        kept = [p.name for p in (self.folder / "parts").iterdir()]
        self.assertEqual(len(kept), 2, kept)
        made, joined = self.make(request)
        self.assertEqual(made["reused"], 2)
        self.assertEqual(self.frames(joined), self.frames(self.one_go(request)))
        del done, Cancel

    def test_another_source_file_or_setting_is_noticed(self):
        request = self.request([clip("a", 0, 0, 20)])
        count = self.make(request)[0]["parts"]
        changed = copy.deepcopy(request)
        next(m for m in changed["media"] if m["id"] == "v")["sha256"] = "0" * 64
        self.assertEqual(self.make(changed)[0]["reused"], 0)
        self.assertEqual(self.make(request, codecs=[("prores_ks", [*MOV[1][:2], "-qscale:v", "9", *MOV[1][2:]])])[0]["reused"], 0)
        self.assertEqual(self.make(request)[0]["reused"], count)

    def test_the_store_keeps_its_size(self):
        self.make(self.request([clip("a", 0, 0, 20)]))
        store = self.folder / "parts"
        old = sorted(store.glob("*.mov"))
        for n, path in enumerate(old):
            os.utime(path, (1000 + n, 1000 + n))
        parts.prune(store, limit=sum(p.stat().st_size for p in old[1:]))
        self.assertEqual(sorted(store.glob("*.mov")), old[1:])
        parts.prune(store, keep={old[1].name}, limit=0)
        self.assertEqual(sorted(store.glob("*.mov")), [old[1]])

    # ---------- when it stays one go ----------
    def test_what_can_not_be_divided(self):
        self.assertIsNone(self.make(self.request([clip("a", 0, 0, 12)]))[0], "short")
        grain = self.request([clip("a", 0, 0, 20, effect="grain")])
        self.assertIsNone(self.make(grain)[0], "grain changes with every frame before it")
        noisy = self.request([clip("a", 0, 0, 20, stab=dict(denoise=50))])
        self.assertIsNone(self.make(noisy)[0], "noise removal looks at the frames around")
        long = self.request([clip("a", 0, 0, 2), clip("b", 2, 0, 20, trans="cross", transDur=19.)])
        self.assertIsNone(self.make(long)[0], "one long transition")
        self.assertEqual(self.why, ["short"] + ["no safe place to divide"] * 3)

    def test_an_encoder_that_is_busy_for_a_moment_is_asked_again(self):
        request, real, calls = self.request([clip("a", 0, 0, 20)]), parts.run, []

        def busy(argv, *more, **named):
            calls.append(argv)
            return (1, b"No capable devices found") if len(calls) == 2 else real(argv, *more, **named)
        with mock.patch.object(parts, "run", busy), mock.patch.object(parts, "AGAIN", (.01, .01)):
            made, _ = self.make(request)
        self.assertEqual((made["encoder"], made["reused"], len(calls)), ("prores_ks", 0, made["parts"] + 2))
        with mock.patch.object(parts, "run", lambda *a, **k: (1, b"never")):
            self.assertIsNone(self.make(self.request([clip("a", 0, 1, 21)]))[0])

    def test_a_broken_encoder_or_a_wrong_file_falls_back(self):
        request = self.request([clip("a", 0, 0, 20)])
        broken = ("no_such", ["-c:v", "no_such", "-c:a", "pcm_s16le"])
        made, _ = self.make(request, codecs=[broken, MOV])
        self.assertEqual((made["encoder"], [a["ok"] for a in made["attempts"]]), ("prores_ks", [False, True]))
        self.assertIsNone(self.make(request, codecs=[broken])[0])
        victim = next((self.folder / "parts").glob("*.mov"))
        victim.write_bytes(victim.read_bytes()[:5000])
        made, out = self.make(request)
        self.assertTrue(made is None or self.frames(out) == self.frames(self.one_go(request)))
        self.assertIsNotNone(self.make(request)[0], "the damaged part is made again")

    def test_only_the_needed_footage_is_read(self):
        request = self.request([clip("a", 0, 0, 40, exp=1.1, anim=[dict(t=0, x=0), dict(t=40, x=5)])])
        ran = []
        real = parts.run
        with mock.patch.object(parts, "run", side_effect=lambda argv, *more, **named: (ran.append(argv), real(argv, *more, **named))[1]):
            self.assertIsNotNone(self.make(request)[0], self.why)
        seeks = [float(argv[argv.index("-ss") + 1]) for argv in ran[:-1] if "-ss" in argv]
        self.assertGreater(max(seeks), 25)

    def test_random_timelines(self):
        import random
        for seed in range(int(os.environ.get("IMK_CACHE_SEEDS", "3"))):
            dice, at, clips = random.Random(seed), 0., []
            while at < 24:
                span, speed = dice.uniform(1.5, 11), dice.choice((1, 1, 1, 2, .75))
                a = dice.choice((0, dice.uniform(0, 18), dice.randrange(400) / 30))
                clips.append(clip("c%d" % len(clips), round(at, 4), a, a + span * speed, media=dice.choice("vvsn"), speed=speed, trans=dice.choice(("none", "none", "cross", "wipe", "slide")),
                                  transDur=.4, fadeOut=dice.choice((0, 0, .5)), exp=dice.choice((1, 1.2)), scale=dice.choice((1, 1.3))))
                at += span + dice.choice((0, 0, .37))
            clips.append(clip("o", dice.uniform(1, 6), 0, 9, media="i", track="V2", scale=.35, x=dice.uniform(-30, 30)))
            with self.subTest(seed=seed):
                request = self.request(clips, fps=dice.choice(("30", "60", "30000/1001")))
                if self.make(request)[0]:
                    self.same(request)
                else:
                    self.assertEqual(self.why[-1:], ["no safe place to divide"])


class Exporting(unittest.TestCase):
    """The plugin's own export, from the project to the verified file."""

    def setUp(self):
        spec = importlib.util.spec_from_file_location("cache_checks_host", HERE.parents[1] / "e2e/harness.py")
        self.harness = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.harness)
        self.host = self.harness.Host()
        self.addCleanup(self.host.close)

    def test_a_second_export_uses_the_first(self):
        h, source = self.host, self.host.tmp / "take.mp4"
        ff("-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=22", "-f", "lavfi", "-i", "sine=330:d=22", "-c:v", "mpeg4", "-q:v", "3", "-c:a", "aac", source)
        pid = h.call("imk_project_create", name="Parts")["item"]["id"]
        seq = h.call("imk_project_get", project_id=pid)["item"]["video"]["seqCur"]
        linked = h.call("imk_media_link", project_id=pid, path=str(source))
        h.wait("imk_media_ingest_get", lambda out: out["item"]["status"] in ("completed", "failed"), job_id=linked["job"]["id"])
        place = lambda at: h.call("imk_timeline_apply", project_id=pid, sequence_id=seq, action="place_media", payload=dict(media_id=linked["item"]["id"], time=at), context={}, expected_revision=h.revision(pid))
        first = place(0)["selection"][0]

        def split(at):
            h.call("imk_timeline_apply", project_id=pid, sequence_id=seq, action="split", payload=dict(clip_ids=[first], time=at), context={}, expected_revision=h.revision(pid))

        def made():
            rows = [a for a in h.api.data.items("asset.").values() if (a.get("provenance") or {}).get("parts")]
            return max(rows, key=lambda a: a["created"])["provenance"]["parts"]
        split(19)
        last = next(c for c in h.call("imk_timeline_get", project_id=pid, sequence_id=seq)["item"]["clips"] if c["id"] != first)
        out = h.export(pid, seq, kind="mp4", resolution=480)
        before = made()
        self.assertGreaterEqual(before["count"], 3, before)
        self.assertEqual(before["reused"], 0)
        self.assertAlmostEqual(self.harness.probe(out)["duration"], 22, delta=.1)
        h.call("imk_timeline_apply", project_id=pid, sequence_id=seq, action="clip_patch", payload=dict(clip_id=last["id"], patch=dict(sat=0)), context={}, expected_revision=h.revision(pid))
        out = h.export(pid, seq, kind="mp4", resolution=480)
        after = made()
        self.assertEqual(after["count"], before["count"])
        self.assertGreaterEqual(after["reused"], before["count"] - 2, after)
        grey, colored = self.harness.frame_rgb(out, 20.5), ff("-ss", "5", "-i", out, "-frames:v", "1", "-vf", "scale=40:-2", "-pix_fmt", "rgb24", "-f", "rawvideo", "-")
        self.assertLess(max(grey) - min(grey), 6)
        self.assertGreater(max(max(colored[n:n + 3]) - min(colored[n:n + 3]) for n in range(0, len(colored), 3)), 100)


if __name__ == "__main__":
    unittest.main()
