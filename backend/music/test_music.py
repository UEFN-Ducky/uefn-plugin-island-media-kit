"""Music package: score -> WAV length, styles, SFX presets, beat snap, ducking, script lines, tools, voices."""
import importlib
import io
from pathlib import Path
import sys
import types
import unittest
import wave

pkg = types.ModuleType("music_checks")
pkg.__path__ = [str(Path(__file__).resolve().parents[1])]
sys.modules["music_checks"] = pkg
music = importlib.import_module("music_checks.music")
score = importlib.import_module("music_checks.music.score")
styles = importlib.import_module("music_checks.music.styles")
sfx = importlib.import_module("music_checks.music.sfx")
lines = importlib.import_module("music_checks.music.lines")
voices = importlib.import_module("music_checks.music.voices")

SC16 = styles.generate("edm", 128, 16, seed=3)


def read_wav(raw):
    with wave.open(io.BytesIO(raw)) as w:
        return w.getframerate(), w.getnframes(), w.getnchannels(), w.readframes(w.getnframes())


class ScoreToWav(unittest.TestCase):
    def test_16_bars_at_128_bpm_is_30_seconds_at_48k(self):
        rate, frames, channels, _ = read_wav(score.render_wav(SC16))
        self.assertEqual((rate, channels), (48000, 2))
        self.assertLessEqual(abs(frames / rate - 30.0), .001)
        self.assertEqual(frames, 1440000)

    def test_same_score_same_bytes_and_it_is_not_silent(self):
        small = styles.generate("chiptune", 120, 1, seed=5)
        a, b = score.render_wav(small), score.render_wav(small)
        self.assertEqual(a, b)
        self.assertTrue(any(read_wav(a)[3]))

    def test_every_style_generates_and_unknown_is_refused(self):
        for name in styles.style_names():
            score.normalize(styles.generate(name, 100, 2, 1))
        with self.assertRaises(ValueError):
            styles.generate("polka")

    def test_bad_scores_are_refused(self):
        for bad in (dict(bpm=10), dict(bars=0), dict(bars=999), dict(tracks=[dict(instrument="tuba")])):
            with self.assertRaises(ValueError):
                score.normalize(bad)


class SfxPresets(unittest.TestCase):
    def test_twelve_presets_render(self):
        self.assertEqual(len(sfx.preset_names()), 12)
        for name in sfx.preset_names():
            samples = sfx.render_sfx(name, 22050)
            self.assertGreater(len(samples), 100, name)
            self.assertLessEqual(max(abs(s) for s in samples), 1.0, name)
            self.assertGreater(max(abs(s) for s in samples), .3, name)
            self.assertTrue(read_wav(sfx.sfx_wav(name, 22050))[1] == len(samples), name)

    def test_unknown_preset(self):
        with self.assertRaises(ValueError):
            sfx.render_sfx("kazoo")


class BeatSnap(unittest.TestCase):
    def test_snaps_to_nearest_beat(self):
        self.assertEqual(score.snap_time(4.1, 128), 4.21875)
        self.assertEqual(score.snap_time(0.1, 128), 0.0)
        self.assertEqual(score.snap_time(4.1, 128, grid=4), 3.75)

    def test_next_downbeat(self):
        self.assertEqual(score.next_downbeat(0, 128), 0)
        self.assertEqual(score.next_downbeat(1.8750001, 128), 3.75)
        self.assertEqual(score.next_downbeat(1.875, 128), 1.875)


class Ducking(unittest.TestCase):
    def test_minus_10_db_with_150_ms_ramps(self):
        rate = 1000
        env = score.duck_envelope([(2., 3.)], 6000, rate)
        low = 10 ** (-10 / 20.)
        self.assertEqual(env[1000], 1.0)
        self.assertAlmostEqual(env[2500], low, places=6)
        self.assertAlmostEqual(env[2000], low, places=6)  # fully down on the first word
        self.assertAlmostEqual(env[1850 + 75], (1 + low) / 2, places=2)  # halfway down the ramp
        self.assertLess(env[1851], 1.0)
        self.assertEqual(env[1849], 1.0)  # ramp starts 150 ms early
        self.assertAlmostEqual(env[3075], (1 + low) / 2, places=2)  # halfway back up
        self.assertEqual(env[3151], 1.0)  # back to full 150 ms after the end

    def test_render_applies_the_duck(self):
        sc = styles.generate("cinematic", 120, 2, 1)
        plain = score.render_buffers(sc)[0]
        ducked = score.render_buffers(dict(sc, duck=[dict(start=1., end=2.)]))[0]
        i = int(1.5 * 48000)
        self.assertAlmostEqual(abs(ducked[i]), abs(plain[i]) * 10 ** (-10 / 20.), places=9)
        self.assertEqual(plain[100], ducked[100])


