"""A chosen frame rate and bitrate reach the encoder; choosing nothing changes nothing."""
import importlib
import json
import subprocess
import sys
import types
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
pkg = types.ModuleType("rate_checks")
pkg.__path__ = [str(ROOT / "backend")]
sys.modules["rate_checks"] = pkg
spec = importlib.import_module("rate_checks.render.spec")
graph = importlib.import_module("rate_checks.render.graph")
runtime = importlib.import_module("rate_checks.render.runtime")

try:
    sys.path.insert(0, str(ROOT / "tests/e2e"))
    import harness
except Exception:  # The Ducky app and its FFmpeg are not beside this checkout.
    harness = None


def project(*rates):
    media = [dict(id="m%d" % i, kind="video", w=1920, h=1080, asset_ref="a%d" % i, fps=rate, duration=30, has_audio=False, sha256="f" * 64)
             for i, rate in enumerate(rates or ("60",))]
    clips = [dict(id="c%d" % i, mediaId=m["id"], track="V1", start=i * 5, **{"in": 0, "out": 5}) for i, m in enumerate(media)]
    seq = dict(id="s", aspect="16:9", clips=clips, lanes=[dict(id="V1", main=True)])
    return dict(id="p", revision=1, video=dict(seqs=[seq], media=media, seqCur="s"))


def plan(request):
    return graph.compile_graph(request, {m["id"]: m["id"] for m in request["media"]})


class Request(unittest.TestCase):
    def test_nothing_chosen_is_the_same_export(self):
        for kind in ("mp4", "prores", "webm"):
            before, after = spec.make_request(project(), "s", kind), spec.make_request(project(), "s", kind, fps=0, video_bitrate=0)
            self.assertEqual(before, after)
            self.assertEqual(plan(before), plan(after))
        self.assertEqual(spec.make_request(project(), "s", "mp4")["output"], dict(container="mp4", video_codec="h264",
            pixel_format="yuv420p", fps="60", fps_mode="passthrough", width=1920, height=1080, audio_codec="aac", channels=2,
            master=False, loudness=dict(integrated=-14, true_peak=-1.5, lra=11)))
        self.assertEqual(spec.make_request(project(), "s", "webm")["output"]["fps"], "30")
        for name in runtime.H264_ENCODERS:
            self.assertEqual(runtime.h264_arguments(name, bitrate=0), runtime.h264_arguments(name))

    def test_choices_are_part_of_the_request(self):
        plain = spec.make_request(project(), "s", "mp4")
        chosen = spec.make_request(project(), "s", "mp4", fps=24, video_bitrate=4000000)
        self.assertEqual((chosen["output"]["fps"], chosen["output"]["video_bitrate"]), ("24", 4000000))
        self.assertNotEqual(plain["sha256"], chosen["sha256"])
        self.assertEqual((plan(plain)["frame_count"], plan(chosen)["frame_count"]), (300, 120))
        self.assertEqual(spec.make_request(project(), "s", "mp4", fps=29.97)["output"]["fps"], "30000/1001")
        self.assertEqual(spec.make_request(project(), "s", "mp4", fps="30", video_bitrate="8000000")["output"]["fps"], "30")

    def test_out_of_range_is_refused(self):
        for fps in (.5, 241, -1, True, "fast", "1/0", "nan"):
            with self.assertRaisesRegex(ValueError, "1 to 240"):
                spec.make_request(project(), "s", "mp4", fps=fps)
        for bitrate in (99999, 400000001, -1, True, "much", 100000.5):
            with self.assertRaisesRegex(ValueError, "100000 to 400000000"):
                spec.make_request(project(), "s", "mp4", video_bitrate=bitrate)
        for kind in ("prores", "webm"):
            with self.assertRaisesRegex(ValueError, "Only an MP4"):
                spec.make_request(project(), "s", kind, video_bitrate=4000000)

    def test_a_chosen_rate_goes_before_the_videos_own(self):
        mixed = project("60", "30")
        self.assertEqual(plan(spec.make_request(mixed, "s", "mp4", fps=30))["frame_count"], 300)
        mixed["video"]["seqs"][0]["fps"] = "25"
        self.assertEqual(spec.make_request(mixed, "s", "mp4")["output"]["fps"], "25")
        self.assertEqual(spec.make_request(mixed, "s", "mp4", fps=30)["output"]["fps"], "30")
        self.assertEqual(spec.make_request(project(), "s", "webm", fps=24)["output"]["fps"], "24")

    def test_epics_trailer_keeps_its_recorded_rate(self):
        self.assertEqual(spec.make_request(project(), "s", "prores", fps=60), spec.make_request(project(), "s", "prores"))
        with self.assertRaisesRegex(ValueError, "recorded at: 60 fps"):
            spec.make_request(project(), "s", "prores", fps=30)

    def test_every_encoder_gets_the_bitrate(self):
        for name in runtime.H264_ENCODERS:
            got = runtime.h264_arguments(name, bitrate=4000000)
            self.assertEqual(got[:2], ["-c:v", name])
            self.assertEqual([got[got.index(k) + 1] for k in ("-b:v", "-maxrate", "-bufsize")], ["4000000", "5000000", "4000000"])
            for quality in ("-cq", "-crf", "-global_quality", "-qp_i"):
                self.assertNotIn(quality, got)
        self.assertEqual(runtime.h264_order(runtime.H264_ENCODERS), list(runtime.H264_ENCODERS))
        self.assertEqual(runtime.h264_order(runtime.H264_ENCODERS, 4000000)[-2:], ["libopenh264", "h264_mf"])


