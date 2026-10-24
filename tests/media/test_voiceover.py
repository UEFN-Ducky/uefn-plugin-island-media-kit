"""Voice-over lines: the vo field, one line spoken and placed per call, re-speaking a line in place,
microphone takes, and the Auto Trailer build speaking and placing its plan's lines."""
import base64
import copy
import hashlib
import importlib
import io
from pathlib import Path
import sys
import types
import unittest
import wave

pkg = types.ModuleType("vo_checks")
pkg.__path__ = [str(Path(__file__).resolve().parents[2] / "backend")]
sys.modules["vo_checks"] = pkg
contracts = importlib.import_module("vo_checks.contracts")
edit = importlib.import_module("vo_checks.edit")
media = importlib.import_module("vo_checks.media")
voiceover = importlib.import_module("vo_checks.media.voiceover")


class Data:
    def __init__(self):
        self.docs, self.files = {}, {}
    def scope(self): return dict(kind="local", readOnly=False)
    def get(self, key, **kw): return copy.deepcopy(self.docs.get(key))
    def put(self, key, value, **kw): self.docs[key] = copy.deepcopy(value)
    def items(self, prefix=""): return {k: copy.deepcopy(v) for k, v in self.docs.items() if k.startswith(prefix)}
    def delete(self, key): self.docs.pop(key, None)
    def put_file(self, path, raw): self.files[path] = bytes(raw)
    def get_file(self, path): return self.files.get(path)


