"""Words with times: a spoken line is recognized on this PC, corrections and custom words move no time,
search finds the place to jump to, and nothing is sent anywhere without a yes."""
import base64
import copy
import glob
import hashlib
import importlib
import io
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock
import wave

pkg = types.ModuleType("speech_checks")
pkg.__path__ = [str(Path(__file__).resolve().parents[1])]
sys.modules["speech_checks"] = pkg
contracts = importlib.import_module("speech_checks.contracts")
media = importlib.import_module("speech_checks.media")
speech = importlib.import_module("speech_checks.speech")
engines = importlib.import_module("speech_checks.speech.engines")
transcribe = importlib.import_module("speech_checks.speech.transcribe")

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
FFMPEG = next(iter(sorted(glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "UEFN-Ducky", "tools", "ffmpeg", "*", "ffmpeg.exe")))), "")


class Data:
    def __init__(self):
        self.docs, self.files, self.read_only = {}, {}, False
    def scope(self): return dict(kind="local", readOnly=self.read_only)
    def get(self, key, **kw): return copy.deepcopy(self.docs.get(key))
    def put(self, key, value, **kw): self.docs[key] = copy.deepcopy(value)
    def items(self, prefix=""): return {k: copy.deepcopy(v) for k, v in self.docs.items() if k.startswith(prefix)}
    def delete(self, key): self.docs.pop(key, None)
    def put_file(self, path, raw): self.files[path] = bytes(raw)
    def get_file(self, path): return self.files.get(path)


def wav(samples, rate=16000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(struct.pack("<%dh" % len(samples), *samples))
    return buf.getvalue()


def voice(hz, seconds, rate=16000):
    """A buzz with overtones, as high as a voice of that pitch."""
    return [int(5000 * sum(math.sin(2 * math.pi * hz * k * i / rate) / k for k in (1, 2, 3))) for i in range(int(seconds * rate))]


def speak(text):
    """The line said by a Windows voice, as WAV bytes."""
    code = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "$m = New-Object System.IO.MemoryStream; $s.SetOutputToWaveStream($m); $s.Speak('" + text + "'); $s.Dispose(); "
            "[Convert]::ToBase64String($m.ToArray())")
    out = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", code], capture_output=True, text=True,
                         timeout=60, creationflags=NO_WINDOW)
    return base64.b64decode(out.stdout)


class Fixture:
    def __init__(self):
        self.data = Data()
        api = types.SimpleNamespace(data=self.data, plugin_id="fixture", changeset=types.SimpleNamespace(record=lambda **kw: None))
        self.core = contracts.Core(api)
        self.pid = contracts.build(api, self.core)["imk_project_create"]("Talk")["item"]["id"]
        self.media = media.build(api, self.core)
        self.tools = speech.build(api, self.core, self.media)

    def add(self, mid, raw, mime="audio/wav", kind="audio", duration=3.):
        sha = hashlib.sha256(raw).hexdigest()
        aid = self.media["imk_asset_begin"](self.pid, mid, mime, len(raw), sha)["item"]["id"]
        self.media["imk_asset_putchunk"](aid, 0, base64.b64encode(raw).decode(), sha)
        assert self.media["imk_asset_commit"](aid)["ok"]
        put = self.media["imk_media_put"](self.pid, mid, dict(asset_ref=aid, name=mid, kind=kind, duration=duration),
                                          self.core.get_project(self.pid)["revision"])
        assert put["ok"], put
        return aid

    def call(self, name, *args, **kw):
        return self.tools["imk_" + name](self.pid, *args, **kw)


SAID = [[.5, .8, "Welcome", .99], [.8, 1., "to", .98], [1., 1.3, "night", .6], [1.3, 1.6, "rider.", .5],
        [12.4, 12.8, "Jump", .91], [12.8, 13.1, "now", .95]]
LOCAL = [dict(id="fake", label="Fake", local=True), dict(id="openai", label="OpenAI", local=False, needs_approval=True)]


