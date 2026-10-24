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
from backend.capture import session  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
