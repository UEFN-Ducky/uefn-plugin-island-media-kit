"""E2E: one call turns a project into a checked folder per place, through the real export.

Run from the draft root: py -3 -m unittest discover -s tests/e2e -p "test_delivery_export.py"
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness


class Delivery(unittest.TestCase):
    def setUp(self):
        self.host = harness.Host()

    def tearDown(self):
        self.host.close()

    def test_three_places_from_two_exports(self):
        h = self.host
        source = h.tmp / "take.mp4"
        subprocess.run([harness.FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=6", "-f", "lavfi",
                        "-i", "sine=f=330:d=6", "-c:v", "libopenh264", "-b:v", "4M", "-c:a", "aac", "-shortest", str(source)], check=True)
        h.call("imk_export_folder", folder=str(h.tmp / "out"))
        pid = h.call("imk_project_create", name="Driving")["item"]["id"]
        seq = h.call("imk_project_get", project_id=pid)["item"]["video"]["seqCur"]
        linked = h.call("imk_media_link", project_id=pid, path=str(source))
        h.wait("imk_media_ingest_get", lambda out: out["item"]["status"] in ("completed", "failed"), job_id=linked["job"]["id"])
        self.assertTrue(h.call("imk_timeline_batch", project_id=pid, sequence_id=seq, steps=[
            dict(action="place_media", payload=dict(media_id=linked["item"]["id"], at=0))])["ok"])
        h.call("imk_captions_import", project_id=pid, sequence_id=seq, language="en", show=False,
               text="1\n00:00:01,000 --> 00:00:03,000\nTake the shortcut\n")
        row = dict(sequence_id=seq, kind="mp4", resolution=480)
        h.call("imk_delivery_rows", project_id=pid, texts=dict(title="Near miss"),
               rows=[dict(row, place="youtube"), dict(row, place="vimeo"), dict(row, place="x", fps=24, video_bitrate=1000000)])
        h.call("imk_delivery_export", project_id=pid)
        got = h.wait("imk_delivery_status", lambda out: not out["running"], project_id=pid)
        self.assertEqual({p: (i["status"], i["error"]) for p, i in got["items"].items()}, {p: ("succeeded", "") for p in ("youtube", "vimeo", "x")}, h.logs)
        jobs = {p: i["job_id"] for p, i in got["items"].items()}
        self.assertEqual(jobs["youtube"], jobs["vimeo"])
        self.assertNotEqual(jobs["youtube"], jobs["x"])
        output = h.api.data.get("job." + jobs["x"])["request"]["output"]
        self.assertEqual((output["fps"], output["video_bitrate"]), ("24", 1000000))
        self.assertFalse(got["items"]["x"]["stale"] or got["items"]["x"]["missing"])
        root = h.tmp / "out" / got["folder"]
        for label, place in (("YouTube", "youtube"), ("X", "x")):
            kinds = sorted(p.suffix for p in (root / label).iterdir())
            self.assertEqual(kinds, [".jpg", ".mp4", ".srt", ".txt", ".txt", ".vtt"])
            info = harness.probe(got["items"][place]["path"])
            self.assertEqual(sorted(info["streams"]), ["audio", "video"])
            self.assertAlmostEqual(info["duration"], 6, delta=.2)
        self.assertEqual(round(got["items"]["x"]["media"]["fps"]), 24)
        self.assertIn("Take the shortcut", next((root / "X").glob("*.srt")).read_text("utf-8"))
        self.assertEqual(len(json.loads((root / "manifest.json").read_text("utf-8"))["deliveries"]), 3)
        # An edit afterwards makes all of them old.
        clip = h.call("imk_timeline_get", project_id=pid, sequence_id=seq)["item"]["clips"][0]["id"]
        h.call("imk_timeline_batch", project_id=pid, sequence_id=seq, steps=[dict(action="clip_patch", payload=dict(clip_id=clip, patch=dict(sat=.5)))])
        self.assertTrue(all(i["stale"] for i in h.call("imk_delivery_status", project_id=pid)["items"].values()))


if __name__ == "__main__":
    unittest.main()