class WithFake(unittest.TestCase):
    """The tools around a recognizer that always hears SAID."""

    def setUp(self):
        self.calls = []

        def recognize(engine, path, seconds, on_row, stop, **kw):
            self.calls.append((engine, kw))
            on_row(dict(language="en"))
            on_row(dict(words=SAID))

        def read(path, target, stop):
            Path(target).write_bytes(wav([0] * 16000 * 14))
            return 14.

        for target, name, value in ((engines, "recognize", recognize), (engines, "listing", lambda: copy.deepcopy(LOCAL)), (transcribe, "read_sound", read)):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.f = Fixture()
        self.f.add("clip", wav([0] * 100))

    def test_words_have_source_times_and_search_says_where_to_jump(self):
        made = self.f.call("transcribe", "clip")
        self.assertEqual((made["state"], made["item"]["words"], made["item"]["language"]), ("done", 6, "en"), made)
        got = self.f.call("transcript_get", "clip")
        self.assertEqual([(w["start"], w["end"], w["text"], w["confidence"]) for w in got["words"]][4], (12.4, 12.8, "Jump", 91))
        hit = self.f.call("transcript_search", "jump")["matches"]
        self.assertEqual([(h["media_id"], h["at"], h["start"], h["confidence"]) for h in hit], [("clip", "0:12.4", 12.4, 91)])
        self.assertEqual(self.f.call("transcript_search", "welcome to")["total"], 1)
        self.assertEqual(self.f.call("transcript_search", "to welcome")["total"], 0)
        part = self.f.call("transcript_get", "clip", start=12, limit=1)
        self.assertEqual((part["text"], part["total"], part["next_offset"]), ("Jump", 2, 1))

    def test_transcript_is_made_once_and_the_project_is_not_touched(self):
        before = self.f.core.get_project(self.f.pid)
        self.f.call("transcribe", "clip")
        self.assertTrue(self.f.call("transcribe", "clip")["kept"])
        self.assertEqual(len(self.calls), 1)
        self.f.call("transcribe", "clip", again=True)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.f.core.get_project(self.f.pid), before)

    def test_correction_keeps_times_and_what_was_heard(self):
        self.f.call("transcribe", "clip")
        stored = self.f.data.get("transcript." + self.f.pid + ".clip")
        fixed = self.f.call("transcript_correct", "clip", 2, "Knightrider.", 2)
        self.assertEqual((fixed["word"]["text"], fixed["word"]["heard"], fixed["word"]["start"], fixed["word"]["end"]), ("Knightrider.", "night rider.", 1., 1.6))
        after = self.f.data.get("transcript." + self.f.pid + ".clip")
        self.assertEqual([after[k] for k in "tdwcs"], [stored[k] for k in "tdwcs"])
        for spelling in ("knightrider", "night rider"):
            self.assertEqual(self.f.call("transcript_search", spelling)["matches"][0]["start"], 1., spelling)
        # A new run over the same file keeps it; restore takes it away.
        self.f.call("transcribe", "clip", again=True)
        self.assertEqual(self.f.call("transcript_get", "clip")["words"][2]["text"], "Knightrider.")
        self.f.call("transcript_correct", "clip", 3, restore=True)
        self.assertEqual(self.f.call("transcript_get", "clip")["text"], "Welcome to night rider. Jump now")
        for bad in (dict(index=6, text="x"), dict(index=-1, text="x"), dict(index=0, text=" ")):
            self.assertFalse(self.f.call("transcript_correct", "clip", **bad)["ok"], bad)

    def test_custom_words_reach_the_recognizer_and_old_transcripts(self):
        self.f.call("transcribe", "clip")
        self.assertEqual(self.f.call("speech_words", ["Knightrider"])["changed"], 1)  # heard "night rider."
        word = self.f.call("transcript_get", "clip")["words"][2]
        self.assertEqual((word["text"], word["heard"], word["corrected"]), ("Knightrider.", "night rider.", "custom word"))
        self.f.call("transcript_correct", "clip", 0, "Hello")
        self.f.call("speech_words", [], {"night rider": "KITT"})
        self.assertEqual(self.f.call("transcript_get", "clip")["text"], "Hello to KITT. Jump now")
        self.f.call("speech_words", ["Drop"], {})
        self.assertEqual(self.f.call("transcript_get", "clip")["text"], "Hello to night rider. Jump now")
        self.f.call("transcribe", "clip", again=True)
        self.assertEqual(self.calls[-1][1]["words"], ["Drop"])
        self.assertFalse(self.f.call("speech_words", "Drop")["ok"])

    def test_speakers_can_be_named_and_moved(self):
        self.f.call("transcribe", "clip")
        self.assertTrue(self.f.call("transcript_speaker", "clip", 2, "Michael", 4, 2)["ok"])
        self.assertTrue(self.f.call("transcript_speaker", "clip", 1, "KITT")["ok"])
        self.assertEqual([w["speaker"] for w in self.f.call("transcript_get", "clip")["words"]], ["KITT"] * 4 + ["Michael"] * 2)
        self.assertFalse(self.f.call("transcript_speaker", "clip", 5, "Nobody")["ok"])

    def test_a_paid_recognizer_needs_a_yes(self):
        asked = self.f.call("transcribe", "clip", engine="openai")
        self.assertEqual((asked["ok"], asked["needs_confirm"], asked["sends_seconds"]), (False, True, 3.))
        self.assertEqual(self.calls, [])
        self.assertEqual(self.f.call("transcribe", "clip", engine="openai", approve=True)["item"]["times"], "estimated")
        # Without a local one it is offered, never picked.
        with mock.patch.object(engines, "listing", lambda: LOCAL[1:]):
            none = self.f.call("transcribe", "clip", again=True, approve=True)
        self.assertEqual(none["code"], "engine_unavailable")
        self.assertEqual(len(self.calls), 1)

    def test_bad_input_a_missing_transcript_and_a_read_only_project(self):
        self.assertFalse(self.f.call("transcribe", "nope")["ok"])
        self.assertFalse(self.f.call("transcribe", "clip", language="en; rm")["ok"])
        self.assertFalse(self.f.call("transcript_get", "clip")["ok"])
        self.assertEqual(self.f.call("transcribe_status", "clip")["state"], "none")
        self.f.data.read_only = True
        self.assertEqual(self.f.call("transcribe", "clip")["code"], "scope_locked")
        self.assertEqual(self.calls, [])

    def test_stop_and_failure_keep_the_old_transcript(self):
        self.f.call("transcribe", "clip")

        def slow(engine, path, seconds, on_row, stop, **kw):
            stop.wait(20)
            raise engines.Stopped()

        with mock.patch.object(engines, "recognize", slow):
            self.assertEqual(self.f.call("transcribe", "clip", again=True, wait=.1)["state"], "running")
            self.assertTrue(self.f.call("transcribe_stop", "clip")["stopped"])

        def broken(*args, **kw):
            raise ValueError("The recognizer stopped: no memory")

        with mock.patch.object(engines, "recognize", broken):
            self.assertIn("no memory", self.f.call("transcribe", "clip", again=True)["error"])
        self.assertEqual(self.f.call("transcript_get", "clip")["total"], 6)


