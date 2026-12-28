"""E2E: values past the sliders (8x speed, 500 % scale, 400 % saturation, 200 % volume) really export.

Run from the draft root: py -3 -m unittest discover -s tests/e2e -p "test_limits_export.py"
"""
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness


class Limits(unittest.TestCase):
    def setUp(self):
        self.host = harness.Host()

    def tearDown(self):
        self.host.close()

    def test_extreme_values_export(self):
        h = self.host
        source = h.tmp / "take.mp4"
        subprocess.run([harness.FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=16", "-f", "lavfi",
                        "-i", "sine=f=330:d=16", "-c:v", "libopenh264", "-b:v", "4M", "-c:a", "aac", "-shortest", str(source)], check=True)
        pid = h.call("imk_project_create", name="Limits")["item"]["id"]
        seq = h.call("imk_project_get", project_id=pid)["item"]["video"]["seqCur"]
        linked = h.call("imk_media_link", project_id=pid, path=str(source))
        h.wait("imk_media_ingest_get", lambda out: out["item"]["status"] in ("completed", "failed"), job_id=linked["job"]["id"])
        clip = dict(speed=8, volume=2, scale=5, x=30, sat=4)
        done = h.call("imk_timeline_batch", project_id=pid, sequence_id=seq, steps=[
            dict(action="place_media", payload=dict(media_id=linked["item"]["id"], at=0)),
            dict(action="clip_patch", payload=dict(clip_id="$0", patch=clip))])
        self.assertTrue(done["ok"], done)
        clips = h.call("imk_timeline_get", project_id=pid, sequence_id=seq)["item"]["clips"]
        self.assertEqual({k: clips[0].get(k) for k in clip}, clip)
        started = time.monotonic()
        info = harness.probe(h.export(pid, seq, kind="mp4"))
        print("limits:", info, round(time.monotonic() - started, 1), "s")
        self.assertEqual(sorted(info["streams"]), ["audio", "video"])
        self.assertLessEqual(abs(info["duration"] - 2.0), .15, info)


if __name__ == "__main__":
    unittest.main()
