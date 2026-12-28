"""After stop, cancel, an error or shutdown no ffmpeg child is left and nothing keeps running."""
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

import psutil

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend import capture  # noqa: E402
from backend.capture import library, session  # noqa: E402


def find_ffmpeg():
    bundled = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "UEFN Ducky", "_internal",
                           "tools", "ffmpeg", "ffmpeg.exe")
    for path in (os.environ.get("IMK_FFMPEG", ""), bundled, shutil.which("ffmpeg") or ""):
        if path and os.path.isfile(path):
            return path
    return None


FFMPEG = find_ffmpeg()
TEST_INPUT = (["-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30"], False)


def ffmpeg_children():
    out = []
    for p in psutil.Process().children(recursive=True):
        try:
            if "ffmpeg" in p.name().lower():
                out.append(p)
        except psutil.NoSuchProcess:
            pass
    return out


@unittest.skipUnless(FFMPEG, "ffmpeg not found")
class IdleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        # Real ffmpeg on a test pattern instead of the desktop, so the check is about real child processes.
        saved = (session.ffmpeg_path, session.device_text, session.root, session.command.candidates)
        session.ffmpeg_path = lambda: FFMPEG
        session.device_text = lambda f: ""
        session.root = lambda: Path(self.tmp.name)
        session.command.candidates = lambda *a, **k: [TEST_INPUT]
        self.addCleanup(lambda: (setattr(session, "ffmpeg_path", saved[0]), setattr(session, "device_text", saved[1]),
                                 setattr(session, "root", saved[2]), setattr(session.command, "candidates", saved[3])))
        self.addCleanup(session.shutdown)  # a failing test must not leave ffmpeg holding the temp folder
        self.threads = set(threading.enumerate())

    def assertIdle(self):
        end = time.time() + 5
        while ffmpeg_children() and time.time() < end:
            time.sleep(0.1)
        self.assertEqual(ffmpeg_children(), [])
        self.assertEqual(set(threading.enumerate()) - self.threads, set())
        self.assertEqual(session.LIVE, set())

    def start(self, mode="record"):
        before = len(ffmpeg_children())
        s = session.Session(mode, "screen", "", 30, "none", seconds=5).start()
        self.assertTrue(s.running)
        self.assertEqual(len(ffmpeg_children()), before + 1)
        return s

    def test_stop(self):
        s = self.start()
        time.sleep(1)
        s.stop()
        self.assertGreater(s.output.stat().st_size, 0)
        self.assertIdle()

    def test_cancel(self):
        s = self.start("replay")
        s.cancel()
        self.assertFalse(s.running)
        self.assertIdle()

    def test_ffmpeg_dies_on_its_own(self):
        s = self.start()
        psutil.Process(s.proc.pid).kill()  # e.g. the captured window closed
        s.proc.wait(15)
        self.assertIn(s, session.LIVE)  # handles still open until someone stops it
        self.assertEqual(capture.shutdown(), 1)
        self.assertIdle()

    def test_failed_replay_save_still_stops(self):
        acts = capture.build(None, type("Core", (), {})())
        out = acts["imk_record_start"](mode="replay", replay_seconds=5)
        self.assertTrue(out["ok"], out)

        def broken_save(self, seconds=None, name=None):
            raise ValueError("disk full")
        saved, session.Session.save_replay = session.Session.save_replay, broken_save
        self.addCleanup(setattr, session.Session, "save_replay", saved)
        stopped = acts["imk_record_stop"](out["record"]["id"])
        self.assertFalse(stopped["ok"])
        self.assertIdle()

    def test_shutdown_stops_everything(self):
        acts = capture.build(None, type("Core", (), {})())
        for mode in ("record", "replay"):
            self.assertTrue(acts["imk_record_start"](mode=mode)["ok"])
        self.start()
        self.assertEqual(len(ffmpeg_children()), 3)
        self.assertEqual(capture.shutdown(), 3)
        self.assertIdle()
        self.assertEqual(capture.shutdown(), 0)
        self.assertTrue(all(not r["running"] for r in acts["imk_record_list"]()["records"]))


def value(cmd, flag):
    return cmd[cmd.index(flag) + 1] if flag in cmd else None