class Registered(unittest.TestCase):
    def test_every_tool_registers_by_itself(self):
        features = importlib.import_module("speech_checks.features")
        f, tools, panel = Fixture(), {}, {}
        api = types.SimpleNamespace(log=self.fail, tool=lambda name, listener: lambda fn: tools.setdefault(name, fn),
                                    register_pipeline_node=lambda node: lambda fn: fn, register_panel_rpc=panel.setdefault)
        with mock.patch.object(features, "LANES", ("speech",)):
            added = features.install(api, f.core, dict(f.media), lambda fn: fn)
        self.assertEqual(sorted(added), sorted(f.tools))
        self.assertEqual((set(tools), set(panel)), (set(added), set(added)))
        self.assertTrue(all(fn.__doc__ for fn in tools.values()))


class Pieces(unittest.TestCase):
    def test_clock(self):
        self.assertEqual([transcribe.clock(v) for v in (0, 12400, 75060, 3723900)], ["0:00.0", "0:12.4", "1:15.0", "1:02:03.9"])

    def test_columns_never_run_backwards_or_past_the_end(self):
        got = transcribe.columns([[1, 1.2, "a", .5], [.9, 1.1, "b", None], [2, 9, " c ", 2], [2, 3, "...", 1]], 3)
        self.assertEqual(got, dict(t=[1000, 1000, 2000], d=[200, 100, 1000], w=["a", "b", "c"], c=[50, -1, 100]))

    def test_words_without_times_share_their_stretch(self):
        rows = engines.spread("a bbb", 2, 5)
        self.assertEqual([(r[0], r[1], r[2]) for r in rows], [(2, 3, "a"), (3, 5, "bbb")])
        self.assertEqual(engines.spread("", 0, 1), [])

    def test_phrase_edges_move_to_the_sound(self):
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as out:
            out.write(wav([0] * 16000 + voice(150, 1) + [0] * 16000))
        self.addCleanup(os.unlink, out.name)
        doc = dict(t=[500, 1500], d=[1000, 1200], w=["one", "two"])
        transcribe.tighten(doc, out.name)
        self.assertEqual((doc["t"], doc["d"]), ([980, 1500], [520, 530]))
        silent = dict(t=[2100], d=[500], w=["ghost"])
        transcribe.tighten(silent, out.name)
        self.assertEqual((silent["t"], silent["d"]), ([2100], [500]))

    def test_two_voices_are_told_apart_and_one_is_not_split(self):
        def doc_for(tones):
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as out:
                out.write(wav([s for hz in tones for s in voice(hz, 1) + [0] * 16000]))
            self.addCleanup(os.unlink, out.name)
            return dict(t=[i * 2000 for i in range(len(tones))], d=[1000] * len(tones), w=["word"] * len(tones)), out.name
        doc, path = doc_for([110, 210, 112, 205])
        self.assertEqual(transcribe.group_speakers(doc, path), [1, 2, 1, 2])
        doc, path = doc_for([110, 114, 118, 112])
        self.assertEqual(transcribe.group_speakers(doc, path), [1, 1, 1, 1])


