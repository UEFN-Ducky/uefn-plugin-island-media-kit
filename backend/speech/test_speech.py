"""Words with times: a spoken line is recognized on this PC, corrections and custom words move no time,
search finds the place to jump to, and nothing is sent anywhere without a yes."""
import base64
import copy
import glob
import hashlib
import importlib
import io
import json
import math
import os
from pathlib import Path
import re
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
edit = importlib.import_module("speech_checks.edit")
media = importlib.import_module("speech_checks.media")
speech = importlib.import_module("speech_checks.speech")
engines = importlib.import_module("speech_checks.speech.engines")
transcribe = importlib.import_module("speech_checks.speech.transcribe")
captions = importlib.import_module("speech_checks.speech.captions")
captions_draw = importlib.import_module("speech_checks.speech.captions_draw")
kerning = importlib.import_module("speech_checks.speech.kerning")
hooks = importlib.import_module("speech_checks.render.hooks")
graph = importlib.import_module("speech_checks.render.graph")
spec = importlib.import_module("speech_checks.render.spec")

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
        self.edit = edit.build(api, self.core)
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

    def call(self, tool, /, *args, **kw):
        return self.tools["imk_" + tool](self.pid, *args, **kw)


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

        begun = threading.Event()

        def slow(engine, path, seconds, on_row, stop, **kw):
            begun.set()
            stop.wait(120)
            raise engines.Stopped()

        with mock.patch.object(engines, "recognize", slow):
            self.assertIn(self.f.call("transcribe", "clip", again=True, wait=.1)["state"], ("waiting", "running"))
            self.assertTrue(begun.wait(60))
            self.assertEqual(self.f.call("transcribe_status", "clip")["state"], "running")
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

    def test_a_custom_word_never_swallows_its_neighbour(self):
        def heard(*words):
            doc = dict(w=list(words))
            transcribe.custom_words(doc, ["Knightrider"], {})
            return {k: v[:2] for k, v in doc["fix"].items()} if doc.get("fix") else {}
        self.assertEqual(heard("to", "Knightrider."), {})
        self.assertEqual(heard("to", "Nightrider", "now"), {"1": [1, "Knightrider"]})
        self.assertEqual(heard("a", "night", "rider,"), {"1": [2, "Knightrider,"]})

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


TALK = [[.5, .8, "Welcome"], [.8, 1.0, "to"], [1.0, 1.6, "Knightrider."], [2.5, 2.8, "Um,"], [2.8, 3.2, "collect"], [3.2, 3.6, "40"], [3.6, 4.2, "coins."],
        [6.0, 6.4, "Then"], [6.4, 6.8, "jump"], [6.8, 7.4, "now!"]]


