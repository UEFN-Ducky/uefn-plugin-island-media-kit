"""Delivery: every rule has a source, Epic's modes stay apart, presets and size limits hold."""
import copy
import datetime
import importlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import unittest.mock

pkg = types.ModuleType("delivery_checks")
pkg.__path__ = [str(Path(__file__).resolve().parents[1])]
sys.modules["delivery_checks"] = pkg
delivery = importlib.import_module("delivery_checks.delivery")
platforms, presets = delivery.platforms, delivery.presets
STORE = {}
CORE = types.SimpleNamespace(safe_id=lambda v: v, data=types.SimpleNamespace(get=STORE.get, put=STORE.__setitem__))
TOOLS = delivery.build(None, CORE, {})

MASTER = dict(width=1920, height=1080, duration=24, fps=60, container="mov", video_codec="prores",
              audio_codec="pcm_s16le", channels=2, overlays=False, hud=False)


def find_ffmpeg():
    """(ffmpeg, ffprobe) of the installed app, or of this PC."""
    tools, end = Path(os.environ.get("LOCALAPPDATA") or "") / "Programs/UEFN Ducky/_internal/tools/ffmpeg", ".exe" if os.name == "nt" else ""
    pair = [str(tools / (n + end)) if (tools / (n + end)).is_file() else shutil.which(n) for n in ("ffmpeg", "ffprobe")]
    return pair if all(pair) else None


def severities(place, facts):
    return {f["rule"]: f["severity"] for f in platforms.check(place, facts)["findings"]}


class Rules(unittest.TestCase):
    def test_every_rule_names_its_source_and_says_if_it_was_read(self):
        for place in platforms.PLACES.values():
            self.assertTrue(place["rules"], place["id"])
            ids = [r["id"] for r in place["rules"]]
            self.assertEqual(len(ids), len(set(ids)), place["id"])
            for rule in place["rules"]:
                self.assertTrue(rule["source"].startswith("https://"), (place["id"], rule["id"]))
                self.assertIn(rule["level"], platforms.LEVELS)
                self.assertIn(rule["op"], platforms.OPS)
                self.assertEqual(rule["confirmed"], bool(rule["checked"]))
                if rule["checked"]:
                    datetime.date.fromisoformat(rule["checked"])
                if rule["op"] == "look":
                    self.assertTrue(rule["note"])
                else:
                    self.assertIn(rule["field"], platforms.LABELS)

    def test_places_point_at_real_presets(self):
        for place in platforms.PLACES.values():
            for preset in place["presets"]:
                self.assertIn(preset, presets.PRESETS)

    def test_social_presets_never_break_their_place(self):
        for place in platforms.PLACES.values():
            if place["group"] == "live":
                continue
            for ident in place["presets"]:
                p = presets.get(ident)
                facts = {k: p[k] for k in ("width", "height", "container", "video_codec", "audio_codec", "audio_rate", "channels")}
                blocked = [f for f in platforms.check(place["id"], facts)["findings"] if f["severity"] == "block"]
                self.assertEqual(blocked, [], (place["id"], ident))

    def test_kick_blocks_the_old_9000_kbps(self):
        stream = dict(video_codec="h264", rate_control="cbr", video_bitrate=9000000)
        self.assertEqual(severities("kick_live", stream), {"video_bitrate_max": "block"})
        self.assertTrue(platforms.check("kick_live", dict(stream, video_bitrate=8000000))["passed"])

    def test_shorts_length_and_shape(self):
        ok = dict(width=1080, height=1920, duration=180)
        self.assertTrue(platforms.check("youtube_shorts", ok)["passed"])
        self.assertEqual(severities("youtube_shorts", dict(ok, duration=181))["duration_max"], "block")
        self.assertEqual(severities("youtube_shorts", dict(ok, width=1920, height=1080))["aspect_max"], "block")

    def test_steam_asks_for_a_look(self):
        self.assertEqual(set(severities("steam", {}).values()), {"review"})

    def test_unmeasured_values_are_review_and_advice_is_a_suggestion(self):
        self.assertEqual(severities("tiktok", {})["bytes_max"], "review")
        self.assertEqual(severities("tiktok", {"container": "mov"})["container_in"], "suggestion")


