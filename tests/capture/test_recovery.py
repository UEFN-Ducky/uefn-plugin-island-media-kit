"""Every way a capture ends leaves one finished take, added to its project once; cleanup never loses one."""
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from backend import capture  # noqa: E402
from backend.capture import library, session  # noqa: E402
from test_capture_idle import FFMPEG  # noqa: E402

LIVE_INPUT = (["-re", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30"], False)


class Data:
    def __init__(self, core):
        self.core = core

    def scope(self):
        return dict(kind="personal", spaceId=self.core.space)

    def items(self, prefix=""):
        return {prefix + k: v for k, v in self.core.projects.items()} if prefix == "project." else {}

    def get(self, key, sensitive=False):
        return self.core.links.get(key[len("link."):])


class Core:
    """The parts of the kit a recording needs: projects, links and the import."""

    def __init__(self):
        self.space, self.projects, self.links, self.imports, self.refuse = "local", {}, {}, [], []
        for pid in ("p1", "p2"):
            self.projects[pid] = dict(id=pid, video=dict(media=[]))
        self.data = Data(self)

    def get_project(self, pid):
        return self.projects.get(pid)

    def store_recording(self, project_id="", path="", name=""):
        if self.refuse:
            return dict(ok=False, code=self.refuse.pop(0), error="Background media queue is full.")
        self.imports.append((project_id, path))
        row = dict(id="m%d" % len(self.imports), name=Path(path).name, source_kind="linked", asset_ref="a%d" % len(self.imports))
        self.links[row["asset_ref"]] = dict(path=path)
        self.projects[project_id]["video"]["media"].append(row)
        return dict(ok=True, item=row)


CHILD = """
import sys, time
sys.path.insert(0, {repo!r})
from pathlib import Path
from backend import capture
from backend.capture import session
session.ffmpeg_path = lambda: {ffmpeg!r}
session.device_text = lambda f: ""
session.root = lambda: Path({root!r})
session.command.candidates = lambda *a, **k: [{input!r}]
class Core:
    def get_project(self, pid): return dict(id=pid)
out = capture.build(None, Core())["imk_record_start"](mode={mode!r}, project_id="p1", replay_seconds=5, label="Crash run")
print(out["record"]["id"], flush=True)
time.sleep(120)
"""


@unittest.skipUnless(FFMPEG, "ffmpeg not found")
class Recovery(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        saved = (session.ffmpeg_path, session.device_text, session.root, session.command.candidates)
        session.ffmpeg_path = lambda: FFMPEG
        session.device_text = lambda f: ""
        session.root = lambda: self.root
        session.command.candidates = lambda *a, **k: [LIVE_INPUT]
        self.addCleanup(lambda: (setattr(session, "ffmpeg_path", saved[0]), setattr(session, "device_text", saved[1]),
                                 setattr(session, "root", saved[2]), setattr(session.command, "candidates", saved[3])))
        self.addCleanup(session.shutdown)
        self.core = Core()
        self.restart()

    def restart(self):
        """The plugin loads anew: nothing in memory, the same disk and projects."""
        self.acts = capture.build(None, self.core)
        self.acts.update(library.build(None, self.core, self.acts))

    def start(self, **kw):
        out = self.acts["imk_record_start"](**dict(dict(project_id="p1"), **kw))
        self.assertTrue(out["ok"], out)
        return out["record"]["id"]

    def recorded(self, ident, seconds):
        """Wait until the running capture has this much picture on disk, however slow the PC is."""
        end = time.time() + 120
        have = 0.
        while time.time() < end:
            take = session.load_take(ident)
            folder = Path(take["folder"])
            have = 0.
            for raw in [p for p in folder.glob("*.mp4") if session.RAW.fullmatch(p.name)] + [p for p, _ in session.segments(folder)]:
                run = subprocess.run([str(FFMPEG), "-hide_banner", "-i", str(raw), "-map", "0:v", "-c", "copy", "-f", "null", "-"],
                                     capture_output=True, text=True, errors="replace", timeout=60, stdin=subprocess.DEVNULL,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                times = re.findall(r"time=(\d+):(\d+):([\d.]+)", run.stderr or "")
                have += sum(float(n) * k for n, k in zip(times[-1], (3600, 60, 1))) if times else 0
            if have >= seconds:
                return
            time.sleep(.1)
        self.fail("only %.1f s recorded" % have)

    def until(self, ident, *states, seconds=120):
        end = time.time() + seconds
        while time.time() < end:
            take = session.load_take(ident)
            if take and take["state"] in states:
                return take
            time.sleep(.1)
        self.fail("still %s" % (take and take["state"]))

    def assertPlays(self, take, low, high=None):
        """Plays for ``low`` to ``high`` seconds; without ``high``, for no longer than the capture ran."""
        info = session.probe(take["files"][0]["file"])
        self.assertTrue(info)
        high = take["ended"] - take["started"] + 1 if high is None else high
        self.assertGreaterEqual(info["seconds"], low)
        self.assertLessEqual(info["seconds"], high)
        self.assertFalse([p for p in Path(take["folder"]).iterdir() if session.RAW.fullmatch(p.name)])

    def test_stop_adds_once(self):
        ident = self.start(label="Lap 1")
        self.assertEqual(session.load_take(ident)["project_id"], "p1")  # known before anything ended
        self.recorded(ident, 1)
        out = self.acts["imk_record_stop"](ident)
        self.assertEqual((out["state"], out["media"]["item"]["id"]), ("imported", "m1"), out)
        self.assertEqual(Path(out["file"]).name, "Lap 1 %s.mp4" % ident)
        self.assertEqual(self.acts["imk_record_stop"](ident)["media_ids"], ["m1"])  # asked again
        self.restart()
        self.assertEqual(self.acts["imk_record_stop"](ident)["media_ids"], ["m1"])  # and after a restart
        self.acts["imk_record_recover"]()
        self.assertEqual(len(self.core.imports), 1)
        self.assertPlays(session.load_take(ident), 1)

    def test_time_limit_lands_in_media_by_itself(self):
        ident = self.start(max_seconds=3)
        take = self.until(ident, "imported")
        self.assertEqual(take["ended_by"], "time_limit")
        self.assertPlays(take, 2.5, 3.5)
        self.assertFalse(self.acts["imk_record_list"]()["records"][0]["running"])
        self.assertEqual(self.acts["imk_record_stop"](ident)["media_ids"], ["m1"])
        self.assertEqual(len(self.core.imports), 1)

    def test_project_of_the_settings(self):
        self.acts["imk_record_settings"](project_id="p2")
        ident = self.start(max_seconds=2, project_id=None)
        self.until(ident, "imported")
        self.assertEqual([p for p, _ in self.core.imports], ["p2"])
        self.assertEqual(self.acts["imk_record_start"](project_id="gone")["code"], "not_found")

    def test_registered_with_the_plugin(self):
        """The whole plugin: the new tools and arguments arrive, and a take lands in a real project once."""
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "e2e"))
        try:
            import harness
        except (ImportError, RuntimeError) as exc:
            self.skipTest("needs the Ducky app beside this repo: %s" % exc)
        host = harness.Host()
        self.addCleanup(host.close)
        self.addCleanup(harness.plugin().unload)
        kit = harness.plugin().capture.session
        for name in ("ffmpeg_path", "device_text", "root"):
            self.addCleanup(setattr, kit, name, getattr(kit, name))
            setattr(kit, name, getattr(session, name))
        self.addCleanup(setattr, kit.command, "candidates", kit.command.candidates)
        kit.command.candidates = session.command.candidates
        pid = host.call("imk_project_create", name="Laps")["item"]["id"]
        ident = host.call("imk_record_start", max_seconds=2, project_id=pid)["record"]["id"]
        end = time.time() + 120
        while host.call("imk_record_library")["takes"][0]["state"] != "imported" and time.time() < end:
            time.sleep(.2)
        self.assertEqual(host.call("imk_record_recover")["takes"], [])
        media = host.call("imk_project_get", project_id=pid)["item"]["video"]["media"]
        self.assertEqual([m["name"] for m in media], ["Recording %s.mp4" % ident])
        self.assertEqual(host.call("imk_record_library", action="cleanup", max_age_days=0)["keep"], {ident: "used in a project"})
        self.assertIn("fps", host.call("imk_record_settings")["settings"])

    def test_limit_shorter_than_the_startup_check(self):
        self.until(self.start(max_seconds=1), "imported")

    def test_killed_recorder_is_kept(self):
        import psutil
        ident = self.start()
        self.recorded(ident, 1.5)
        psutil.Process(session.load_take(ident)["recorder"]["pid"]).kill()
        take = self.until(ident, "imported")
        self.assertEqual(take["ended_by"], "crash")
        self.assertPlays(take, 1.5)

    def crash(self, mode):
        """A second app records and is killed with its ffmpeg's take unfinished."""
        import psutil
        code = CHILD.format(repo=str(Path(__file__).resolve().parents[2]), ffmpeg=str(FFMPEG), root=str(self.root),
                            input=LIVE_INPUT, mode=mode)
        child = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.addCleanup(child.stdout.close)
        self.addCleanup(child.kill)
        ident = child.stdout.readline().strip()
        self.assertTrue(ident)
        self.recorded(ident, 3)
        # While that app runs its take is not ours to touch.
        self.assertEqual(self.acts["imk_record_recover"]()["takes"], [])
        self.assertEqual(self.acts["imk_record_stop"](ident)["code"], "busy")
        psutil.Process(child.pid).kill()
        child.wait(60)
        return ident

    def test_app_killed_and_restarted(self):
        ident = self.crash("record")
        self.restart()
        row = self.acts["imk_record_library"]()["takes"][0]
        self.assertEqual((row["id"], row["state"]), (ident, "recoverable"))
        thread = self.core.recordings["recover_soon"]()
        thread.join(120)
        take = session.load_take(ident)
        self.assertEqual(take["state"], "imported", take)
        self.assertPlays(take, 2)
        self.assertFalse(session.alive(take["recorder"]))
        self.assertIsNone(self.core.recordings["recover_soon"]())
        self.assertEqual(len(self.core.imports), 1)

    def test_replay_buffer_of_a_killed_app(self):
        ident = self.crash("replay")
        self.restart()
        out = self.acts["imk_record_recover"]()
        self.assertEqual((out["recovered"], out["imported"]), (1, 1), out)
        self.assertPlays(session.load_take(ident), 2, 7)

    def test_crash_between_import_and_its_note(self):
        ident = self.start()
        self.recorded(ident, .5)
        take = session.load_take(self.acts["imk_record_stop"](ident)["record"]["id"])
        take["files"][0].pop("media_id")
        session.save_take(dict(take, state="finalizing", owner=dict(pid=1, start=1)))
        self.restart()
        self.acts["imk_record_recover"]()
        self.assertEqual(session.load_take(ident)["files"][0]["media_id"], "m1")
        self.assertEqual(len(self.core.imports), 1)

    def test_two_finishers_at_once(self):
        ident = self.start()
        self.recorded(ident, .5)
        threads = [threading.Thread(target=self.acts["imk_record_stop"], args=(ident,)) for _ in range(4)]
        [t.start() for t in threads]
        [t.join(120) for t in threads]
        self.assertEqual(session.load_take(ident)["state"], "imported")
        self.assertEqual(len(self.core.imports), 1)

    def test_unload_then_start_again(self):
        ident = self.start()
        self.recorded(ident, .5)
        self.assertEqual(capture.shutdown(), 1)
        self.assertEqual(session.load_take(ident)["state"], "recorded")
        self.assertEqual(self.core.imports, [])
        self.restart()
        self.core.recordings["recover_soon"]().join(120)
        self.assertEqual(session.load_take(ident)["state"], "imported")

    def test_refused_import_is_tried_again(self):
        self.core.refuse = ["link_unavailable"]
        ident = self.start()
        self.recorded(ident, .5)
        out = self.acts["imk_record_stop"](ident)
        self.assertEqual((out["ok"], out["state"], out["import_error"]), (True, "ready", "Background media queue is full."))
        self.core.refuse = ["revision_conflict"]  # someone edits the project meanwhile
        self.assertEqual(self.acts["imk_record_library"]("import", [ident], "p2")["takes"][0]["project_id"], "p2")
        self.assertEqual(self.acts["imk_record_library"]("import", ident, "p2")["takes"][0]["state"], "imported")
        self.assertEqual([p for p, _ in self.core.imports], ["p2"])

    def test_add_to_a_second_project(self):
        ident = self.start(max_seconds=2)
        self.until(ident, "imported")
        for _ in range(2):
            out = self.acts["imk_record_stop"](ident, project_id="p2")
            self.assertEqual((out["project_id"], out["media_ids"]), ("p2", ["m2"]))
        self.assertEqual([p for p, _ in self.core.imports], ["p1", "p2"])
        self.core.projects.pop("p2")
        self.assertFalse(self.acts["imk_record_stop"](ident, project_id="p2")["media"]["ok"])

    def test_take_of_a_closed_workspace_waits(self):
        ident = self.start()
        self.recorded(ident, .5)
        gone = self.core.projects.pop("p1")
        self.assertEqual(self.acts["imk_record_stop"](ident)["state"], "ready")
        self.assertIsNone(self.core.recordings["recover_soon"]())
        self.core.projects["p1"] = gone
        self.core.recordings["recover_soon"]().join(120)
        self.assertEqual(session.load_take(ident)["state"], "imported")

    def test_nothing_recorded(self):
        take = session.Session("record", "screen", "", 30, "none").take()
        session.save_take(dict(take, state="recording", owner=dict(pid=1, start=1)))
        self.assertEqual(self.acts["imk_record_recover"]()["recovered"], 0)
        self.assertEqual(session.load_take(take["id"])["state"], "failed")


class Library(unittest.TestCase):
    """Pins, cleanup and older recordings, on files that only have a size."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        saved = session.root
        session.root = lambda: self.root
        self.addCleanup(setattr, session, "root", saved)
        self.core = Core()
        self.acts = capture.build(None, self.core)
        self.acts.update(library.build(None, self.core, self.acts))
        self.lib = self.acts["imk_record_library"]

    def take(self, number, days=100, state="imported", used=False, **kw):
        ident = "%010x" % number
        folder = self.root / ident
        folder.mkdir()
        path = folder / ("Recording %s.mp4" % ident)
        path.write_bytes(b"x" * 1000)
        if used:
            self.core.store_recording("p1", str(path))
        at = time.time() - days * 86400
        session.save_take(dict(dict(id=ident, mode="record", label="", project_id="p1", space="local", state=state, started=at,
                                    ended=at, folder=str(folder), pinned=False, owner={},
                                    files=[dict(file=str(path), seconds=10, **(dict(media_id="m") if state == "imported" else {}))]), **kw))
        return ident

    def test_cleanup_only_takes_what_nobody_needs(self):
        gone = self.take(1)
        keep = {self.take(2, pinned=True): "pinned", self.take(3, state="ready"): "not in a project yet",
                self.take(4, used=True): "used in a project", self.take(5, days=1): "within the limits",
                self.take(6, space="team-1"): "in another workspace", self.take(7, state="failed"): "not in a project yet",
                self.take(8, state="recorded"): "not in a project yet"}
        for args in (dict(), dict(max_gb=0, max_age_days=30), dict(max_age_days=30)):
            shown = self.lib("cleanup", **args)
            self.assertEqual([r["id"] for r in shown["remove"]], [gone])
            self.assertEqual(shown["keep"], keep)
            self.assertFalse(shown["removed"])
        self.assertTrue((self.root / gone).exists())  # showing removes nothing
        done = self.lib("cleanup", confirm=True)
        self.assertEqual((done["removed"], done["bytes"], done["failed"]), (True, 1000, []))
        self.assertFalse((self.root / gone).exists())
        self.assertIsNone(session.load_take(gone))
        self.assertEqual(self.lib()["count"], len(keep))
        for ident in keep:
            self.assertTrue(list((self.root / ident).glob("*.mp4")))

    def test_size_limit_takes_the_oldest_first(self):
        old, new = self.take(1, days=3), self.take(2, days=2)
        saved = library.GB
        library.GB = 1500
        self.addCleanup(setattr, library, "GB", saved)
        shown = self.lib("cleanup", max_age_days=0, max_gb=1)
        self.assertEqual([r["id"] for r in shown["remove"]], [old])
        self.assertIn("GB", shown["remove"][0]["reason"])
        self.assertEqual(shown["keep"], {new: "within the limits"})

    def test_only_checked_leftovers_go(self):
        ident = self.take(1, used=True, copied=["recording-000.mp4"])
        for name in ("recording-000.mp4", "recording-001.mp4"):  # the second could not be read
            (self.root / ident / name).write_bytes(b"y" * 10)
        done = self.lib("cleanup", confirm=True)
        self.assertEqual([Path(f).name for f in done["remove"][0]["files"]], ["recording-000.mp4"])
        self.assertTrue((self.root / ident / "recording-001.mp4").exists())
        self.assertIsNotNone(session.load_take(ident))

    def test_pin_and_list(self):
        ident = self.take(1)
        self.take(2, state="ready", used=False)
        self.assertTrue(self.lib("pin", [ident])["takes"][1]["pinned"])
        self.assertEqual(self.lib("cleanup")["keep"][ident], "pinned")
        self.assertFalse(self.lib("unpin", ident)["takes"][1]["pinned"])
        self.assertEqual(self.lib("pin", ["nope"])["code"], "not_found")
        out = self.lib()
        self.assertEqual((out["count"], out["bytes"], out["unimported"]), (2, 2000, 1))

    def test_recordings_from_before_takes(self):
        for ident in ("aaaaaaaaaa", "bbbbbbbbbb"):
            (self.root / ident).mkdir()
            path = self.root / ident / "recording.mp4"
            path.write_bytes(b"x" * 500)
            os.utime(path, (time.time() - 90 * 86400,) * 2)
        self.core.store_recording("p1", str(self.root / "aaaaaaaaaa" / "recording.mp4"))
        rows = {t["id"]: t["state"] for t in self.lib()["takes"]}
        self.assertEqual(rows, {"aaaaaaaaaa": "imported", "bbbbbbbbbb": "ready"})
        self.assertEqual(self.lib("cleanup")["remove"], [])
        self.core.projects["p1"]["video"]["media"].clear()  # its video was deleted from the project
        self.assertEqual([r["id"] for r in self.lib("cleanup")["remove"]], ["aaaaaaaaaa"])


if __name__ == "__main__":
    unittest.main()