class Captions(unittest.TestCase):
    def setUp(self):
        self.f = Fixture()
        self.aid = self.f.add("clip", wav([0] * 100), duration=10.)
        doc = dict(transcribe.columns([[*row, .9] for row in TALK], 10), seconds=10, engine="fake", times="measured", language="en", asset_ref=self.aid, s=[1] * len(TALK))
        self.f.data.put("transcript." + self.f.pid + ".clip", doc)
        self.do("place_media", dict(media_id="clip", time=0))

    def do(self, action, payload=None, **context):
        made = self.f.edit["imk_timeline_apply"](self.f.pid, "", action, payload, context, self.f.core.get_project(self.f.pid)["revision"])
        self.assertTrue(made.get("ok"), made)
        return made

    def clips(self):
        return self.f.core.get_project(self.f.pid)["video"]["clips"]

    def shown(self, **kw):
        return [(c["start"], c["text"]) for c in self.f.call("captions_get", **kw)["captions"]]

    def make(self, **kw):
        made = self.f.call("captions_make", **kw)
        self.assertTrue(made.get("ok"), made)
        return made

    def test_captions_follow_a_cut_a_move_and_a_speed_change(self):
        self.make()
        self.assertEqual(self.shown(), [(.5, "Welcome to Knightrider."), (2.5, "Um, collect 40 coins."), (6., "Then jump now!")])
        # Cut 2.8 to 6.4 s out: the words in it go, what is left of a caption stays, the rest moves up.
        self.do("split", dict(time=2.8))
        self.do("split", dict(time=6.4))
        middle = sorted(self.clips(), key=lambda c: c["start"])[1]
        self.do("delete", dict(clip_ids=[middle["id"]], ripple=True))
        self.assertEqual(self.shown(), [(.5, "Welcome to Knightrider."), (2.5, "Um,"), (2.8, "jump now!")])
        # Twice as fast: everything in that clip comes sooner.
        first = min(self.clips(), key=lambda c: c["start"])
        self.do("clip_patch", dict(clip_id=first["id"], patch=dict(speed=2)))
        self.assertEqual(self.shown()[:2], [(.25, "Welcome to Knightrider."), (1.25, "Um,")])
        self.do("clip_patch", dict(clip_id=first["id"], patch=dict(muted=True)))
        self.assertEqual(self.shown(), [(2.8, "jump now!")])

    def test_a_ramp_retimes_and_a_reversed_clip_is_named(self):
        self.make()
        self.addCleanup(hooks._clocks.clear)
        hooks.timing(lambda c: True, lambda c: 5., lambda c, p: p * p * 10 / 25)  # slow, then faster and faster
        self.assertAlmostEqual(self.shown()[2][0], (6 * 2.5) ** .5, delta=.01)
        hooks._clocks.clear()
        hooks.timing(lambda c: True, lambda c: 10., lambda c, p: 10 - p)
        self.assertEqual(self.shown(), [])
        self.assertEqual([p["code"] for p in self.f.call("captions_check")["problems"]], ["backwards"])

    def test_fixing_a_spelling_never_cuts_footage(self):
        track = self.make()["track_id"]
        before, cue = self.clips(), self.f.call("captions_get")["captions"][0]
        self.assertTrue(self.f.call("captions_edit", track_id=track, cue_id=cue["cue"], text="Welcome to Knight Rider.")["ok"])
        now = self.f.call("captions_get")["captions"][0]
        self.assertEqual((now["text"], now["start"], now["end"], now["locked"]), ("Welcome to Knight Rider.", cue["start"], cue["end"], True))
        self.assertEqual(self.clips(), before)
        # Made again after a correction in the transcript: the locked one stays, the others are new.
        self.f.call("transcript_correct", "clip", 6, "diamonds.")
        self.assertEqual(self.make(track_id=track)["locked"], 1)
        self.assertEqual([t for _, t in self.shown()], ["Welcome to Knight Rider.", "Um, collect 40 diamonds.", "Then jump now!"])
        self.assertEqual(self.clips(), before)
        self.f.call("captions_edit", track_id=track, cue_id=cue["cue"], start=.6, end=1.4)
        self.assertEqual(self.f.call("captions_get")["captions"][0]["end"], 1.4)
        self.assertFalse(self.f.call("captions_edit", track_id=track, cue_id=cue["cue"], end=99)["ok"])
        self.assertEqual(self.clips(), before)

    def test_kinds_and_taking_a_track_away(self):
        self.make(kind="condensed", name="Short")
        self.assertEqual(self.shown()[1][1], "collect 40 coins.")
        self.f.call("transcript_speaker", "clip", 1, "KITT")
        spoken = self.make(kind="speakers")
        self.assertEqual(self.shown(track_id=spoken["track_id"])[0], (.5, "KITT: Welcome to Knightrider."))
        for row in self.f.call("captions_get")["tracks"]:
            self.f.call("captions_style", track_id=row["id"], remove=True)
        # Nothing is left behind in the project.
        self.assertTrue(all("captions" not in q for q in self.f.core.get_project(self.f.pid)["video"]["seqs"]))
        self.assertFalse(self.f.call("captions_export")["ok"])

    def test_a_translation_stands_beside_the_original_and_keeps_names(self):
        self.f.call("speech_words", ["Knightrider"])
        base = self.make()["track_id"]
        todo = self.f.call("captions_translate", language="es")
        self.assertEqual([row["keep"] for row in todo["left"]], [["Knightrider"], ["40"], []])
        ids = [row["id"] for row in todo["left"]]
        made = self.f.call("captions_translate", language="es", lines={ids[0]: "Bienvenido al Jinete.", ids[1]: "Recoge 40 monedas.", ids[2]: "¡Salta ya!"})
        self.assertEqual((made["translated"], made["refused"]), (2, [dict(id=ids[0], missing=["Knightrider"])]))
        made = self.f.call("captions_translate", language="es", lines={ids[0]: "Bienvenido a Knightrider."})
        self.assertEqual((made["translated"], made["left_total"]), (3, 0))
        self.assertEqual(self.shown(track_id=made["track_id"]), [(.5, "Bienvenido a Knightrider."), (2.5, "Recoge 40 monedas."), (6., "¡Salta ya!")])
        self.assertEqual(self.shown(track_id=base)[0][1], "Welcome to Knightrider.")
        self.f.call("captions_edit", track_id=base, cue_id=ids[2], text="Now jump!")
        self.assertIn("changed", [p["code"] for p in self.f.call("captions_check", track_id=made["track_id"])["problems"]])
        self.assertEqual([row["text"] for row in self.f.call("captions_translate", language="es")["left"]], ["Now jump!"])

    def test_srt_and_vtt_out_and_in(self):
        self.make()
        srt = self.f.call("captions_export")["text"]
        self.assertTrue(srt.startswith("1\n00:00:00,500 --> 00:00:02,000\nWelcome to Knightrider.\n\n2\n"), srt)
        vtt = self.f.call("captions_export", format="vtt")["text"]
        self.assertTrue(vtt.startswith("WEBVTT\n\n1\n00:00:00.500 --> 00:00:02.000\n"), vtt)
        for text in (srt, vtt.replace("\n", "\r\n")):
            self.assertEqual([(a, t) for a, _, t in captions.read(text)], [(500, "Welcome to Knightrider."), (2500, "Um, collect 40 coins."), (6000, "Then jump now!")])
        made = self.f.call("captions_import", text="1\n00:00:06,000 --> 00:00:07,000\n<i>Tied</i> &amp; true\n\n2\n00:00:20,000 --> 00:00:21,500\nAfter the end", name="File")
        self.assertEqual((made["captions"], made["tied"]), (2, 1))
        first = self.clips()[0]
        self.do("trim_left", dict(clip_id=first["id"], delta=2), snap=False)
        self.do("move", dict(clip_ids=[first["id"]], delta=-2), snap=False)
        self.assertEqual(self.shown(track_id=made["track_id"]), [(4., "Tied & true"), (20., "After the end")])
        self.assertFalse(self.f.call("captions_import", text="no captions here")["ok"])

    def test_checks(self):
        text = "1\n00:00:00,000 --> 00:00:01,000\nThis is far too much text to read in a single second\n\n2\n00:00:00,900 --> 00:00:01,100\nHi 中"
        track = self.f.call("captions_import", text=text)["track_id"]
        codes = [p["code"] for p in self.f.call("captions_check", track_id=track)["problems"]]
        self.assertEqual(sorted(codes), ["fast", "glyph", "overlap", "short"])
        self.f.call("captions_style", track_id=track, style=dict(chars=10, lines=1))
        self.assertIn("lines", [p["code"] for p in self.f.call("captions_check", track_id=track)["problems"]])
        for bad in (dict(style=dict(size=9000)), dict(style=dict(glow=1)), dict(preset="nope"), dict(style=dict(font="Arial")), dict(style=dict(weight=123))):
            self.assertFalse(self.f.call("captions_style", track_id=track, **bad)["ok"], bad)
        self.assertEqual(captions.wrap("one two three four", 10), ["one two", "three four"])

    def test_the_export_agrees_with_the_preview(self):
        """tests/ui/captions.test.cjs holds ui/captions.js to the same file."""
        path = Path(__file__).resolve().parents[2] / "tests" / "ui" / "captions-fixture.json"
        for case in json.loads(path.read_text(encoding="utf-8"))["cases"]:
            hooks._clocks.clear()
            if case.get("ramp"):
                hooks.timing(lambda c: True, lambda c: 5., lambda c, p: p * p * 10 / 25)
            rows = captions.pieces(case["seq"], case["track"])
            made = captions_draw.looks(rows, {**captions.STYLE, "mode": case["mode"], "chars": case["chars"]})
            hooks._clocks.clear()
            self.assertEqual([[round(a, 2), round(b, 2), lines, list(lit) if lit else None] for a, b, lines, lit in made], case["looks"], case["name"])

    def test_every_style_can_be_drawn(self):
        rows = [dict(start=0, end=2, text="Go to София now", words=[[0, "Go"], [.5, "to"], [1, "София"], [1.5, "now"]])]
        for name, preset in captions.STYLES.items():
            style = {**captions.STYLE, **preset["style"]}
            looks = captions_draw.looks(rows, style)
            self.assertEqual(len(looks), 1 if style["mode"] == "plain" else 4, name)
            brush = captions_draw.Brush(style, 640, 360, captions_draw.COLORS, 2)
            for _, _, lines, lit in looks:
                self.assertIsNotNone(brush.draw(lines, lit).getbbox(), name)

    def test_lines_are_as_wide_as_the_browser_draws_them(self):
        """Measured with canvas measureText in Edge; without kerning the first line is 577 wide."""
        for style, text, wide in ((dict(), "Jump over the lava and grab coins", 568.28), (dict(), "over", 74.44), (dict(weight=800, size=44), "lava", 92.73),
                                  (dict(weight=800, size=44), "Jump over the lava and grab coins", 750.42), (dict(font="Anton", weight=400, size=84), "coins", 185.14)):
            brush = captions_draw.Brush({**captions.STYLE, **style}, 1280, 720, captions_draw.COLORS, 1)
            self.assertAlmostEqual(brush.length(text, brush.size) / wide, 1, delta=.006, msg=text)
            # The letters reach as far as the length says.
            left, _, right, _ = brush.draw([text], None).getbbox()
            self.assertAlmostEqual(right - left, wide + 2 * brush.outline, delta=.12 * brush.size, msg=text)

    def test_every_font_of_the_kit_has_its_kerning(self):
        context = importlib.import_module("speech_checks.render.context")
        fonts = {hashlib.sha256(base64.b64decode(raw.split(",")[-1])).hexdigest() for bundle in context.font_bundles().values() for raw in bundle["encoded"].values()}
        self.assertEqual(fonts - set(kerning.stored()), set(), "run backend/speech/kerning.py")
        self.assertEqual(kerning.moves(dict(sha256="x", weight=700, bytes=b"no font"), "AV"), (0., 0.))

    def test_a_line_too_wide_for_the_picture_is_made_smaller(self):
        brush = captions_draw.Brush({**captions.STYLE, "size": 60}, 640, 360, captions_draw.COLORS, 1)
        left, _, right, _ = brush.draw(["WAVE TODAY " * 8], None).getbbox()
        self.assertTrue(560 < right - left < 602, (left, right))
        self.assertAlmostEqual(left, 640 - right, delta=3)

    @unittest.skipUnless(FFMPEG, "needs Ducky's FFmpeg")
    def test_shown_captions_are_in_the_exported_picture_at_their_time(self):
        track = self.make(style="highlight")["track_id"]
        self.f.call("captions_style", track_id=track, style=dict(color="#00ff00", hi="#ff0000", outline=0))
        self.f.data.docs["media." + self.f.pid + ".clip"]["has_audio"] = False  # nothing probed it; the picture is what counts here
        project = self.f.core.get_project(self.f.pid)
        with tempfile.TemporaryDirectory() as folder:
            sound = Path(folder) / "sound.wav"
            sound.write_bytes(wav([0] * 160000))
            with mock.patch.object(captions_draw, "FOLDER", [lambda name: Path(folder) / name]):
                request = spec.make_request(project, project["video"]["seqCur"], "webm")
                plan = graph.compile_graph(request, dict(clip=sound))
                self.f.call("captions_style", track_id=track, show=False)
                hidden = self.f.core.get_project(self.f.pid)
                bare = graph.compile_graph(spec.make_request(hidden, hidden["video"]["seqCur"], "webm"), dict(clip=sound))
            self.assertNotIn("overlaid", bare["filter_complex"])
            raw = subprocess.run([FFMPEG, "-v", "error", *plan["input_arguments"], "-filter_complex", plan["filter_complex"].replace("[vout]", "[big]") + ";[big]scale=320:180,format=rgb24[vout]",
                                  "-map", "[vout]", "-f", "rawvideo", "-", "-map", "[aout]", "-f", "null", "-"], capture_output=True, creationflags=NO_WINDOW)
            self.assertEqual(raw.returncode, 0, raw.stderr[-500:])
        size = 320 * 180 * 3

        def colors(second):
            frame = raw.stdout[int(second * 30) * size:(int(second * 30) + 1) * size]
            pixels = list(zip(frame[::3], frame[1::3], frame[2::3]))
            red = [i % 320 for i, (r, g, b) in enumerate(pixels) if r > 120 and g < 90]
            green = [i % 320 for i, (r, g, b) in enumerate(pixels) if g > 120 and r < 90]
            return red, green
        self.assertEqual(colors(.4), ([], []))
        red, green = colors(.6)  # "Welcome" is said: it is lit and stands left of the rest
        self.assertTrue(red and green and max(red) < max(green), (len(red), len(green)))
        late = colors(1.5)[0]  # "Knightrider."
        self.assertTrue(late and sum(late) / len(late) > sum(red) / len(red))
        self.assertEqual(colors(5), ([], []))
        self.assertTrue(colors(6.1)[0])


# What Whisper's libraries, Python and Windows (error 1455) say when an allocation is refused.
NO_MEMORY = re.compile(r"failed to allocate|bad alloc|out of memory|not enough memory|MemoryError|WinError 1455|paging file", re.I)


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
        for _ in range(5):  # one call answers after two minutes at the latest; asking again goes on waiting
            made = f.call("transcribe", "clip", engine=engine, language="en", wait=120)
            if made.get("state") not in ("waiting", "running"):
                break
        # The model needs over a gigabyte: a capped or full PC can't show whether it hears right.
        if made.get("state") == "failed" and NO_MEMORY.search(made.get("error") or ""):
            self.skipTest("not enough memory to load the model: " + made["error"])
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