def wav(seconds, rate=8000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as take:
        take.setnchannels(1); take.setsampwidth(2); take.setframerate(rate)
        take.writeframes(b"\x00\x00" * int(seconds * rate))
    return buf.getvalue()


SPOKEN = []


def fake_voice(text, voice):
    """Half a second per word, so a longer line makes longer audio."""
    SPOKEN.append((text, voice))
    return wav(.5 * len(text.split())), "audio/wav"


class Fixture:
    def __init__(self):
        SPOKEN.clear()
        voiceover.synthesize = fake_voice
        self.data = Data()
        api = types.SimpleNamespace(data=self.data, plugin_id="fixture", changeset=types.SimpleNamespace(record=lambda **kw: None))
        self.core = contracts.Core(api)
        self.projects = contracts.build(api, self.core)
        self.edit = edit.build(api, self.core)
        self.media = media.build(api, self.core)
        self.pid = self.projects["imk_project_create"]("Voices")["item"]["id"]

    def rev(self):
        return self.core.get_project(self.pid)["revision"]

    def project(self):
        return self.core.get_project(self.pid)

    def row(self, mid):
        return next(m for m in self.project()["video"]["media"] if m["id"] == mid)

    def current(self):
        video = self.project()["video"]
        return next(q for q in video["seqs"] if q["id"] == video["seqCur"])

    def asset(self, raw, mime, name):
        begun = self.media["imk_asset_begin"](self.pid, name, mime, len(raw), hashlib.sha256(raw).hexdigest())
        aid = begun["item"]["id"]
        self.media["imk_asset_putchunk"](aid, 0, base64.b64encode(raw).decode(), hashlib.sha256(raw).hexdigest())
        assert self.media["imk_asset_commit"](aid)["ok"]
        return aid


class VoField(unittest.TestCase):
    def test_vo_is_validated_and_kept(self):
        f = Fixture()
        aid = f.asset(wav(1), "audio/wav", "line.wav")
        put = lambda fields: f.media["imk_media_put"](f.pid, "line", fields, f.rev())
        base = dict(asset_ref=aid, name="line.wav", kind="audio", duration=1)
        self.assertTrue(put(dict(base, vo=dict(text="Drop in!", voice="windows:David", source="tts")))["ok"])
        self.assertEqual(f.row("line")["vo"], dict(text="Drop in!", voice="windows:David", source="tts"))
        for bad in (dict(text="x" * 4001), dict(text="ok", source="robot"), dict(text="ok", voice="v" * 201), "words"):
            self.assertFalse(put(dict(base, vo=bad))["ok"], bad)
        self.assertEqual(f.row("line")["vo"]["text"], "Drop in!")
        # A put that does not mention vo (a rename) keeps the words; vo=None clears them.
        self.assertTrue(put(dict(base, name="renamed.wav"))["ok"])
        self.assertEqual(f.row("line")["vo"]["text"], "Drop in!")
        self.assertTrue(put(dict(base, vo=None))["ok"])
        self.assertNotIn("vo", f.row("line"))
        png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
        still = f.asset(png, "image/png", "still.png")
        refused = f.media["imk_media_put"](f.pid, "still", dict(asset_ref=still, name="still.png", kind="image", duration=5, vo=dict(text="no")), f.rev())
        self.assertFalse(refused["ok"])


class MusicAndSfxFields(unittest.TestCase):
    def test_music_and_sfx_settings_are_kept_on_audio_rows(self):
        f = Fixture()
        aid = f.asset(wav(1), "audio/wav", "beat.wav")
        put = lambda mid, fields: f.media["imk_media_put"](f.pid, mid, fields, f.rev())
        base = dict(asset_ref=aid, name="beat.wav", kind="audio", duration=1)
        self.assertTrue(put("beat", dict(base, music=dict(bpm=128, style="edm")))["ok"])
        got = f.media["imk_media_get"](f.pid, "beat")["item"]
        self.assertEqual(got["music"], dict(bpm=128, style="edm"))
        self.assertTrue(put("beat", dict(base, name="renamed.wav"))["ok"])  # a rename keeps it
        self.assertEqual(f.row("beat")["music"]["bpm"], 128)
        self.assertTrue(put("pop", dict(base, sfx=dict(preset="pop")))["ok"])
        self.assertEqual(f.row("pop")["sfx"], dict(preset="pop"))
        self.assertFalse(put("bad", dict(base, music="edm"))["ok"])
        png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
        still = f.asset(png, "image/png", "still.png")
        self.assertFalse(put("still", dict(asset_ref=still, name="still.png", kind="image", duration=5, music=dict(bpm=1)))["ok"])


class GenerateAndPlace(unittest.TestCase):
    def test_each_call_speaks_one_line_and_places_it_on_the_voice_over_track(self):
        f = Fixture()
        first = f.media["imk_voiceover_generate"](f.pid, "Welcome to Duck Island", "windows:David", at=2.5)
        self.assertTrue(first["ok"], first)
        item = first["item"]
        self.assertEqual(item["vo"], dict(text="Welcome to Duck Island", voice="windows:David", source="tts"))
        self.assertEqual(item["kind"], "audio")
        self.assertAlmostEqual(item["duration"], 2.0, places=3)
        self.assertEqual(first["placed"]["start"], 2.5)
        seq = f.current()
        lanes = seq["lanes"]
        main = next(i for i, l in enumerate(lanes) if l.get("main"))
        self.assertTrue(lanes[main + 1].get("vo"), "the voice-over track sits right under the main track")
        clip = next(c for c in seq["clips"] if c["id"] == first["placed"]["clip_id"])
        self.assertEqual((clip["start"], clip["in"], clip["out"], clip["track"]), (2.5, 0, item["duration"], lanes[main + 1]["id"]))
        # A line that would talk over the one before starts when it ends; both share one track.
        second = f.media["imk_voiceover_generate"](f.pid, "Build and battle", "windows:David", at=3)
        self.assertAlmostEqual(second["placed"]["start"], 4.5, places=4)
        self.assertEqual(second["placed"]["track"], first["placed"]["track"])
        # A sequence without a time appends after the last line; neither only stores the line.
        third = f.media["imk_voiceover_generate"](f.pid, "Play now", "", sequence_id=f.project()["video"]["seqCur"])
        self.assertAlmostEqual(third["placed"]["start"], 6.0, places=4)
        stored = f.media["imk_voiceover_generate"](f.pid, "Kept for later", "")
        self.assertTrue(stored["ok"])
        self.assertNotIn("placed", stored)
        self.assertEqual(len([c for c in f.current()["clips"] if c["track"] == first["placed"]["track"]]), 3)
        # The island code is read digit by digit; the line keeps the code as written.
        code = f.media["imk_voiceover_generate"](f.pid, "Code 2526-4374-4646", "")
        self.assertEqual(code["item"]["vo"]["text"], "Code 2526-4374-4646")
        self.assertEqual(SPOKEN[-1][0], "Code 2 5 2 6, 4 3 7 4, 4 6 4 6")
        # The line is undoable like any timeline edit.
        undo = f.edit["imk_timeline_undo"](f.pid, "", f.rev())
        self.assertTrue(undo["ok"], undo)
        self.assertEqual(len([c for c in f.current()["clips"] if c["track"] == first["placed"]["track"]]), 2)

    def test_bad_time_and_empty_text_are_refused(self):
        f = Fixture()
        self.assertFalse(f.media["imk_voiceover_generate"](f.pid, "", "")["ok"])
        self.assertFalse(f.media["imk_voiceover_generate"](f.pid, "Hello there", "", at=-1)["ok"])
        self.assertFalse(f.media["imk_voiceover_generate"](f.pid, "Hello there", "", at="soon")["ok"])
        self.assertEqual(SPOKEN, [], "nothing is spoken for a refused call")


class UpdateInPlace(unittest.TestCase):
    def test_respeaking_keeps_the_row_and_refits_its_clips(self):
        f = Fixture()
        made = f.media["imk_voiceover_generate"](f.pid, "Drop in now", "windows:David", at=1)
        after = f.media["imk_voiceover_generate"](f.pid, "Next line", "windows:David", at=3)
        mid, old_asset = made["item"]["id"], made["item"]["asset_ref"]
        self.assertEqual(after["placed"]["start"], 3)
        updated = f.media["imk_voiceover_update"](f.pid, mid, "Drop in now and claim the crown")
        self.assertTrue(updated["ok"], updated)
        row = f.row(mid)
        self.assertNotEqual(row["asset_ref"], old_asset)
        self.assertEqual(row["vo"], dict(text="Drop in now and claim the crown", voice="windows:David", source="tts"))
        self.assertAlmostEqual(row["duration"], 3.5, places=3)
        self.assertEqual(SPOKEN[-1][1], "windows:David", "the line's own voice is kept")
        self.assertEqual(updated["clips_refit"], 1)
        clips = {c["mediaId"]: c for c in f.current()["clips"]}
        self.assertEqual((clips[mid]["start"], clips[mid]["in"], clips[mid]["out"]), (1, 0, row["duration"]))
        self.assertAlmostEqual(clips[after["item"]["id"]]["start"], 4.5, places=3)
        self.assertEqual(f.data.get("asset." + old_asset)["status"], "deleted", "the old audio is retired")
        # Another voice, same words.
        again = f.media["imk_voiceover_update"](f.pid, mid, voice="windows:Zira")
        self.assertTrue(again["ok"], again)
        self.assertEqual(f.row(mid)["vo"]["voice"], "windows:Zira")
        self.assertFalse(f.media["imk_voiceover_update"](f.pid, "missing", "x")["ok"])


class MicrophoneTake(unittest.TestCase):
    def test_take_keeps_its_words_and_is_placed(self):
        f = Fixture()
        take = base64.b64encode(wav(1.5)).decode()
        saved = f.media["imk_voiceover_save"](f.pid, take, "audio/wav", text="Welcome back", at=4)
        self.assertTrue(saved["ok"], saved)
        self.assertEqual(saved["item"]["vo"], dict(text="Welcome back", voice="", source="mic"))
        self.assertEqual(saved["placed"]["start"], 4)
        self.assertEqual(SPOKEN, [], "a microphone take is never spoken by a voice")


def fake_mp4():
    return b"\x00\x00\x00\x18ftypisom" + b"\x00" * 64


class TrailerBuild(unittest.TestCase):
    def test_build_speaks_every_line_and_places_it_at_its_time(self):
        f = Fixture()
        aid = f.asset(fake_mp4(), "video/mp4", "run.mp4")
        scenes = [dict(id=i, start=i * 6, end=i * 6 + 6, tag="Scene", score=40 + (i * 17) % 60, flag=None) for i in range(20)]
        put = f.media["imk_media_put"](f.pid, "run", dict(asset_ref=aid, name="run.mp4", kind="video", w=1920, h=1080, duration=120, scenes=scenes), f.rev())
        self.assertTrue(put["ok"], put)
        brief = dict(title="Duck Island", idea="Build forts, battle friends, claim the crown", island_code="1234-5678-9012",
                     ai_voiceover=True, voice="windows:David", style=dict(type="gameplay", mood="hype", look="vibrant"))
        planned = f.edit["imk_trailer_plan"](f.pid, "", brief, 24, 1)
        self.assertTrue(planned["ok"], planned)
        lines = planned["item"]["voiceover"]
        self.assertTrue(lines)
        # A stale revision is refused before anything is spoken.
        stale = f.edit["imk_trailer_build"](f.pid, "", planned["item"], f.rev() - 1)
        self.assertEqual(stale.get("code"), "revision_conflict")
        self.assertEqual(SPOKEN, [])
        built = f.edit["imk_trailer_build"](f.pid, "", planned["item"], f.rev())
        self.assertTrue(built["ok"], built)
        self.assertEqual(built["voiceover_spoken"], len(lines))
        self.assertEqual([s[1] for s in SPOKEN], ["windows:David"] * len(lines))
        seq = f.current()
        vo_lane = next(l for l in seq["lanes"] if l.get("vo"))
        placed = sorted((c for c in seq["clips"] if c["track"] == vo_lane["id"]), key=lambda c: c["start"])
        self.assertEqual(len(placed), len(lines))
        rows = {m["id"]: m for m in f.project()["video"]["media"]}
        self.assertEqual([rows[c["mediaId"]]["vo"]["text"] for c in placed], [l["text"] for l in lines])
        cursor = 0
        for clip, line in zip(placed, lines):
            self.assertGreaterEqual(clip["start"] + 1e-6, line["at"])
            self.assertGreaterEqual(clip["start"] + 1e-6, cursor, "lines never talk over each other")
            cursor = clip["start"] + (clip["out"] - clip["in"])
        self.assertTrue(all(c.get("volume", 1) == 1 for c in placed), "every line plays at full volume")
        # Building the same plan again reuses the spoken lines.
        before = len(SPOKEN)
        again = f.edit["imk_trailer_build"](f.pid, "", planned["item"], f.rev())
        self.assertTrue(again["ok"], again)
        self.assertEqual(again["voiceover_spoken"], 0)
        self.assertEqual(len(SPOKEN), before)


if __name__ == "__main__":
    unittest.main()