class Epic(unittest.TestCase):
    def test_modes_are_apart(self):
        self.assertTrue(platforms.check("epic_discover", MASTER)["passed"])
        self.assertFalse(platforms.check("epic_gameplay", dict(MASTER, single_take=False, speed=1))["passed"])
        take = dict(MASTER, single_take=True, speed=1, hud=True, generated=False, extra_audio=False)
        self.assertTrue(platforms.check("epic_gameplay", take)["passed"])
        for change in (dict(speed=1.1), dict(overlays=True), dict(extra_audio=True), dict(generated=True), dict(hud=False)):
            self.assertFalse(platforms.check("epic_gameplay", dict(take, **change))["passed"], change)

    def test_legal_line_belongs_to_social_only(self):
        self.assertEqual(severities("epic_social", {"epic_line": False})["epic_line_is"], "block")
        self.assertEqual(severities("epic_discover", dict(MASTER, overlays=True))["overlays_is"], "block")
        self.assertEqual(platforms.CONFLICTS[0]["places"], ["epic_discover", "epic_social"])

    def test_review_copy_is_never_final(self):
        self.assertFalse(platforms.check("epic_review", {"final": True})["passed"])


class Presets(unittest.TestCase):
    def test_sizes(self):
        got = {p["id"]: (p["width"], p["height"], p["aspect"]) for p in presets.listing()}
        self.assertEqual(got["feed_portrait"], (1080, 1350, "4:5"))
        self.assertEqual(got["square"], (1080, 1080, "1:1"))
        self.assertEqual(got["tall_pin"], (1000, 1500, "2:3"))
        alpha = presets.get("transparent")
        self.assertEqual((alpha["codec_tag"], alpha["pixel_format"], alpha["alpha"]), ("ap4h", "yuva444p10le", True))
        self.assertTrue(presets.get("edit_master_stems")["stems"])

    def test_exportable_tells_the_truth(self):
        got = {p["id"]: p["exportable"] for p in presets.listing()}
        for ident in ("landscape_1080", "landscape_4k", "vertical", "feed_portrait", "square", "epic_discover", "review"):
            self.assertTrue(got[ident], ident)
        for ident in ("tall_pin", "cinematic", "transparent", "edit_master_stems", "message"):
            self.assertFalse(got[ident], ident)

    def test_size_budget(self):
        got = presets.size_budget(20000000, 30, 160000)
        self.assertEqual(got["video_bitrate"], 4906666)
        self.assertTrue(got["quality_ok"])
        small = presets.size_budget(20000000, 600, 160000)
        self.assertFalse(small["quality_ok"])
        self.assertTrue(presets.size_budget(20000000, small["longest_s"], 160000)["quality_ok"])

    def test_custom_values(self):
        self.assertEqual(presets.get("vertical", width=720, height=1280)["aspect"], "9:16")
        self.assertEqual(presets.get("square", width=1920, height=804)["aspect"], "custom")
        for bad in (dict(width=1001), dict(width=True), dict(codec="x")):
            with self.assertRaises(ValueError):
                presets.get("square", **bad)


class Tools(unittest.TestCase):
    def test_tools_answer_plain_data_and_refuse_bad_input(self):
        for name, fn in TOOLS.items():
            self.assertTrue(name.startswith("imk_") and fn.__doc__)
        json.dumps([TOOLS["imk_delivery_places"](), TOOLS["imk_delivery_presets"]()], allow_nan=False)
        self.assertEqual(TOOLS["imk_delivery_check"]("nowhere")["code"], "invalid_arguments")
        self.assertEqual(TOOLS["imk_delivery_presets"]("nope")["code"], "invalid_arguments")
        self.assertFalse(TOOLS["imk_delivery_size"](0, 10)["ok"])

    def test_rows_are_kept_and_bad_ones_refused(self):
        rows = TOOLS["imk_delivery_rows"]
        good = dict(place="tiktok", sequence_id="s", kind="mp4", resolution=1080)
        self.assertEqual(rows("p")["rows"], [])
        self.assertTrue(rows("p", [dict(good, extra=1)])["ok"])
        self.assertTrue(rows("p", texts=dict(title=" Near miss ", tags=""))["ok"])
        self.assertEqual(rows("p"), dict(ok=True, rows=[good], texts=dict(title="Near miss")))
        self.assertFalse(rows("p", texts=dict(title="x" * 201))["ok"])
        chosen = dict(good, fps=30, video_bitrate=8000000)
        self.assertEqual(rows("q", [chosen])["rows"], [chosen])
        self.assertEqual(rows("q", [dict(good, fps=0, video_bitrate=0)])["rows"], [good])
        self.assertEqual(rows("q", [dict(good, kind="webm", fps=29.97)])["rows"], [dict(good, kind="webm", fps=29.97)])
        for bad in ([dict(good, fps=241)], [dict(good, fps=True)], [dict(good, video_bitrate=5)], [dict(chosen, kind="webm")], [dict(good, kind="prores", fps=30)], [dict(good, place="nowhere")], [dict(good, kind="gif")], [dict(good, resolution=999)], [good, good], [1], "x"):
            self.assertFalse(rows("p", bad)["ok"], bad)
        self.assertEqual(rows("p")["rows"], [good])
        self.assertFalse(rows("")["ok"])

    def test_answers_are_copies(self):
        TOOLS["imk_delivery_places"]("steam")["places"][0]["rules"].clear()
        TOOLS["imk_delivery_places"]()["places"][0]["rules"].clear()
        self.assertTrue(platforms.PLACES["steam"]["rules"] and platforms.PLACES["youtube"]["rules"])


