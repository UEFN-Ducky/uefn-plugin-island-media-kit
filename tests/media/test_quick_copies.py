"""Preview copies with too few key frames are written again, once, beside the old one."""
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "media"))
from backend.media import linked  # noqa: E402
from backend.media.quick_copies import GAP, QuickCopies, key_gap  # noqa: E402
from test_export_audio import managed_ffmpeg  # noqa: E402

FFMPEG = managed_ffmpeg()
HIDDEN = dict(creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
SLOW, QUICK = ["0.0,K__", "1.0,___", "9.0,___"], ["0.0,K__", "1.0,K__", "2.0,K__", "2.5,___"]


class KeyGap(unittest.TestCase):
    def test_longest_stretch(self):
        self.assertEqual(key_gap(SLOW), 9)
        self.assertEqual(key_gap(QUICK), 1)
        self.assertEqual(key_gap(["0.0,K__", "8.0,K__", "8.5,___"]), 8)

    def test_odd_lines(self):
        self.assertEqual(key_gap([]), 0)
        self.assertEqual(key_gap(["", "N/A,K__", "0.0,K__", "1.0,__D"]), 1)


class Copies(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "clip_720p.mp4"
        self.path.write_bytes(b"old")
        self.looked, self.written = [], []

    def copies(self, rows=SLOW, fails=False):
        def probe(path):
            self.looked.append(path)
            return rows

        def encode(path, target):
            self.written.append(path)
            if fails:
                raise ValueError("no encoder")
            target.write_bytes(b"new")
        return QuickCopies(probe, encode)

    def settled(self, copies):
        until = time.monotonic() + 10
        while time.monotonic() < until:
            got = copies.get(self.path, start=True)
            if not got[1]:
                return got[0]
            time.sleep(.01)
        self.fail("never settled")

    def test_a_slow_copy_is_written_again_once(self):
        copies = self.copies()
        self.assertEqual(copies.get(self.path), (self.path, True), "only looking starts nothing")
        self.assertEqual(self.looked, [])
        self.assertEqual(self.settled(copies), copies.beside(self.path))
        self.settled(copies)
        self.assertEqual((len(self.looked), len(self.written)), (1, 1))
        self.assertEqual(self.path.read_bytes(), b"old")
        self.assertEqual(self.copies().get(self.path, start=True), (copies.beside(self.path), False), "found again after a restart")

    def test_a_quick_copy_stays(self):
        self.assertEqual(self.settled(self.copies(QUICK)), self.path)
        self.assertEqual(self.written, [])

    def test_a_failed_one_keeps_the_old_file(self):
        copies = self.copies(fails=True)
        self.assertEqual(self.settled(copies), self.path)
        self.settled(copies)
        self.assertEqual(len(self.written), 1, "it is not tried again and again")

    def test_a_new_copy_needs_no_look(self):
        copies = self.copies()
        copies.good(self.path)
        self.assertEqual(copies.get(self.path, start=True), (self.path, False))
        self.assertEqual(self.looked, [])

    def test_a_newer_original_is_looked_at_again(self):
        copies = self.copies()
        self.settled(copies)
        later = time.time() + 60
        self.path.write_bytes(b"made again")
        os.utime(self.path, (later, later))
        self.assertEqual(copies.get(self.path, start=True), (self.path, True))

    def test_other_files_and_missing_ones(self):
        copies = self.copies()
        self.assertEqual(copies.get(self.path.with_suffix(".webm"), start=True)[1], False)
        self.assertEqual(copies.get(self.path.with_name("gone.mp4"), start=True)[1], False)

    def test_one_at_a_time(self):
        most, now, lock = [0], [0], threading.Lock()

        def encode(path, target):
            with lock:
                now[0] += 1
                most[0] = max(most[0], now[0])
            time.sleep(.03)
            with lock:
                now[0] -= 1
            target.write_bytes(b"new")
        copies, paths = QuickCopies(lambda path: SLOW, encode), [self.path.with_name("c%d.mp4" % i) for i in range(4)]
        for path in paths:
            path.write_bytes(b"old")
            copies.get(path, start=True)
        until = time.monotonic() + 10
        while time.monotonic() < until and any(copies.get(p)[1] for p in paths):
            time.sleep(.01)
        self.assertEqual([copies.get(p) for p in paths], [(copies.beside(p), False) for p in paths])
        self.assertEqual(most[0], 1)


@unittest.skipUnless(FFMPEG, "ffmpeg is not installed")
class ForReal(unittest.TestCase):
    def test_what_the_encoder_rows_make_jumps_quickly(self):
        listed = subprocess.run([FFMPEG, "-hide_banner", "-encoders"], capture_output=True, text=True, **HIDDEN).stdout
        made = 0
        with tempfile.TemporaryDirectory() as folder:
            for label, extension, args in linked.proxy_encoders(linked._names(listed)):
                target = Path(folder) / (label + "." + extension)
                done = subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=8", *args, str(target)], capture_output=True, **HIDDEN)
                if done.returncode:
                    continue  # listed, but not on this PC
                made += 1
                rows = subprocess.run([str(Path(FFMPEG).with_name("ffprobe" + Path(FFMPEG).suffix)), "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time,flags",
                                       "-of", "csv=p=0", str(target)], capture_output=True, text=True, **HIDDEN).stdout.splitlines()
                self.assertLess(key_gap(rows), GAP, label)
        self.assertTrue(made, "no encoder worked")


if __name__ == "__main__":
    unittest.main()