class SettingsOnTheCommand(unittest.TestCase):
    """Each setting as the ffmpeg arguments it becomes; no process runs."""

    def tuned(self, mode="record", encoder="libx264", max_bytes=0, **settings):
        inputs = ["-f", "gdigrab", "-framerate", "30", "-i", "desktop"]
        make = session.command.replay_command if mode == "replay" else session.command.record_command
        cmd = make("ff", inputs, False, "seg%03d.ts" if mode == "replay" else "recording.mp4", 60, encoder)
        return session.tune(cmd, mode, dict(dict(fps=30, max_seconds=60), **settings), max_bytes)

    def test_defaults_change_nothing_about_the_picture(self):
        cmd = self.tuned()
        self.assertEqual((value(cmd, "-crf"), value(cmd, "-vf"), value(cmd, "-t")), ("23", session.command.EVEN, "60"))
        self.assertEqual((cmd[-1], value(cmd, "-g")), ("recording.mp4", "60"))

    def test_length(self):
        self.assertNotIn("-t", self.tuned(max_seconds=0))

    def test_size_and_quality(self):
        self.assertTrue(value(self.tuned(height=720), "-vf").endswith("scale=-2:min(ih\\,720)"))
        self.assertEqual(value(self.tuned(quality="high"), "-crf"), "18")
        self.assertEqual(value(self.tuned(encoder="h264_nvenc", quality="low"), "-cq"), "30")
        self.assertEqual(value(self.tuned(encoder="h264_mf", quality="max"), "-b:v"), "40M")
        self.assertEqual(value(self.tuned("replay", quality="high", height=720), "-crf"), "18")

    def test_split(self):
        cmd = self.tuned(split_minutes=10)
        self.assertEqual((value(cmd, "-segment_time"), cmd[-1]), ("600", "recording-%03d.mp4"))
        self.assertNotIn("-movflags", cmd)
        cmd = self.tuned(split_mb=100)  # the bitrate is capped so that this length can't be bigger
        self.assertLessEqual(int(value(cmd, "-segment_time")) * 8.4e6 / 8, 100 * 1024 * 1024)
        self.assertEqual(value(cmd, "-maxrate"), "8M")

    def test_disk_guard(self):
        self.assertEqual(value(self.tuned(max_bytes=1000), "-fs"), "1000")

    def test_cursor(self):
        grab = session.hide_cursor(["-f", "gdigrab", "-framerate", "30", "-i", "desktop", "-f", "wasapi", "-i", "default"])
        self.assertEqual(grab.count("-draw_mouse"), 1)
        self.assertLess(grab.index("-draw_mouse"), grab.index("desktop"))
        self.assertIn("ddagrab=draw_mouse=0:framerate=30", session.hide_cursor(["-f", "lavfi", "-i", "ddagrab=framerate=30"])[-1])
        self.assertEqual(session.hide_cursor(["-f", "avfoundation", "-capture_cursor", "1", "-i", "x"])[3], "0")


