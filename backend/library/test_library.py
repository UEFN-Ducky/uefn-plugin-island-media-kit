"""Search inside the footage: a generated recording with known cuts, movement, sound and text."""
import array
import copy
import hashlib
import importlib
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch

pkg = types.ModuleType("library_checks")
pkg.__path__ = [str(Path(__file__).resolve().parents[1])]
sys.modules["library_checks"] = pkg
contracts = importlib.import_module("library_checks.contracts")
library = importlib.import_module("library_checks.library")
index = importlib.import_module("library_checks.library.index")
search = importlib.import_module("library_checks.library.search")
ocr = importlib.import_module("library_checks.library.ocr")
speech = importlib.import_module("library_checks.speech.transcribe")
linked = importlib.import_module("library_checks.media.linked")
runtime = importlib.import_module("library_checks.render.runtime")
HIDE = dict(creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def find_ffmpeg():
    installed = Path(os.environ.get("LOCALAPPDATA") or "") / "Programs/UEFN Ducky/_internal/tools/ffmpeg/ffmpeg.exe"
    return str(installed) if installed.is_file() else shutil.which("ffmpeg")


class Data:
    def __init__(self):
        self.docs, self.read_only = {}, False
    def scope(self): return dict(kind="local", readOnly=self.read_only)
    def get(self, key, **kw): return copy.deepcopy(self.docs.get(key))
    def put(self, key, value, **kw): self.docs[key] = copy.deepcopy(value)
    def items(self, prefix=""): return {k: copy.deepcopy(v) for k, v in self.docs.items() if k.startswith(prefix)}
    def delete(self, key): self.docs.pop(key, None)


def document(**more):
    base = dict(version=index.VERSION, duration=60., bin=.5, cuts=[], motion=[.01] * 120, loud=[-30.] * 120,
                beats=[], text=[], text_state="read", has_video=True, has_sound=True)
    return dict(base, **more)


class Project:
    """A project with one source whose index is given, or made from a real file."""
    def __init__(self, doc=None, path=None, duration=60., **row):
        self.data, self.records = Data(), []
        self.api = types.SimpleNamespace(data=self.data, plugin_id="fixture", is_enabled=lambda: True,
                                         changeset=types.SimpleNamespace(record=lambda **kw: self.records.append(kw)))
        self.core = contracts.Core(self.api)
        self.core.emit = lambda *a, **kw: None
        self.pid = contracts.build(self.api, self.core)["imk_project_create"]("Search")["item"]["id"]
        self.call = library.build(self.api, self.core, {})
        aid, sha = "a" * 32, "0" * 64
        asset = dict(id=aid, status="ready", sha256=sha)
        if path:
            sha = hashlib.sha256(Path(path).read_bytes()).hexdigest()
            stat = linked._identity(Path(path))
            self.data.put("link." + aid, dict(path=str(path), source_stat=stat))
            asset.update(storage="linked", linked_source_id=aid, source_stat=stat, sha256=sha)
        self.data.put("asset." + aid, asset)
        if doc:
            self.data.put(library.STORE + sha, doc)
        self.edit(lambda p: p["video"]["media"].append(dict(dict(id="run", name="Run", kind="video", asset_ref=aid,
                                                                duration=duration), **row)))

    def edit(self, change):
        def fn(project):
            change(project)
            return project
        out = self.core.mutate(self.pid, self.core.get_project(self.pid)["revision"], "fixture", fn)
        assert out["ok"], out

    def say(self, *words):
        self.data.put("transcript." + self.pid + ".run", speech.columns([(at, at + .4, text, sure) for at, text, sure in words], 60))

    def find(self, query="", **kw):
        out = self.call["imk_footage_search"](self.pid, query, **kw)
        assert out["ok"], out
        return out


class Finding(unittest.TestCase):
    def test_find_jump_gives_three_ranges(self):
        motion = [.01] * 120
        motion[80:83] = [.2, .3, .2]
        box = Project(document(motion=motion, text=[dict(start=30, end=34, text="JUMP PAD", seen=3)]))
        box.say((11.9, "big", .9), (12.4, "jump", .91), (12.9, "here", .9))
        rows = box.find("find jump")["items"]
        self.assertEqual([r["evidence"][0]["kind"] for r in rows], ["words", "text", "motion"])
        self.assertEqual([r["at"] for r in rows], [12.4, 30, 40.5])
        self.assertEqual(rows[0]["confidence"], .91)
        self.assertIn("big jump here", rows[0]["reason"])
        self.assertIn("candidate only", rows[2]["reason"])
        self.assertLess(rows[2]["confidence"], .5)
        for row in rows:
            self.assertTrue(0 <= row["start"] <= row["at"] < row["end"] <= 60)
            self.assertLessEqual(row["end"] - row["start"], 8)

    def test_word_forms_phrases_and_typos(self):
        box = Project(document())
        box.say((5, "jumped", .8), (20, "secret", .9), (20.5, "shortcut", .9), (40, "secret", .9))
        self.assertEqual([r["at"] for r in box.find("jumping")["items"]], [5])
        phrase = box.find("secret shortcut")["items"]
        self.assertEqual(phrase[0]["at"], 20)
        self.assertGreater(phrase[0]["confidence"], phrase[-1]["confidence"])
        self.assertEqual(box.find("shortcutt")["items"][0]["at"], 20.5)
        self.assertEqual(box.find("elephant")["total"], 0)

    def test_a_corrected_word_is_found_by_its_right_spelling(self):
        box = Project(document())
        box.say((7, "tilted", .9), (7.5, "flowers", None))
        doc = box.data.get("transcript." + box.pid + ".run")
        speech.put_fix(doc, 1, 1, "Towers")
        box.data.put("transcript." + box.pid + ".run", doc)
        self.assertEqual([r["at"] for r in box.find("towers")["items"]], [7.5])
        self.assertEqual(box.find("flowers")["total"], 0)

    def test_evidence_at_one_moment_is_one_stronger_hit(self):
        loud = [-30.] * 120
        loud[25] = -8.
        box = Project(document(loud=loud))
        box.say((12.4, "crash", .7))
        rows = box.find("loud crash")["items"]
        self.assertEqual(len(rows), 1)
        self.assertEqual({e["kind"] for e in rows[0]["evidence"]}, {"words", "loud"})
        self.assertGreater(rows[0]["confidence"], .7)

    def test_kinds(self):
        loud = [-30.] * 120
        loud[60:66] = [-80.] * 6
        box = Project(document(cuts=[dict(at=20., score=.6), dict(at=40., score=.9)], loud=loud,
                               motion=[.02] * 100 + [0.] * 20,
                               beats=[dict(start=0, end=20, bpm=120., first=.25, strength=.8)]))
        self.assertEqual([r["at"] for r in box.find("scenes")["items"]], [40, 20, 0])
        self.assertEqual([r["at"] for r in box.find(kinds=["quiet"])["items"]], [30])
        self.assertEqual([r["at"] for r in box.find("still")["items"]], [50])
        beat = box.find("beat")["items"][0]
        self.assertEqual((beat["start"], beat["end"]), (.25, 4.25))
        self.assertEqual(beat["evidence"][0]["beats"][:3], [.25, .75, 1.25])
        self.assertEqual(box.find("loud")["total"], 0)
        self.assertEqual(box.find("scenes", limit=1, offset=1)["items"][0]["at"], 20)
        self.assertFalse(box.call["imk_footage_search"](box.pid, "")["ok"])
        self.assertFalse(box.call["imk_footage_search"](box.pid, "x", kinds=["smell"])["ok"])

    def test_markers_follow_the_clip_to_the_source(self):
        box = Project(document())
        def change(project):
            project["video"]["seqs"][0].update(name="Trailer", markers=[3, dict(t=5, name="Best jump"), 50],
                clips=[dict(id="c", mediaId="run", start=2, speed=2, **{"in": 10, "out": 20})])
        box.edit(change)
        self.assertEqual([r["at"] for r in box.find("markers")["items"]], [12, 16])
        named = box.find("jump", kinds=["marker"])["items"]
        self.assertEqual([r["at"] for r in named], [16])
        self.assertIn("Best jump", named[0]["reason"])

    def test_a_seen_range_stays_in_its_shot(self):
        motion = [.01] * 120
        motion[41:44] = [.3] * 3
        row = Project(document(motion=motion, cuts=[dict(at=20.4, score=.8)])).find("action")["items"][0]
        self.assertEqual(row["start"], 20.5)
        motion[41:44] = [.01] * 3
        motion[39:43] = [.2, .2, .3, .3]
        row = Project(document(motion=motion, cuts=[dict(at=20.4, score=.8)])).find("action")["items"][0]
        self.assertEqual(row["start"], 20.4)

    def test_says_what_was_not_searched(self):
        out = Project().find("jump")
        self.assertEqual(out["items"], [])
        self.assertEqual(out["not_searched"], [dict(media_id="run", name="Run", what=["footage", "words"])])
        old = Project(document(version=0)).find("loud")
        self.assertIn("footage", old["not_searched"][0]["what"])


class Order(unittest.TestCase):
    def setUp(self):
        self.box = Project()
        self.box.edit(lambda p: p["video"]["media"].extend([
            dict(id="fight", name="Boss fight", kind="video", asset_ref="b" * 32, duration=90, size=9),
            dict(id="song", name="Theme", kind="audio", asset_ref="c" * 32, duration=30, size=5)]))
        for aid, sha in (("b", "0"), ("c", "1")):
            self.box.data.put("asset." + aid * 32, dict(id=aid * 32, status="ready", sha256=sha * 64))

    def do(self, call, /, ok=True, **kw):
        out = self.box.call["imk_library_" + call](self.box.pid, **kw)
        self.assertEqual(out["ok"], ok, out)
        return out

    def ids(self, **kw):
        return [r["media_id"] for r in self.do("list", **kw)["items"]]

    def undo(self, record):
        for step in record["inverse"]:
            out = self.box.call[step["command"]](**step["params"])
            self.assertTrue(out["ok"], out)

    def test_filter_gameplay_with_four_stars(self):
        self.do("folder", name="Gameplay")
        self.do("set", media_ids=["run", "fight"], fields=dict(folder="gameplay"))
        self.do("set", media_ids="fight", fields=dict(stars=4, add_tags=["Boss", "boss"], color="red", favourite=True))
        self.do("set", media_ids="run", fields=dict(stars=2))
        self.assertEqual(self.ids(folder="Gameplay", stars=4), ["fight"])
        self.assertEqual(self.ids(folder="Gameplay"), ["run", "fight"])
        self.assertEqual(self.ids(tag="BOSS"), ["fight"])
        self.assertEqual(self.ids(query="bos fig"), ["fight"])
        self.assertEqual(self.ids(color="red", show="favourites"), ["fight"])
        self.assertEqual(self.ids(kind="audio"), ["song"])
        self.assertEqual(self.ids(sort="stars"), ["fight", "run", "song"])
        self.assertEqual(self.ids(sort="name"), ["fight", "run", "song"])
        self.assertEqual(self.do("list")["tags"], ["Boss"])

    def test_used_and_duplicates(self):
        self.box.edit(lambda p: p["video"]["seqs"][0].update(clips=[dict(id=str(n), mediaId="run", start=n) for n in range(2)]))
        row = self.do("list")["items"][0]
        self.assertEqual([u["clips"] for u in row["used"]], [2])
        self.assertEqual(self.ids(show="unused"), ["fight", "song"])
        self.assertEqual(self.ids(show="duplicates"), ["run", "fight"])
        self.assertEqual(row["duplicates"], ["fight"])

    def test_undo_and_defaults(self):
        made = self.do("folder", name="Best")["item"]["id"]
        self.do("set", media_ids="run", fields=dict(folder=made, stars=5))
        before = self.box.data.get("library." + self.box.pid)
        self.assertEqual(self.do("folder", folder_id=made, remove=True)["freed"], 1)
        self.undo(self.box.records[-1])
        self.assertEqual(self.box.data.get("library." + self.box.pid), before)
        self.do("set", media_ids="run", fields=dict(folder="", stars=0))
        self.assertEqual(self.box.data.get("library." + self.box.pid)["items"], {}, "a default is not stored")
        self.undo(self.box.records[-1])
        self.assertEqual(self.box.data.get("library." + self.box.pid), before)

    def test_refusals(self):
        self.do("folder", name="A")
        for kw in (dict(fields=dict(stars=9)), dict(fields=dict(color="pink")), dict(fields=dict(folder="nope")), dict(fields=dict(x=1)), dict()):
            self.do("set", ok=False, media_ids="run", **kw)
        self.do("set", ok=False, media_ids="ghost", fields=dict(stars=1))
        self.do("folder", ok=False, name="a")
        self.do("folder", ok=False, name="  ")
        self.do("list", ok=False, folder="nope")
        self.box.data.read_only = True
        self.do("folder", ok=False, name="B")


class Moved(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="imk-moved-test-")
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "takes"
        self.home.mkdir()
        self.file = self.home / "run.mp4"
        self.file.write_bytes(b"real footage" * 5000)
        self.box = Project(path=self.file, source_kind="linked", linked_source_id="a" * 32)
        asset = dict(self.box.data.get("asset." + "a" * 32), size=self.file.stat().st_size, name="run.mp4")
        self.box.data.put("asset." + "a" * 32, asset)
        self.box.edit(lambda p: p["video"]["media"][0].update(source_stat=asset["source_stat"]))

    def state(self):
        return self.box.call["imk_library_list"](self.box.pid)["items"][0]["state"]

    def relink(self, **kw):
        out = self.box.call["imk_library_relink"](self.box.pid, **kw)
        self.assertTrue(out["ok"], out)
        job = out["item"]
        for _ in range(200):
            if job["status"] != "running":
                return job
            time.sleep(.05)
            job = self.box.call["imk_library_relink_status"](job["id"])["item"]
        self.fail(job)

    def ready(self, path):
        self.assertEqual(self.state(), "ready")
        asset = self.box.data.get("asset." + "a" * 32)
        self.assertEqual(linked.resolve_linked_source(self.box.data, asset), path)
        row = self.box.core.get_project(self.box.pid)["video"]["media"][0]
        self.assertEqual(row["source_stat"], contracts.lossless_source_stat(asset["source_stat"]), "the row still saves")

    def test_a_moved_and_renamed_file_is_found(self):
        self.assertEqual(self.state(), "ready")
        moved = self.home / "old" / "take 7.mp4"
        moved.parent.mkdir()
        self.file.rename(moved)
        decoy = self.home / "run.mp4"
        decoy.write_bytes(b"fake footage" * 5000)
        self.assertEqual(self.state(), "missing")
        job = self.relink()
        self.assertEqual([(f["media_id"], f["file"]) for f in job["found"]], [("run", "take 7.mp4")], job)
        self.assertNotIn(self.tmp.name, str(job), "the place stays private")
        self.ready(moved)

    def test_a_renamed_folder_and_a_touched_file(self):
        os.utime(self.file, (1, 1))
        self.assertEqual(self.state(), "missing")
        self.assertEqual(len(self.relink()["found"]), 1)
        self.home.rename(self.home.with_name("renamed"))
        self.assertEqual(len(self.relink(media_id="run")["found"]), 1)
        self.ready(self.home.with_name("renamed") / "run.mp4")

    def test_another_place_and_a_wrong_file(self):
        with tempfile.TemporaryDirectory() as other:
            wrong, right = Path(other) / "a.mp4", Path(other) / "deep" / "b.mp4"
            right.parent.mkdir()
            wrong.write_bytes(b"fake footage" * 5000)
            before = self.box.data.items()
            shutil.move(self.file, right)
            self.assertEqual(self.relink()["found"], [])
            self.assertEqual(self.box.data.items(), before)
            self.assertFalse(self.box.call["imk_library_relink"](self.box.pid, path="nowhere.mp4")["ok"])
            self.assertEqual(self.relink(path=str(wrong))["found"][0]["file"], "b.mp4", "looks beside the picked file")
            self.ready(right)

    def test_a_failed_change_leaves_everything_as_it_was(self):
        self.file.rename(self.home / "new.mp4")
        before = self.box.data.items()
        with patch.object(self.box.core, "mutate", return_value=dict(ok=False, code="storage_error")):
            self.assertEqual(self.relink()["status"], "failed")
        self.assertEqual(self.box.data.items(), before)


class Listening(unittest.TestCase):
    def test_beat_tempo_and_place(self):
        for bpm in (90, 128, 150):
            with self.subTest(bpm=bpm):
                levels = [-50.] * (40 * index.HOPS)
                step = 60 / bpm
                for k in range(int(39.5 / step)):
                    at = int((.3 + k * step) * index.HOPS)
                    levels[at:at + 4] = [-10, -16, -24, -36]
                rows = index.beats(levels)
                self.assertEqual(len(rows), 1, rows)
                self.assertAlmostEqual(rows[0]["bpm"], bpm, delta=bpm * .01)
                self.assertLess(abs((rows[0]["first"] - .3 + step / 2) % step - step / 2), .05)

    def test_noise_and_silence_have_no_beat(self):
        import random
        dice = random.Random(3)
        self.assertEqual(index.beats([-40 + dice.random() * 10 for _ in range(2000)]), [])
        self.assertEqual(index.beats([-90.] * 2000), [])

    def test_levels_across_split_blocks(self):
        ears = index.Listener()
        pcm = array.array("h", [int(16384 * math.sin(n / 3)) for n in range(1600)]).tobytes()
        for n in range(0, len(pcm), 333):
            ears.take(pcm[n:n + 333])
        self.assertEqual(len(ears.levels), 10)
        self.assertAlmostEqual(ears.levels[5], -9, delta=.3)


@unittest.skipUnless(find_ffmpeg(), "no FFmpeg on this PC")
class RealFile(unittest.TestCase):
    """0-6 s calm blue, 6-12 s fast noise with a bang at 9, 12-18 s black with text; sound off after 12."""
    @classmethod
    def setUpClass(cls):
        cls.ffmpeg = find_ffmpeg()
        cls.tmp = tempfile.TemporaryDirectory(prefix="imk-library-test-")
        cls.clip = Path(cls.tmp.name) / "run.mkv"
        words = "drawtext=text='VICTORY ROYALE':fontsize=80:fontcolor=white:x=(w-tw)/2:y=(h-th)/2"
        cls.has_text = True
        for overlay in (words, "null"):
            graph = ("color=0x2040a0:s=1280x720:r=30:d=6[a];nullsrc=s=160x90:r=30:d=6,geq=random(1)*255:128:128,"
                     "scale=1280:720:flags=neighbor,setsar=1[b];color=black:s=1280x720:r=30:d=6," + overlay +
                     "[c];[a]format=yuv420p[a1];[b]format=yuv420p[b1];[c]format=yuv420p[c1];[a1][b1][c1]concat=n=3:v=1:a=0[v];"
                     "aevalsrc='if(gte(t,12),0,if(between(t,9,9.4),.8,.02)*sin(880*t))':s=48000:d=18[s]")
            made = subprocess.run([cls.ffmpeg, "-v", "error", "-y", "-filter_complex", graph, "-map", "[v]", "-map", "[s]",
                                   "-c:v", "mpeg4", "-q:v", "3", "-c:a", "pcm_s16le", str(cls.clip)],
                                  capture_output=True, timeout=120, **HIDE)
            if made.returncode == 0:
                break
            cls.has_text = False     # this FFmpeg has no usable font
        assert made.returncode == 0, made.stderr.decode(errors="replace")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def index(self, box, **kw):
        with patch.object(runtime, "_helper", return_value=(lambda: (Path(self.ffmpeg), None), None)):
            job = box.call["imk_footage_index"](box.pid, **kw)["item"]
            for _ in range(1200):
                job = box.call["imk_footage_status"](job["id"])["item"]
                if job["status"] not in ("queued", "running"):
                    return job
                time.sleep(.05)
        self.fail(job)

    def test_every_hit_plays_its_range(self):
        # Short runs, so moments are also right after the first one.
        box = Project(path=self.clip, duration=18., has_audio=True)
        with patch.object(index, "SEGMENT", 7):
            job = self.index(box)
        self.assertEqual((job["status"], job["failed"], job["progress"]), ("completed", [], 100), job)
        self.assertEqual(sorted(round(r["at"]) for r in box.find("scenes")["items"]), [0, 6, 12])
        fast = box.find("action")["items"][0]
        self.assertTrue(6 <= fast["start"] and fast["end"] <= 12.05, fast)
        bang = box.find("loud")["items"]
        self.assertEqual(len(bang), 1, bang)
        self.assertAlmostEqual(bang[0]["at"], 9, delta=.5)
        self.assertAlmostEqual(box.find("quiet")["items"][0]["at"], 12, delta=.5)
        found = fast, bang[0]
        if self.has_text and ocr.engine()[0] and box.find("loud")["not_searched"] == []:
            text = box.find("victory", kinds=["text"])["items"]
            self.assertTrue(text, box.data.items(library.STORE))
            self.assertAlmostEqual(text[0]["at"], 12, delta=2.01)
            found += (text[0],)
        for row in found:
            asset = box.data.get("asset." + row["asset_ref"])
            out = subprocess.run([self.ffmpeg, "-v", "error", "-xerror", "-ss", str(row["start"]), "-t", str(row["end"] - row["start"]),
                                  "-i", str(linked.resolve_linked_source(box.data, asset)), "-vf", "fps=30,scale=2:2,format=gray",
                                  "-f", "rawvideo", "-"], capture_output=True, timeout=60, **HIDE)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertAlmostEqual(len(out.stdout) / 4 / 30, row["end"] - row["start"], delta=.1)

    def test_indexed_once_then_forgotten(self):
        box = Project(path=self.clip, duration=18.)
        box.data.put(library.STORE + "f" * 64, dict(version=1))
        self.assertEqual(self.index(box, text=False)["ready"], ["run"])
        self.assertEqual(len(box.data.items(library.STORE)), 1, "an index without a file goes")
        self.assertEqual(self.index(box, text=False)["ready"], [])
        undo = box.records[-1]["inverse"][0]
        self.assertTrue(box.call[undo["command"]](**undo["params"])["removed"])
        self.assertEqual(self.index(box, text=False)["ready"], ["run"])

    def test_silent_video_sound_only_and_a_broken_file(self):
        mute, tone, bad = (Path(self.tmp.name) / n for n in ("mute.mkv", "tone.wav", "bad.mkv"))
        for args, out in ((["-i", "color=gray:s=320x180:r=10:d=3", "-c:v", "ffv1"], mute), (["-i", "sine=d=3"], tone)):
            subprocess.run([self.ffmpeg, "-v", "error", "-y", "-f", "lavfi", *args, str(out)], check=True, timeout=60, **HIDE)
        bad.write_bytes(b"not a video" * 99)
        shots = importlib.import_module("library_checks.media.shots")
        for start in (0, 1):
            self.assertEqual(shots.detect(self.ffmpeg, mute, lambda: None, start=start)["cuts"], [])
        self.assertEqual([round(c["seconds"]) for c in shots.detect(self.ffmpeg, self.clip, lambda: None, start=3)["cuts"]], [6, 12])
        box = Project(path=mute, duration=3.)
        self.assertEqual(self.index(box, text=False)["status"], "completed")
        self.assertEqual(box.find("still")["items"][0]["end"], 3)
        self.assertEqual(box.find("quiet")["total"], 0)
        box = Project(path=tone, duration=3., kind="audio")
        self.assertEqual(self.index(box)["status"], "completed")
        self.assertEqual(box.find("scenes")["total"], 0)
        box = Project(path=bad, duration=3.)
        job = self.index(box, text=False)
        self.assertEqual((job["status"], len(job["failed"])), ("failed", 1))
        self.assertEqual(box.data.items(library.STORE), {})

    def test_stop_and_read_only(self):
        box = Project(path=self.clip, duration=18.)
        for _ in range(2):
            self.assertTrue(linked._SLOTS.acquire(timeout=5))
        try:
            job = box.call["imk_footage_index"](box.pid)["item"]
            self.assertTrue(box.call["imk_footage_index"](box.pid)["already_running"])
            self.assertEqual(box.call["imk_footage_cancel"](job["id"])["item"]["status"], "cancelled")
        finally:
            for _ in range(2):
                linked._SLOTS.release()
        time.sleep(.5)
        self.assertEqual(box.call["imk_footage_status"](job["id"])["item"]["status"], "cancelled")
        self.assertEqual(box.data.items(library.STORE), {})
        box.data.read_only = True
        self.assertFalse(box.call["imk_footage_index"](box.pid)["ok"])


if __name__ == "__main__":
    unittest.main()