class Fit(unittest.TestCase):
    @unittest.skipUnless(find_ffmpeg(), "no FFmpeg on this PC")
    def test_a_real_export_at_another_rate_and_bitrate(self):
        pair = find_ffmpeg()
        listed = subprocess.run([pair[0], "-hide_banner", "-encoders"], capture_output=True, text=True, creationflags=delivery.fit._NO_WINDOW).stdout
        encoders = [n for n in importlib.import_module("delivery_checks.render.runtime").H264_ENCODERS if " " + n + " " in listed]
        with tempfile.TemporaryDirectory() as folder:
            folder, source = Path(folder), Path(folder) / "cache.mp4"
            for name in encoders:
                done = subprocess.run([pair[0], "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=60:d=4,noise=alls=20:allf=t",
                    "-f", "lavfi", "-i", "sine=d=4", *delivery.fit.h264_arguments(name, bitrate=20000000), "-c:a", "aac", str(source)], capture_output=True, creationflags=delivery.fit._NO_WINDOW)
                if done.returncode == 0:
                    break
            else:
                self.skipTest("no H.264 encoder works here")
            original = source.read_bytes()
            target = folder / "copy.mp4"
            real = delivery.fit.write(pair, encoders, source, target, 30, 3000000)
            self.assertEqual((real["audio_codec"], real["channels"]), ("aac", 1))
            self.assertEqual((real["width"], real["height"], round(real["fps"]), real["frames"]), (1280, 720, 30, 120))
            self.assertLess(real["video_bitrate"], 3000000 * 1.25)
            self.assertGreater(real["video_bitrate"], 3000000 * .5)
            self.assertEqual(source.read_bytes(), original, "the export stays as it is")
            # A stopped one ends in the middle and leaves nothing behind.
            stop = threading.Event()
            with self.assertRaises(InterruptedError):
                delivery.fit.write(pair, encoders, source, folder / "stopped.mp4", 24, 0, lambda v: stop.set(), stop)
            self.assertEqual(sorted(p.name for p in folder.iterdir()), ["cache.mp4", "copy.mp4"])
            # More frames than the recording has are refused with the reason.
            with self.assertRaisesRegex(ValueError, "only repeat"):
                delivery.fit.write(pair, encoders, target, folder / "up.mp4", 60, 0)


LOG = """[blackdetect @ 0x1] black_start:0 black_end:1.5 black_duration:1.5
[freezedetect @ 0x2] lavfi.freezedetect.freeze_start: 0
[freezedetect @ 0x2] lavfi.freezedetect.freeze_duration: 1.5
[freezedetect @ 0x2] lavfi.freezedetect.freeze_end: 1.5
[freezedetect @ 0x2] lavfi.freezedetect.freeze_start: 6
[silencedetect @ 0x3] silence_start: 2.5
[silencedetect @ 0x3] silence_end: 5 | silence_duration: 2.5
[Parsed_ebur128_1 @ 0x4] Summary:

  Integrated loudness:
    I:         -27.3 LUFS
    Threshold: -37.5 LUFS

  True peak:
    Peak:       -0.1 dBFS
"""


