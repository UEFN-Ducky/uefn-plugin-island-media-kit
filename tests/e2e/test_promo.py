"""E2E: a 15 s promo from a motion title, generated music and a voice line, exported to MP4.

Drives the registered tools on an in-memory host with the app's ffmpeg; a stub panel draws the
motion frames. Run from the draft root: py -3 -m unittest discover -s tests/e2e -p "test_*.py"
"""
import base64
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness

SECONDS = 15.0


class Promo(unittest.TestCase):
    def setUp(self):
        self.host = harness.Host()

    def tearDown(self):
        self.host.close()

    def test_motion_music_voice_to_mp4(self):
        h = self.host
        pid = h.call("imk_project_create", name="Promo")["item"]["id"]
        seq = h.call("imk_project_get", project_id=pid)["item"]["video"]["seqCur"]
        scene = h.call("imk_motion_generate", project_id=pid, template="title_card",
                       params=dict(title="Season 2", duration=SECONDS, size="320x180"))["scene"]
        self.assertEqual(scene["duration"], SECONDS)
        placed = h.call("imk_motion_place", project_id=pid, scene_id=scene["id"], sequence_id=seq, at=0, fps=30)
        self.assertEqual(placed["frames"], int(SECONDS * 30))
        self.assertIsNone(placed.get("probe_error"), placed)
        # MCP sends expected_revision as text; the probe takes it like every other edit.
        again = h.call("imk_media_probe", project_id=pid, media_id=placed["media_id"], expected_revision=str(h.revision(pid)))
        self.assertNotEqual(again.get("code"), "revision_conflict", again)
        # 8 bars at 128 bpm is exactly 15 s.
        music = h.call("imk_music_generate", project_id=pid, style="edm", bpm=128, bars=8, sequence_id=seq, at=0)
        self.assertTrue(music["placed"], music)
        self.assertAlmostEqual(music["score"]["seconds"], SECONDS, places=3)
        voice = h.call("imk_voiceover_save", project_id=pid, b64=base64.b64encode(harness.tone_wav(2.0)).decode(),
                       mime="audio/wav", text="Season 2 is here", sequence_id=seq, at=3)
        self.assertTrue(voice.get("placed"), voice)

        clips = h.call("imk_timeline_get", project_id=pid, sequence_id=seq)["item"]["clips"]
        kinds = sorted(c.get("mediaId") for c in clips)
        self.assertEqual(len(kinds), 3, clips)

        out = h.export(pid, seq, kind="mp4")
        info = harness.probe(out)
        print("promo:", out, info)
        self.assertEqual(sorted(info["streams"]), ["audio", "video"])
        self.assertLessEqual(abs(info["duration"] - SECONDS), .1, info)


if __name__ == "__main__":
    unittest.main()