@unittest.skipUnless(FFMPEG, "ffmpeg not found")
class SettingsForReal(IdleTests):
    """The settings saved with imk_record_settings, on real ffmpeg processes and the files they make."""

    def setUp(self):
        super().setUp()
        self.fps = []

        def candidates(target, title, fps, audio):
            self.fps.append(fps)
            return [(["-re", "-f", "lavfi", "-i", "testsrc2=size=640x480:rate=%d" % fps], False)]
        session.command.candidates = candidates
        core = type("Core", (), {})()
        self.acts = capture.build(None, core)
        self.acts.update(library.build(None, core, self.acts))

    def saved(self, **kw):
        out = self.acts["imk_record_settings"](**kw)
        self.assertTrue(out["ok"], out)
        return out["settings"]

    def record(self, seconds, **kw):
        out = self.acts["imk_record_start"](**kw)
        self.assertTrue(out["ok"], out)
        time.sleep(seconds)
        return self.acts["imk_record_stop"](out["record"]["id"])

    def test_saved_settings_make_the_file(self):
        folder = str(Path(self.tmp.name) / "my takes")
        self.saved(fps=24, height=240, quality="low", folder=folder, max_seconds=0)
        out = self.record(1)
        self.assertEqual(self.fps, [24])
        self.assertTrue(out["file"].startswith(folder), out["file"])
        info = session.probe(out["file"])
        self.assertEqual((info["width"], info["height"]), (320, 240))
        self.assertEqual(out["record"]["max_seconds"], 0)
        self.assertIdle()

    def test_a_given_value_is_used_as_given(self):
        """Also one that equals the kit's own default; only a value left out is the saved one."""
        self.saved(fps=60, max_seconds=0, replay_seconds=90, audio="none")
        asked = dict(fps=30, max_seconds=3600, replay_seconds=30, audio="auto")
        for given, used in ((asked, asked), ({}, dict(fps=60, max_seconds=0, replay_seconds=90, audio="none")),
                            (dict(fps=30), dict(fps=30, max_seconds=0, replay_seconds=90, audio="none"))):
            out = self.acts["imk_record_start"](**given)
            self.assertTrue(out["ok"], out)
            self.assertEqual({k: out[k] for k in used}, used)
            self.assertEqual((self.fps[-1], out["record"]["fps"], out["record"]["max_seconds"]),
                             (used["fps"], used["fps"], used["max_seconds"]))
            self.assertTrue(self.acts["imk_record_stop"](out["record"]["id"])["ok"])

    def test_split_take_is_several_files(self):
        out = library.load_settings()
        out.update(split_minutes=2 / 60)  # two seconds; the saved setting has whole minutes
        original, library.load_settings = library.load_settings, lambda: dict(out)
        self.addCleanup(setattr, library, "load_settings", original)
        made = self.record(4)
        self.assertGreaterEqual(len(made["files"]), 2, made)
        for path in made["files"]:
            self.assertGreater(session.probe(path)["seconds"], 0)
        self.assertTrue(made["files"][0].endswith("-1.mp4"))

    def test_replay_length_and_marks(self):
        self.saved(replay_seconds=5)
        rec = self.acts["imk_record_start"]()["record"]["id"]
        ring = self.acts["imk_record_start"](mode="replay")["record"]["id"]
        early = self.acts["imk_record_save_replay"](ring)
        if early["ok"]:  # the first segment may still be empty
            self.assertTrue(early["short"])
        time.sleep(11)
        saved = self.acts["imk_record_save_replay"](ring)
        self.assertTrue(saved["ok"], saved)
        self.assertGreaterEqual(saved["seconds"], 4)
        self.assertLessEqual(saved["seconds"], 6.5)
        self.assertNotIn("short", saved)
        self.assertEqual(saved["markers"][0]["time"], saved["seconds"])
        again = self.acts["imk_record_save_replay"](ring)
        self.assertNotEqual(again["file"], saved["file"])
        marks = self.acts["imk_record_stop"](rec)["markers"]
        self.assertEqual(len(marks), 3)
        self.assertGreater(marks[1]["time"], 11)
        self.assertTrue(self.acts["imk_record_stop"](ring)["ok"])
        self.assertIdle()

    def test_countdown_can_be_stopped(self):
        self.saved(countdown=3)
        got = {}
        thread = threading.Thread(target=lambda: got.update(self.acts["imk_record_start"]()))
        thread.start()
        time.sleep(.5)
        row = self.acts["imk_record_list"]()["records"][0]
        self.assertEqual((row["state"], row["running"]), ("countdown", False))
        self.assertTrue(0 < row["starts_in"] <= 3)
        self.assertTrue(self.acts["imk_record_stop"](row["id"])["cancelled"])
        thread.join(5)
        self.assertEqual(got["code"], "cancelled")
        self.assertEqual(self.acts["imk_record_library"]()["count"], 0)
        self.assertIdle()

    def test_countdown_then_records(self):
        self.saved(countdown=1)
        began = time.time()
        self.assertTrue(self.record(1)["ok"])
        self.assertGreater(time.time() - began, 2)

    def test_encoder_that_does_not_work_is_named(self):
        session._trials[(str(FFMPEG), "h264_qsv")] = False
        self.addCleanup(session._trials.clear)
        self.saved(encoder="h264_qsv")
        out = self.acts["imk_record_start"]()
        self.assertEqual(out["code"], "record_failed")
        self.assertIn("h264_qsv", out["error"])
        self.assertEqual(self.acts["imk_record_library"]()["count"], 0)

    def test_full_disk_ends_the_take_and_keeps_it(self):
        saved = session.shutil.disk_usage
        session.shutil.disk_usage = lambda p: type("Usage", (), dict(free=2 * session.KEEP_FREE))
        self.addCleanup(setattr, session.shutil, "disk_usage", saved)
        keep = session.KEEP_FREE
        session.KEEP_FREE = 300_000
        self.addCleanup(setattr, session, "KEEP_FREE", keep)
        self.saved(quality="max")
        session.shutil.disk_usage = lambda p: type("Usage", (), dict(free=900_000))
        ident = self.acts["imk_record_start"]()["record"]["id"]
        end = time.time() + 30
        while (session.load_take(ident) or {}).get("state") != "ready" and time.time() < end:
            time.sleep(.1)
        take = session.load_take(ident)
        self.assertEqual((take["state"], take["ended_by"]), ("ready", "disk_full"), take)
        session.shutil.disk_usage = lambda p: type("Usage", (), dict(free=1))
        self.assertIn("disk", self.acts["imk_record_start"]()["error"])

    def test_settings_are_checked(self):
        for bad in (dict(fps=0), dict(fps=True), dict(height=241), dict(encoder="mp3"), dict(quality="best"),
                    dict(folder="here"), dict(cursor="no"), dict(split_mb=5), dict(countdown=99)):
            self.assertEqual(self.acts["imk_record_settings"](**bad)["code"], "invalid_arguments", bad)
        self.assertEqual(self.saved(), library.DEFAULTS)
        self.saved(fps=50)
        self.assertEqual(self.saved()["fps"], 50)
        self.assertEqual(self.saved(reset=True), library.DEFAULTS)


if __name__ == "__main__":
    unittest.main()
