"""A capture is bound to one window or refused, and shows a grey slate once that window is gone.

The live tests use real windows outside the screen and a local receiver that records what was sent.
"""
import glob
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from backend.capture import audio, command, feed, session, wayland, windows
from backend.stream import sources
from window_fixture import Window


def find_ffmpeg():
    app = os.path.join(os.environ.get("LOCALAPPDATA", ""), "UEFN-Ducky", "versions", "*", "host", "_internal", "tools",
                       "ffmpeg", "ffmpeg.exe")
    for path in (os.environ.get("IMK_FFMPEG", ""), *sorted(glob.glob(app)), shutil.which("ffmpeg") or ""):
        if path and os.path.isfile(path):
            return path
    return ""


FFMPEG = find_ffmpeg()


def can_capture():
    if not windows.WINDOWS or not FFMPEG:
        return False
    listed = subprocess.run([FFMPEG, "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    return "gfxcapture" in listed


live = unittest.skipUnless(can_capture(), "needs Windows and an ffmpeg with gfxcapture")
GREEN, RED, GREY = (0, 192, 64), (208, 32, 32), (128, 128, 128)


def near(a, b, off=14):
    return all(abs(x - y) <= off for x, y in zip(a, b))


def frames(path):
    """The colour of 5 spots per frame (corners and middle top), as a list of tuples."""
    raw = subprocess.run([FFMPEG, "-v", "error", "-i", str(path), "-map", "0:v:0", "-vf",
                          "scale=16:9:flags=area,format=rgb24", "-f", "rawvideo", "-"], capture_output=True).stdout
    out = []
    for at in range(0, len(raw) - 431, 432):
        picture = raw[at:at + 432]
        out.append([tuple(picture[(y * 16 + x) * 3:(y * 16 + x) * 3 + 3]) for x, y in ((1, 1), (14, 1), (1, 7), (14, 7), (8, 1))])
    return out


class Rules(unittest.TestCase):
    def one(self, *rows):
        """Pretend exactly these windows are open."""
        made = [windows.Binding("window", label, hwnd, pid, 1, 77, exe) for label, hwnd, pid, exe in rows]
        by = {b.hwnd: b for b in made}
        for patch in (mock.patch.object(windows, "WINDOWS", True), mock.patch.object(windows, "bindings", lambda: made),
                      mock.patch.object(windows, "_bind", by.get), mock.patch.object(windows, "size", lambda h: (h, h))):
            patch.start()
            self.addCleanup(patch.stop)
        return made

    def test_a_missing_choice_is_refused_and_never_the_screen(self):
        self.one(("Demo", 5, 1, "a.exe"))
        for bad in ({"kind": "screen", "window": ""}, {"kind": "window"}, {"kind": "window", "window": "  "}, {}, None,
                    {"kind": "window", "window": "Other"}, "window", "fortnite", "win:zz", "win:9:1:1:77"):
            with self.assertRaises(sources.SourceUnavailable, msg=str(bad)):
                sources.resolve(bad)
        self.assertEqual(sources.resolve({"kind": "screen"}).kind, "screen")

    def test_same_title_is_ambiguous_but_ids_are_not(self):
        a, b = self.one(("Demo", 5, 1, "a.exe"), ("Demo", 6, 2, "b.exe"))
        with self.assertRaisesRegex(sources.SourceUnavailable, "2 windows"):
            sources.resolve({"kind": "window", "window": "demo"})
        self.assertNotEqual(a.id, b.id)
        self.assertEqual(sources.resolve({"kind": "window", "window": a.id}).key, a.key)
        self.assertEqual(sources.resolve(b.id).key, b.key)

    def test_a_reused_handle_or_a_restarted_app_is_not_the_same_window(self):
        a, = self.one(("Demo", 5, 1, "a.exe"))
        self.assertTrue(sources.still_there(a))
        for change in ({"pid": 2}, {"started": 78}, {"tid": 9}):
            with mock.patch.object(windows, "_bind", lambda h: windows.Binding(**{**a.__dict__, **change})):
                self.assertFalse(sources.still_there(a))
                with self.assertRaises(sources.SourceUnavailable):
                    sources.resolve(a.id)

    def test_a_game_is_found_by_its_program_not_by_a_page_with_its_name(self):
        self.one(("Fortnite - Browser", 900, 1, "chrome.exe"), ("Fortnite  ", 50, 2, "FortniteClient-Win64-Shipping.exe"),
                 ("Tool", 3, 2, "FortniteClient-Win64-Shipping.exe"))
        found = sources.resolve("fortnite")
        self.assertEqual((found.hwnd, found.game), (50, True))
        self.assertEqual(sources.resolve({"kind": "window", "window": found.id}).game, True)

    def test_a_window_is_refused_where_it_cannot_be_isolated(self):
        with mock.patch.object(windows, "WINDOWS", False), mock.patch.object(command, "MAC", True):
            for target in ("uefn", "fortnite", "window"):
                with self.assertRaises(ValueError):
                    command.candidates(target, "Demo", 30, [])
            self.assertIn(command.MAC_SCREEN + ":none", command.candidates("screen", "", 30, [])[0][0])

    def test_a_minimized_window_is_refused(self):
        a, = self.one(("Demo", 500, 1, "a.exe"))
        with mock.patch.object(windows, "minimized", lambda h: True), self.assertRaisesRegex(ValueError, "minimized"):
            windows.check(a.id)

    def test_the_hide_cursor_setting_reaches_a_window(self):
        a, = self.one(("Demo", 500, 1, "a.exe"))
        with mock.patch.object(windows, "minimized", lambda h: False):
            plain = feed.window_input(a, 30)
        with mock.patch.object(feed.Feed, "_grab"), mock.patch.object(feed.Feed, "_plug"), \
                mock.patch.object(feed.Feed, "_watch"):
            for inputs, cursor in ((plain, 1), (session.hide_cursor(plain), 0)):
                run = feed.Feed(["ffmpeg", *inputs])
                self.addCleanup(run.close)
                self.assertEqual((run._size, run.bound), ((500, 500, 30, cursor), a.id))

    def test_no_window_command_names_the_desktop(self):
        self.one(("Demo", 500, 1, "a.exe"))
        with mock.patch.object(windows, "minimized", lambda h: False), mock.patch.object(command, "LINUX", False), \
                mock.patch.object(command, "MAC", False), mock.patch.object(audio, "app_sound_available", lambda: False):
            for inputs, _sound in command.candidates("window", "Demo", 30, command.audio_input("auto", "")):
                text = " ".join(inputs)
                self.assertIn("imk-window:win:", text)
                for word in ("desktop", "ddagrab", "gdigrab", "title="):
                    self.assertNotIn(word, text)


@live
class Live(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def window(self, title, color):
        made = Window(title, color)
        self.addCleanup(made.kill)
        return made

    def bind(self, window):
        return windows._bind(window.hwnd)

    def receiver(self):
        """A local receiver: records everything that is sent to its address."""
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        out = self.tmp / ("got%d.ts" % port)

        def take():
            server = socket.create_server(("127.0.0.1", port))
            ready.set()
            client, _ = server.accept()
            with open(out, "wb") as fh:
                try:
                    while data := client.recv(1 << 16):
                        fh.write(data)
                except ConnectionResetError:
                    pass
            client.close()
            server.close()

        ready = threading.Event()
        thread = threading.Thread(target=take, daemon=True)
        thread.start()
        ready.wait(5)
        return "tcp://127.0.0.1:%d" % port, out, thread

    def send(self, binding, url):
        cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostats", *feed.window_input(binding, 30),
               "-c:v", "mpeg2video", "-q:v", "2", "-g", "1", "-f", "mpegts", url]
        proc, run = wayland.popen(cmd, stdin=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.addCleanup(run.close)
        self.addCleanup(proc.kill)
        return proc, run, cmd

    def finish(self, proc, run, thread):
        proc.stdin.write(b"q\n")
        proc.stdin.close()
        proc.wait(15)
        run.close()
        thread.join(5)

    def test_two_windows_with_one_name_and_the_right_one_is_sent(self):
        a, b = self.window("IMK Demo", "00c040"), self.window("IMK Demo", "d02020")
        self.assertNotEqual(self.bind(a).id, self.bind(b).id)
        with self.assertRaisesRegex(ValueError, "2 windows"):
            sources.resolve({"kind": "window", "window": "IMK Demo"})
        url, out, thread = self.receiver()
        proc, run, _cmd = self.send(sources.resolve(self.bind(b).id), url)
        time.sleep(2)
        self.finish(proc, run, thread)
        got = frames(out)
        self.assertGreater(len(got), 10)  # a still window keeps the stream moving
        for spots in got:
            self.assertTrue(all(near(c, RED) for c in spots), spots)

    def closing(self, how):
        app, other = self.window("IMK App", "00c040"), self.window("IMK App", "d02020")
        url, out, thread = self.receiver()
        proc, run, cmd = self.send(self.bind(app), url)
        time.sleep(2)
        how(app)
        gone = time.monotonic()
        while run.state == "live" and time.monotonic() - gone < 5:
            time.sleep(0.01)
        self.assertLess(time.monotonic() - gone, 1.0)
        time.sleep(1.5)
        self.assertIsNone(proc.poll())  # waits for a new choice
        with self.assertRaises(wayland.PortalUnavailable):  # a reconnect does not take anything else
            wayland.popen(cmd)
        run.rebind(self.bind(other))
        time.sleep(1.5)
        self.finish(proc, run, thread)
        kinds = []
        for spots in frames(out):
            kind = next((n for n, c in (("app", GREEN), ("slate", GREY), ("other", RED)) if all(near(s, c) for s in spots)), None)
            self.assertIsNotNone(kind, "a frame shows something else: %s" % spots)
            if not kinds or kinds[-1] != kind:
                kinds.append(kind)
        self.assertEqual(kinds, ["app", "slate", "other"])

    def test_a_killed_app_gives_a_slate_until_a_new_choice(self):
        self.closing(lambda w: w.kill())

    def test_a_closed_window_of_a_running_app_does_too(self):
        self.closing(lambda w: w.close_window())

    def test_hiding_on_request_shows_the_slate(self):
        app = self.window("IMK Hide", "00c040")
        url, out, thread = self.receiver()
        proc, run, _cmd = self.send(self.bind(app), url)
        time.sleep(1.5)
        run.stop_private()
        time.sleep(1.5)
        self.finish(proc, run, thread)
        self.assertTrue(all(near(c, GREY) for c in frames(out)[-1]))
        self.assertEqual(run.status()["state"], "lost")


if __name__ == "__main__":
    unittest.main()