class Checks(unittest.TestCase):
    def test_log_becomes_findings_on_the_timeline(self):
        found, measured = delivery.batch.qc.read_log(LOG, 10, True, 100)
        self.assertEqual([(f["rule"], f.get("t")) for f in found], [("black", 100), ("frozen", 106), ("silence", 102.5), ("loudness", None), ("peak", None)])
        self.assertIn("4.0 s", found[1]["message"])
        self.assertEqual(measured, dict(loudness=-27.3, peak=-.1))
        silent, _ = delivery.batch.qc.read_log("silence_start: 0\nI: -70.0 LUFS", 10)
        self.assertEqual([f["rule"] for f in silent], ["no_sound"])

    def test_captions(self):
        qc, pack = delivery.batch.qc, delivery.batch.pack
        # The clip starts at 3 s with second 10 of the recording, so what is said at 11 s shows at 4 s.
        clips = [{"id": "c", "mediaId": "m", "track": "V1", "start": 3, "in": 10, "out": 20, "speed": 1}]
        tracks = [dict(id="a", name="Captions", lang="en", kind="verbatim", show=True, style={}, cues=[
            dict(id="1", m="m", s=11000, e=13000, text="Go left", w=[0, 500]), dict(id="2", at=7000, to=7600, text="This is far too long to be read in half a second", w=[0] * 11), dict(id="3", at=40000, to=41000, text="outside", w=[0])]),
            dict(id="b", name="Captions es", lang="es", kind="translation", of="a", show=False, style={}, cues=[dict(id="1", m="m", s=11000, e=13000, text="Izquierda", orig="Go left", w=[0])])]
        made, found = qc.captions(dict(clips=clips, lanes=[dict(id="V1", main=True)], captions=dict(tracks=tracks)), 2, 12)
        self.assertEqual([t["lang"] for t in made], ["en", "es"])
        self.assertIn("00:00:02,000 --> 00:00:04,000\nGo left", made[0]["srt"])
        self.assertTrue(made[1]["vtt"].startswith("WEBVTT"))
        self.assertNotIn("outside", made[0]["srt"])
        self.assertIn(("caption_fast", 7), [(f["rule"], f.get("t")) for f in found])
        self.assertIn(("caption_untranslated", None), [(f["rule"], f.get("t")) for f in found])
        self.assertEqual(qc.captions(dict(clips=[]), 0, 5), ([], []))
        self.assertEqual(pack.file_stem("Driving!", 42, "short A", 1080, 1920, "es"), "Driving_r042_short-A_es_1080x1920")

    def test_facts_from_the_edit(self):
        def facts(clips, **more):
            seq = dict(clips=[dict({"track": "V1", "mediaId": "m", "in": 0, "out": 5, "speed": 1}, **c) for c in clips], lanes=[dict(id="V1", main=True), dict(id="T"), dict(id="H", hide=True)], **more)
            return delivery.batch.qc.timeline_facts(dict(sequence=seq, media=[dict(id="m", kind="video")], range=dict(start=0, end=5)))
        plain = facts([dict(start=0)])
        self.assertEqual((plain["overlays"], plain["single_take"], plain["speed"], plain["extra_audio"]), (False, True, 1, False))
        text = dict(start=1, kind="text", track="T", text="This is not sponsored, endorsed, or administered by Epic Games, Inc.")
        self.assertTrue(facts([dict(start=0), text])["epic_line"])
        self.assertFalse(facts([dict(start=0), dict(text, track="H")])["overlays"])
        self.assertEqual(facts([dict(start=0, speed=2)])["speed"], 2)
        self.assertEqual(facts([dict(start=0, rev=True)])["speed"], 0)
        self.assertTrue(facts([dict(start=0), dict(start=9)])["single_take"], "outside the exported part")