class ScriptLines(unittest.TestCase):
    def test_lines_start_on_downbeats(self):
        plan = lines.plan_lines("Welcome to the island. Find the coins!\nThen win.", 128)
        bar = 4 * 60 / 128
        self.assertEqual(len(plan), 3)
        for row in plan:
            self.assertAlmostEqual(row["at"] / bar, round(row["at"] / bar), places=5)
        self.assertEqual(plan[0]["at"], 0)
        self.assertGreaterEqual(plan[1]["at"], plan[0]["end"])
        self.assertGreater(plan[2]["at"], plan[1]["at"])

    def test_known_durations_and_start_bar(self):
        plan = lines.plan_lines("One. Two.", 128, start_bar=2, durations=[1.0, 5.0])
        self.assertEqual((plan[0]["bar"], plan[1]["bar"]), (2, 3))

    def test_empty_script_is_no_lines(self):
        self.assertEqual(lines.plan_lines("  ", 128), [])


class Voices(unittest.TestCase):
    def test_every_registered_tts_plugin_is_listed(self):
        original = voices.registered_tts_plugins
        voices.registered_tts_plugins = lambda: ["elevenlabs", "piper"]
        try:
            base = [dict(id="plugin:elevenlabs:rachel", label="Rachel", provider="elevenlabs", lang="")]
            rows = voices.list_all_voices(base)
        finally:
            voices.registered_tts_plugins = original
        self.assertEqual([r["id"] for r in rows], ["plugin:elevenlabs:rachel", "plugin:piper:"])


class Tools(unittest.TestCase):
    def setUp(self):
        self.puts, self.spoken = [], []
        actions = {
            "imk_asset_begin": lambda **kw: dict(ok=True, item=dict(id="a1")),
            "imk_asset_putchunk": lambda **kw: dict(ok=True),
            "imk_asset_commit": lambda **kw: dict(ok=True),
            "imk_media_put": lambda **kw: (self.puts.append(kw), dict(ok=True))[1],
            "imk_voiceover_generate": self.speak,
        }
        core = types.SimpleNamespace(safe_id=lambda x: x, get_project=lambda pid: dict(revision=1, video=dict(media=[])))
        self.tools = music.build(None, core, actions)

    def speak(self, **kw):
        self.spoken.append(kw)
        return dict(ok=True, item=dict(id="v%d" % len(self.spoken), duration=3.0))

    def test_music_generate_stores_30_second_wav(self):
        result = self.tools["imk_music_generate"](project_id="p", style="lofi", bpm=128, bars=16, seed=2)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["duration"], 30.0)
        self.assertEqual(self.puts[0]["fields"]["kind"], "audio")
        self.assertEqual(self.puts[0]["fields"]["music"]["bpm"], 128)

    def test_music_generate_errors_are_sentences(self):
        result = self.tools["imk_music_generate"](project_id="p", style="polka")
        self.assertFalse(result["ok"])
        self.assertIn("polka", result["error"])

    def test_sfx_generate(self):
        self.assertEqual(len(self.tools["imk_sfx_generate"](preset="")["presets"]), 12)
        result = self.tools["imk_sfx_generate"](project_id="p", preset="coin")
        self.assertTrue(result["ok"], result)
        self.assertFalse(self.tools["imk_sfx_generate"](project_id="p", preset="kazoo")["ok"])

    def test_voice_script_speaks_each_line_on_a_downbeat(self):
        result = self.tools["imk_voice_script"](project_id="p", script="Hello there. Second line.", voice="windows:x", bpm=128)
        self.assertTrue(result["ok"], result)
        bar = 4 * 60 / 128
        self.assertEqual(len(self.spoken), 2)
        for kw in self.spoken:
            self.assertAlmostEqual(kw["at"] / bar, round(kw["at"] / bar), places=5)
        self.assertEqual(len(result["duck"]), 2)
        self.assertGreaterEqual(self.spoken[1]["at"], 3.0)

    def test_voice_script_dry_run(self):
        result = self.tools["imk_voice_script"](script="A. B.", dry_run=True)
        self.assertEqual(len(result["lines"]), 2)
        self.assertEqual(self.spoken, [])


if __name__ == "__main__":
    unittest.main()