@unittest.skipUnless(sys.platform == "win32" and FFMPEG, "needs Windows and Ducky's FFmpeg")
class SpokenLine(unittest.TestCase):
    """A line said by a Windows voice, two seconds into a video, is found at its time."""

    @classmethod
    def setUpClass(cls):
        cls.patch = mock.patch.object(engines, "ffmpeg", lambda: FFMPEG)
        cls.patch.start()
        cls.addClassCleanup(cls.patch.stop)
        line = speak("Welcome to the island. Jump into the water now.")
        with tempfile.TemporaryDirectory() as folder:
            sound, video = Path(folder) / "line.wav", Path(folder) / "line.mp4"
            sound.write_bytes(line)
            # The sound track itself starts at 2 s: its times must still count from the video's start.
            subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=black:s=64x64:r=10:d=8", "-itsoffset", "2", "-i", str(sound),
                            "-map", "0:v", "-map", "1:a", "-c:v", "mpeg4", "-c:a", "aac", str(video)], check=True, creationflags=NO_WINDOW)
            cls.video = video.read_bytes()

    def hear(self, engine):
        f = Fixture()
        f.add("clip", self.video, "video/mp4", "video", 8.)
        made = f.call("transcribe", "clip", engine=engine, language="en", wait=120)
        self.assertEqual(made.get("state"), "done", made)
        self.assertEqual(made["item"]["times"], "measured")
        words = f.call("transcript_get", "clip")["words"]
        print("\n" + engine, [(w["start"], w["text"], w["confidence"]) for w in words])
        self.assertTrue(1.97 <= words[0]["start"] <= 2.4, words[0])  # the voice starts at 2 s
        self.assertTrue(all(a["start"] < b["start"] for a, b in zip(words, words[1:])), words)
        # The second sentence starts about two seconds after the first.
        water = f.call("transcript_search", "into the water")["matches"]
        self.assertEqual(len(water), 1)
        self.assertTrue(4 <= water[0]["start"] <= 4.7, water)
        return f

    @unittest.skipUnless(engines.whisper_models() and engines.whisper_python(), "no Whisper on this PC")
    def test_whisper(self):
        self.hear("whisper")

    @unittest.skipUnless(any(v.startswith("en") for v in engines.windows_languages()), "no English Windows recognizer")
    def test_windows(self):
        self.hear("windows")

    def test_a_silent_file_and_a_file_without_sound(self):
        f = Fixture()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "mute.mp4"
            subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=black:s=64x64:r=10:d=1", "-c:v", "mpeg4", str(path)], check=True, creationflags=NO_WINDOW)
            f.add("mute", path.read_bytes(), "video/mp4", "video", 1.)
        with mock.patch.object(engines, "listing", lambda: copy.deepcopy(LOCAL)):
            self.assertIn("no sound", f.call("transcribe", "mute")["error"])

    def test_only_the_parts_with_sound_go_to_a_provider(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "talk.wav"
            path.write_bytes(wav([0] * 16000 + voice(150, 1) + [0] * 16000 * 2 + voice(150, 1)))
            spans = engines.speech_spans(str(path), 5., threading.Event())
            self.assertEqual([(round(a), round(b)) for a, b in spans], [(1, 2), (4, 5)])
            sent, rows = [], []
            with mock.patch.object(engines, "_openai_call", lambda raw: sent.append(raw) or dict(ok=True, text="hi there")):
                engines.recognize("openai", str(path), 5., rows.append, threading.Event())
            self.assertEqual(len(sent), 2)
            self.assertEqual(round(rows[1]["words"][0][0]), 4)


if __name__ == "__main__":
    unittest.main()