@unittest.skipUnless(find_ffmpeg(), "no FFmpeg on this PC")
class Batch(unittest.TestCase):
    """The whole run on a real file; only the timeline export itself is replaced by a finished clip."""

    @classmethod
    def setUpClass(cls):
        cls.pair = find_ffmpeg()
        cls.temp = tempfile.TemporaryDirectory()
        cls.clip = Path(cls.temp.name) / "cache.mp4"
        quiet = dict(capture_output=True, creationflags=delivery.fit._NO_WINDOW)
        listed = subprocess.run([cls.pair[0], "-hide_banner", "-encoders"], text=True, **quiet).stdout
        for name in importlib.import_module("delivery_checks.render.runtime").H264_ENCODERS:
            # 1 s black, then movement; sound only in the first two seconds.
            if " " + name + " " in listed and subprocess.run([cls.pair[0], "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=360x640:r=30:d=5,drawbox=t=fill:c=black:enable='lt(t,1)'",
                    "-f", "lavfi", "-i", "sine=d=5:r=48000,volume=0:enable='gt(t,2)'", *delivery.fit.h264_arguments(name), "-c:a", "aac", "-ac", "2", str(cls.clip)], **quiet).returncode == 0:
                cls.encoders = [name]
                return
        raise unittest.SkipTest("no H.264 encoder works here")

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.docs, self.jobs, self.logs, self.hold = {"asset.a": dict(local_output_path=str(self.clip))}, {}, [], set()
        self.out = Path(tempfile.mkdtemp(dir=self.temp.name))
        # Said one second into the recording; its clip starts at 1 s, which is where the export starts.
        cues = [dict(id="1", m="m", s=1000, e=3000, text="Take the shortcut", w=[0, 400, 700])]
        lanes = [dict(id="V1", main=True)]
        self.project = dict(id="p", name="Driving", revision=42, video=dict(media=[dict(id="m", kind="video", fps="30", has_audio=True)], seqs=[
            dict(id=i, name=n, aspect="9:16", lanes=lanes, captions=dict(tracks=[dict(id="t", name="Captions", lang="es", kind="verbatim", show=False, style={}, cues=cues)]),
                 clips=[{"id": "c", "mediaId": "m", "track": "V1", "start": 1, "in": 0, "out": 5, "speed": 1}]) for i, n in (("a", "shortA"), ("b", "shortB"))]))
        self.docs["delivery.p"] = dict(texts=dict(title="Near miss", description="One second left."), rows=[
            dict(place="tiktok", sequence_id="a", kind="mp4", resolution=1080), dict(place="bluesky", sequence_id="a", kind="mp4", resolution=1080),
            dict(place="youtube_shorts", sequence_id="b", kind="mp4", resolution=1080)])
        self.core = types.SimpleNamespace(get_project=lambda pid: copy.deepcopy(self.project) if pid == "p" else None,
                                          data=types.SimpleNamespace(get=lambda k: copy.deepcopy(self.docs.get(k)), put=self.docs.__setitem__))
        self.actions = dict(imk_render_create=self.create, imk_render_background_start=lambda i: dict(ok=True), imk_render_get=self.job,
                            imk_render_cancel=self.cancel, imk_export_folder=lambda: dict(ok=True, folder=str(self.out)))
        self.batches = self.open()

    def open(self):
        return delivery.batch.Batches(types.SimpleNamespace(log=self.logs.append), self.core, self.actions, lambda: (self.pair, self.encoders), .02)

    def create(self, project_id, sequence_id, kind, expected_revision, origin_id, render_context, resolution, fps, video_bitrate):
        self.assertEqual(expected_revision, self.project["revision"])
        self.assertTrue(render_context)
        seq = next(q for q in self.project["video"]["seqs"] if q["id"] == sequence_id)
        job = dict(id="j%d" % (len(self.jobs) + 1), status="queued", progress=0, outputs=[dict(asset_ref="a")], sequence_id=sequence_id, asked=(fps, video_bitrate),
            request=dict(sequence=copy.deepcopy(seq), media=self.project["video"]["media"], range=dict(start=1, end=6, duration=5),
                         output=dict(width=360, height=640, container="mp4", fps=str(fps or 30)), source=dict(revision=self.project["revision"])))
        self.jobs[job["id"]] = job
        return dict(ok=True, item=job)

    def job(self, job_id):
        job = self.jobs[job_id]
        if job["status"] == "queued" and job["sequence_id"] not in self.hold:
            job["status"] = "succeeded"
        return dict(ok=True, item=copy.deepcopy(job))

    def cancel(self, job_id):
        self.jobs[job_id]["status"] = "cancelled"
        return dict(ok=True)

    def finish(self, batches=None):
        end = time.time() + 120
        while time.time() < end:
            got = (batches or self.batches).status("p")
            if not got["running"]:
                return got
            time.sleep(.05)
        self.fail("still running")

    def test_folders_checks_and_one_place_again_alone(self):
        good, self.actions["imk_render_background_start"] = self.actions["imk_render_background_start"], lambda i: dict(ok=self.jobs[i]["sequence_id"] != "b", error="No encoder is free.")
        self.batches.export("p", [])
        got = self.finish()
        self.assertEqual({p: i["status"] for p, i in got["items"].items()}, dict(tiktok="succeeded", bluesky="succeeded", youtube_shorts="failed"), (got, self.logs))
        self.assertEqual(got["items"]["youtube_shorts"]["error"], "No encoder is free.")
        self.assertEqual(len(self.jobs), 2, "TikTok and Bluesky share one export")
        root = self.out / "Driving_r042"
        stem = "Driving_r042_shortA_360x640"
        self.assertEqual(sorted(p.name for p in (root / "TikTok").iterdir()), sorted([stem + ".mp4", stem + "_cover.jpg", stem + "_es.srt", stem + "_es.vtt", "checklist.txt", "text.txt"]))
        self.assertIn("00:00:01,000 --> 00:00:03,000\nTake the shortcut", (root / "TikTok" / (stem + "_es.srt")).read_text("utf-8"))
        found = {f["rule"]: f for f in got["items"]["tiktok"]["findings"]}
        self.assertAlmostEqual(found["black"]["t"], 1, delta=.1, msg="on the timeline, where the export starts at 1 s")
        self.assertAlmostEqual(found["silence"]["t"], 3, delta=.2)
        self.assertNotIn("bytes_max", found, "measured and within the limit")
        page = (root / "TikTok" / "checklist.txt").read_text("utf-8")
        self.assertIn("0:00  Black picture", page)
        self.assertNotIn(str(self.out), page)
        listed = json.loads((root / "manifest.json").read_text("utf-8"))
        self.assertEqual([d["place"] for d in listed["deliveries"]], ["tiktok", "bluesky"])
        for f in listed["deliveries"][0]["files"]:
            self.assertEqual(delivery.batch.pack.sha256(root / f["name"]), f["sha256"])
        self.assertNotIn(json.dumps(str(self.out))[1:-1], (root / "manifest.json").read_text("utf-8"))
        # Only the failed place runs again, and joins the same folder.
        self.actions["imk_render_background_start"] = good
        before = got["items"]["tiktok"]["finished"]
        self.project["revision"] = 43
        self.batches.export("p", ["youtube_shorts"])
        got = self.finish()
        self.assertEqual((got["items"]["youtube_shorts"]["status"], got["items"]["tiktok"]["finished"], len(self.jobs)), ("succeeded", before, 3))
        self.assertEqual(len(json.loads((root / "manifest.json").read_text("utf-8"))["deliveries"]), 3)
        self.assertIn(got["items"]["youtube_shorts"]["path"], self.docs["export.saved"].values())
        # An edit shows at once; so does a file that was moved away.
        self.project["video"]["seqs"][0]["clips"][0]["out"] = 4
        got = self.batches.status("p")
        self.assertEqual([got["items"][p]["stale"] for p in ("tiktok", "youtube_shorts")], [True, False])
        Path(got["items"]["youtube_shorts"]["path"]).unlink()
        self.assertTrue(self.batches.status("p")["items"]["youtube_shorts"]["missing"])

    def test_rate_and_bitrate_go_into_the_one_encode(self):
        self.docs["delivery.p"]["rows"][1].update(fps=24, video_bitrate=8000000)
        with unittest.mock.patch.object(delivery.fit, "write", side_effect=AssertionError("a second encode")):
            self.batches.export("p", ["tiktok", "bluesky"])
            got = self.finish()
        self.assertEqual({i["status"] for i in got["items"].values()}, {"succeeded"}, (got, self.logs))
        self.assertEqual(sorted(j["asked"] for j in self.jobs.values()), [(0, 0), (24, 8000000)])
        self.assertEqual(Path(got["items"]["bluesky"]["path"]).name, "Driving_r042_shortA_360x640_24fps_8Mbps.mp4")

    def test_only_a_file_over_the_size_limit_is_written_again(self):
        size, place = self.clip.stat().st_size, delivery.platforms.PLACES["bluesky"]
        limit = next(r for r in place["rules"] if r["field"] == "bytes")
        with unittest.mock.patch.dict(limit, value=int(size * .7)):
            self.batches.export("p", ["tiktok", "bluesky"])
            got = self.finish()
        self.assertEqual({p: i["status"] for p, i in got["items"].items()}, dict(tiktok="succeeded", bluesky="succeeded"), (got, self.logs))
        self.assertEqual((got["items"]["tiktok"]["size"], len(self.jobs)), (size, 1))
        self.assertLessEqual(got["items"]["bluesky"]["size"], int(size * .7))
        # Far too small to look like anything: the whole file, and it says so.
        with unittest.mock.patch.dict(limit, value=1000):
            self.batches.export("p", ["bluesky"])
            item = self.finish()["items"]["bluesky"]
        self.assertEqual(item["size"], size)
        self.assertIn(("bytes_max", "block"), [(f["rule"], f["severity"]) for f in item["findings"]])

    def test_an_edit_inside_a_nested_video_counts(self):
        inner = self.project["video"]["seqs"][1]
        outer = dict(inner, id="o", clips=[{"id": "n", "kind": "seq", "seqId": "b", "track": "V1", "start": 0, "in": 0, "out": 5, "speed": 1}])
        self.project["video"]["seqs"].append(outer)
        before = delivery.batch.signature(delivery.batch.sequence_of(self.project, "o"))
        inner["clips"][0]["sat"] = .5
        self.assertNotEqual(delivery.batch.signature(delivery.batch.sequence_of(self.project, "o")), before)

    def test_stop_keeps_the_export_another_place_waits_for(self):
        self.hold = {"a", "b"}
        self.batches.export("p", [])
        end = time.time() + 20
        while len(self.jobs) < 2 or not all(i["job_id"] for i in self.batches.status("p")["items"].values()):
            self.assertLess(time.time(), end)
            time.sleep(.02)
        self.batches.stop("p", "bluesky")
        while self.batches.status("p")["items"]["bluesky"]["status"] != "cancelled":
            self.assertLess(time.time(), end)
            time.sleep(.02)
        self.assertEqual({j["status"] for j in self.jobs.values()}, {"queued"})
        self.batches.stop("p")
        got = self.finish()
        self.assertEqual({i["status"] for i in got["items"].values()}, {"cancelled"})
        self.assertEqual({j["status"] for j in self.jobs.values()}, {"cancelled"})

    def test_closed_in_the_middle_says_so_and_can_go_on(self):
        self.hold = {"a"}
        self.batches.export("p", ["tiktok"])
        end = time.time() + 20
        while not self.batches.status("p")["items"]["tiktok"]["job_id"] and time.time() < end:
            time.sleep(.02)
        self.batches.close()
        after = self.open()
        item = after.status("p")["items"]["tiktok"]
        self.assertEqual((item["status"], item["error"]), ("failed", delivery.batch.CLOSED))
        self.hold = set()
        after.export("p", ["tiktok"])
        self.assertEqual(self.finish(after)["items"]["tiktok"]["status"], "succeeded")

    def test_the_projects_own_artwork_is_the_cover(self):
        art = b"\x89PNG tall art with the logo"
        self.docs["asset.cover"] = dict(size=len(art), chunks=[dict(path="c0", size=len(art))])
        self.core.data.get_file = {"c0": art}.get
        self.actions["imk_artwork_exports"] = lambda project_id: dict(ok=True, items=[dict(key="landLogo", asset_ref="wrong"), dict(key="portLogo", asset_ref="cover")])
        self.batches.export("p", ["tiktok"])
        item = self.finish()["items"]["tiktok"]
        self.assertEqual((item["status"], item["error"]), ("succeeded", ""), self.logs)
        self.assertEqual(next(Path(item["path"]).parent.glob("*_cover.png")).read_bytes(), art)
        self.assertNotIn("cover", [f["rule"] for f in item["findings"]])

    def test_refuses_what_it_does_not_know(self):
        for places in (["steam"], ["nowhere"]):
            with self.assertRaises(ValueError):
                self.batches.export("p", places)
        with self.assertRaises(ValueError):
            self.batches.export("other", [])
        del self.docs["delivery.p"]
        with self.assertRaisesRegex(ValueError, "No places"):
            self.batches.export("p", [])
        self.assertEqual(self.jobs, {})


if __name__ == "__main__":
    unittest.main()
