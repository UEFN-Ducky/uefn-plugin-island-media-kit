"""Delivery: every rule has a source, Epic's modes stay apart, presets and size limits hold."""
import datetime
import importlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest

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
        self.assertTrue(rows("p", [dict(good, extra=1)], {"k": dict(id="j", sig="x", size=5, path="y")})["ok"])
        self.assertEqual(rows("p"), dict(ok=True, rows=[good], jobs={"k": dict(id="j", sig="x", size=5)}))
        chosen = dict(good, fps=30, video_bitrate=8000000)
        self.assertEqual(rows("q", [chosen])["rows"], [chosen])
        self.assertEqual(rows("q", [dict(good, fps=0, video_bitrate=0)])["rows"], [good])
        for bad in ([dict(good, fps=29)], [dict(good, video_bitrate=5)], [dict(chosen, kind="prores")], [dict(good, place="nowhere")], [dict(good, kind="gif")], [dict(good, resolution=999)], [good, good], [1], "x"):
            self.assertFalse(rows("p", bad)["ok"], bad)
        self.assertEqual(rows("p")["rows"], [good])
        self.assertFalse(rows("")["ok"])

    def test_answers_are_copies(self):
        TOOLS["imk_delivery_places"]("steam")["places"][0]["rules"].clear()
        TOOLS["imk_delivery_places"]()["places"][0]["rules"].clear()
        self.assertTrue(platforms.PLACES["steam"]["rules"] and platforms.PLACES["youtube"]["rules"])


class Fit(unittest.TestCase):
    def test_every_encoder_gets_the_bitrate(self):
        runtime = importlib.import_module("delivery_checks.render.runtime")
        for name in runtime.H264_ENCODERS:
            got = delivery.fit.arguments(name, 8000000)
            self.assertEqual((got[1], got[got.index("-b:v") + 1]), (name, "8000000"))
            self.assertEqual(delivery.fit.arguments(name, 0), runtime.h264_arguments(name))

    @unittest.skipUnless(find_ffmpeg(), "no FFmpeg on this PC")
    def test_a_real_export_at_another_rate_and_bitrate(self):
        pair = find_ffmpeg()
        listed = subprocess.run([pair[0], "-hide_banner", "-encoders"], capture_output=True, text=True, creationflags=delivery.fit._NO_WINDOW).stdout
        encoders = [n for n in importlib.import_module("delivery_checks.render.runtime").H264_ENCODERS if " " + n + " " in listed]
        with tempfile.TemporaryDirectory() as folder:
            folder, source = Path(folder), Path(folder) / "cache.mp4"
            for name in encoders:
                done = subprocess.run([pair[0], "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=60:d=4,noise=alls=20:allf=t",
                    "-f", "lavfi", "-i", "sine=d=4", *delivery.fit.arguments(name, 20000000), "-c:a", "aac", str(source)], capture_output=True, creationflags=delivery.fit._NO_WINDOW)
                if done.returncode == 0:
                    break
            else:
                self.skipTest("no H.264 encoder works here")
            original = source.read_bytes()
            docs = {"asset.a": dict(local_output_path=str(source))}
            data = types.SimpleNamespace(get=docs.get, put=docs.__setitem__)
            job = dict(kind="mp4", status="succeeded", outputs=[dict(asset_ref="a")])
            actions = dict(imk_render_get=lambda i: dict(ok=True, item=job), imk_export_folder=lambda: dict(ok=True, folder=str(folder / "out")))
            fits = delivery.fit.Fits(data, actions, lambda: (pair, encoders))

            def finish(row):
                end = time.time() + 120
                while row["status"] in ("queued", "running") and time.time() < end:
                    time.sleep(.05)
                    row = fits.show(row["id"])
                return row
            made = finish(fits.start("j", 30, 3000000, "driving_wide"))
            self.assertEqual((made["status"], made["error"]), ("succeeded", ""))
            self.assertEqual(Path(made["path"]).name, "driving_wide_30fps_3Mbps.mp4")
            real = delivery.fit.measure(pair[1], made["path"])
            self.assertEqual((real["width"], real["height"], round(real["fps"]), real["frames"]), (1280, 720, 30, 120))
            self.assertLess(real["video_bitrate"], 3000000 * 1.25)
            self.assertGreater(real["video_bitrate"], 3000000 * .5)
            self.assertEqual(source.read_bytes(), original, "the export stays as it is")
            # Asked again, also after a restart: the same file, not a second one.
            again = delivery.fit.Fits(data, actions, None)
            self.assertEqual(again.start("j", 30, 3000000, "driving_wide")["path"], made["path"])
            job["status"] = "running"
            with self.assertRaises(ValueError):
                fits.start("other", 30, 0, "x")
            job["status"] = "succeeded"
            with self.assertRaises(ValueError):
                fits.start("j", 0, 0, "x")
            # A stopped one leaves nothing behind.
            with fits.slot:
                waiting = fits.start("j", 24, 0, "stopped")
                fits.cancel(waiting["id"])
            self.assertEqual(finish(waiting)["status"], "cancelled")
            self.assertEqual([p.name for p in (folder / "out").iterdir()], ["driving_wide_30fps_3Mbps.mp4"])
            # More frames than the recording has are refused with the reason.
            subprocess.run([pair[0], "-v", "error", "-y", "-i", made["path"], "-c", "copy", str(source)], check=True, creationflags=delivery.fit._NO_WINDOW)
            failed = finish(fits.start("j", 60, 0, "up"))
            self.assertEqual(failed["status"], "failed")
            self.assertIn("only repeat", failed["error"])


if __name__ == "__main__":
    unittest.main()