@unittest.skipIf(harness is None, "needs the Ducky app's FFmpeg")
class Export(unittest.TestCase):
    def setUp(self):
        self.host = harness.Host()
        self.addCleanup(self.host.close)

    def test_60_fps_clip_at_24_fps_and_4_megabits(self):
        h = self.host
        source = h.tmp / "take.mp4"
        # Moving noise needs more than 4 Mb/s, so the encoder has to hold the rate.
        subprocess.run([harness.FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=60:d=8,noise=alls=10:allf=t",
                        "-f", "lavfi", "-i", "sine=f=330:d=8", "-c:v", "libopenh264", "-b:v", "20M", "-c:a", "aac", "-shortest", str(source)],
                       check=True, creationflags=runtime._NO_WINDOW)
        pid = h.call("imk_project_create", name="Rates")["item"]["id"]
        seq = h.call("imk_project_get", project_id=pid)["item"]["video"]["seqCur"]
        linked = h.call("imk_media_link", project_id=pid, path=str(source))
        h.wait("imk_media_ingest_get", lambda out: out["item"]["status"] in ("completed", "failed"), job_id=linked["job"]["id"])
        h.call("imk_timeline_batch", project_id=pid, sequence_id=seq, steps=[
            dict(action="place_media", payload=dict(media_id=linked["item"]["id"], at=0))])
        choice = dict(project_id=pid, sequence_id=seq, kind="mp4", resolution=720, fps=24, video_bitrate=4000000)
        h.call("imk_render_config", **choice)
        job = h.call("imk_render_create", expected_revision=h.revision(pid), **choice)["item"]["id"]
        h.call("imk_render_background_start", job_id=job)
        done = h.wait("imk_render_get", lambda out: out["item"]["status"] in ("succeeded", "failed", "cancelled"), job_id=job)["item"]
        self.assertEqual(done["status"], "succeeded", done)
        saved = h.call("imk_export_save", job_id=job, folder=str(h.tmp / "out"))["path"]
        out = subprocess.run([harness.FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=avg_frame_rate,bit_rate",
                              "-of", "json", saved], capture_output=True, text=True, check=True, creationflags=runtime._NO_WINDOW).stdout
        stream = json.loads(out)["streams"][0]
        self.assertEqual(Fraction(stream["avg_frame_rate"]), 24)
        self.assertAlmostEqual(int(stream["bit_rate"]), 4000000, delta=600000)


if __name__ == "__main__":
    unittest.main()
