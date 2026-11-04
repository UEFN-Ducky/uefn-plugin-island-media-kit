import sys as _sys, types as _types
from pathlib import Path as _Path
if "imk_runtime" not in _sys.modules:
    _pkg = _types.ModuleType("imk_runtime")
    _pkg.__path__ = [str(_Path(__file__).resolve().parents[2] / "backend")]
    _sys.modules["imk_runtime"] = _pkg
"""Waveform pictures for short sounds.

showwavespic needs a sample per pixel column; at the old fixed 1 kHz resample every sound under
0.72 s (a generated pop, click, coin or whoosh) made no picture, imk_media_probe failed with
"Native preview decoding failed" and the video holding it could not be exported."""
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from imk_runtime.media.previews import waveform_filter, WAVE_W
from test_export_audio import managed_ffmpeg


def rate_of(graph):
    return int(re.search(r"aresample=(\d+)", graph).group(1))


class WaveformFilter(unittest.TestCase):
    def test_every_length_gets_a_sample_per_column(self):
        for seconds in (.004, .04, .12, .42, .6, .71, .72, 1, 5, 3600):
            with self.subTest(seconds=seconds):
                graph = waveform_filter(seconds)
                self.assertIn("apad=whole_len=%d" % WAVE_W, graph)
                self.assertIn("showwavespic=s=%dx64" % WAVE_W, graph)
                self.assertTrue(rate_of(graph) * seconds >= WAVE_W or rate_of(graph) == 48000)

    def test_long_sources_keep_the_1khz_waveform(self):
        for seconds in (1, 60, 3600):
            self.assertEqual(rate_of(waveform_filter(seconds)), 1000)

    def test_unknown_duration_still_draws(self):
        for value in (None, "", "x", 0, -1):
            self.assertEqual(rate_of(waveform_filter(value)), 1000)

    def test_short_sounds_draw_one_picture(self):
        ffmpeg = managed_ffmpeg()
        if not ffmpeg:
            self.skipTest("No FFmpeg on this PC")
        with tempfile.TemporaryDirectory() as folder:
            for seconds in (.04, .12, .5, 3):
                with self.subTest(seconds=seconds):
                    wav = Path(folder) / ("s%s.wav" % seconds)
                    subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "sine=f=440:r=48000:d=%s" % seconds,
                                    "-c:a", "pcm_s16le", str(wav)], check=True, capture_output=True, timeout=30)
                    # Same flags as the probe's decode: any filter error is fatal.
                    done = subprocess.run([ffmpeg, "-nostdin", "-hide_banner", "-v", "error", "-xerror", "-err_detect", "explode",
                                           "-i", str(wav), "-filter_complex", waveform_filter(seconds), "-map", "[preview]",
                                           "-fps_mode", "vfr", "-c:v", "png", "-f", "image2pipe", "pipe:1"],
                                          capture_output=True, timeout=30)
                    self.assertEqual(done.returncode, 0, done.stderr.decode(errors="replace"))
                    self.assertEqual(done.stdout.count(b"\x89PNG\r\n\x1a\n"), 1, done.stderr.decode(errors="replace"))


if __name__ == "__main__":
    unittest.main()
