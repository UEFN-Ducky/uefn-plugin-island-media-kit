"""Wayland capture: a portal reply becomes a PipeWire feed on ffmpeg's input; X11 and Windows are unchanged."""
import os
import subprocess
import sys
import unittest
from unittest import mock

from backend.capture import command, wayland
from backend.stream import engine

WAYLAND = {"XDG_SESSION_TYPE": "wayland", "WAYLAND_DISPLAY": "wayland-0", "DISPLAY": ":0"}
X11 = {"XDG_SESSION_TYPE": "x11", "WAYLAND_DISPLAY": "", "DISPLAY": ":0"}


class FakeBus:
    """The ScreenCast portal's answers, as Ducky's PortalBus returns them."""

    def __init__(self, fail=None):
        self.calls, self.fail = [], fail
        self.r, self.w = os.pipe()

    def request(self, method, *args):
        self.calls.append((method, args))
        if self.fail:
            raise self.fail
        return {"CreateSession": {"session_handle": "/s/1"}, "SelectSources": {},
                "Start": {"restore_token": "tok-2", "streams": [(42, {"size": (1920, 1080)})]}}[method]

    def open_pipewire_remote(self, session):
        os.close(self.r)
        return self.w


class Wayland(unittest.TestCase):
    def test_wayland_inputs_name_the_feed(self):
        with mock.patch.object(command, "LINUX", True), mock.patch.dict(os.environ, WAYLAND):
            self.assertEqual(command.video_candidates("screen", "", 30),
                             [["-thread_queue_size", "512", "-f", "yuv4mpegpipe", "-i", "pipewire-feed:30:1"]])
            self.assertIn("pipewire-feed:60:2", command.video_candidates("uefn", "", 60)[0])
        with mock.patch.object(engine.sys, "platform", "linux"), mock.patch.dict(os.environ, WAYLAND):
            self.assertIn("pipewire-feed:30:1", engine.source_args({"kind": "screen"}, 30))

    def test_fake_portal_reply_gives_pipewire_input(self):
        bus, spawned = FakeBus(), []

        def spawn(argv, **kw):
            spawned.append((argv, kw))
            return mock.Mock(poll=lambda: None)

        token = os.path.join(self._tmp(), "token")
        with open(token, "w") as fh:
            fh.write("tok-1")
        feed_factory = lambda fps, types: wayland.Feed(fps, types, bus=bus, spawn=spawn, token_path=token)
        proc, feed = wayland.popen(["ffmpeg", "-f", "yuv4mpegpipe", "-i", "pipewire-feed:30:1", "out.mp4"],
                                   feed_factory=feed_factory, spawn=spawn, stdin=-1)
        gst, ffmpeg = spawned
        self.assertIn("path=42", gst[0])
        self.assertIn("video/x-raw,format=I420,framerate=30/1", gst[0])
        self.assertEqual(ffmpeg[0][4], "pipe:%d" % feed.read_fd)
        self.assertEqual(ffmpeg[1], {"pass_fds": (feed.read_fd,), "stdin": -1})
        select = dict(bus.calls)["SelectSources"][1]
        self.assertEqual((select["types"], select["persist_mode"], select["restore_token"]), (1, 2, "tok-1"))
        with open(token) as fh:
            self.assertEqual(fh.read(), "tok-2")  # the new single-use token is kept for next time

    def test_no_portal_says_what_to_install(self):
        with mock.patch.object(wayland, "_portal_bus", side_effect=wayland.PortalUnavailable(wayland.NO_PORTAL)):
            with self.assertRaises(wayland.PortalUnavailable) as err:
                wayland.Feed(30)
        self.assertIn("xdg-desktop-portal-gnome", str(err.exception))
        self.assertIn("X11", str(err.exception))
        with self.assertRaises(wayland.PortalUnavailable):
            wayland.open_stream(bus=FakeBus(fail=OSError("org.freedesktop.DBus.Error.ServiceUnknown")))

    def test_x11_keeps_x11grab(self):
        with mock.patch.object(command, "LINUX", True), mock.patch.dict(os.environ, X11):
            self.assertEqual(command.video_candidates("screen", "", 30), [["-f", "x11grab", "-framerate", "30", "-i", ":0"]])

    def test_windows_unchanged(self):
        with mock.patch.object(command, "LINUX", False), mock.patch.dict(os.environ, WAYLAND):
            self.assertEqual(command.video_candidates("screen", "", 30)[1], ["-f", "gdigrab", "-framerate", "30", "-i", "desktop"])
        with mock.patch.object(engine.sys, "platform", "win32"):
            self.assertEqual(engine.source_args({"kind": "screen"}, 30)[:6], ["-f", "gdigrab", "-framerate", "30", "-i", "desktop"])
        spawn = mock.Mock(return_value="proc")
        self.assertEqual(wayland.popen(["ffmpeg", "-i", "x"], spawn=spawn, creationflags=8), ("proc", None))
        spawn.assert_called_once_with(["ffmpeg", "-i", "x"], creationflags=8)

    @unittest.skipUnless(sys.platform.startswith("linux"), "pass_fds is POSIX")
    def test_child_reads_the_feed_as_pipe_n(self):
        class PipeFeed:  # stands in for gst-launch: the feed's bytes are already on the pipe
            def __init__(self, fps, types):
                self.read_fd, w = os.pipe()
                os.write(w, b"YUV4MPEG2")
                os.close(w)

            def close(self):
                pass

        reader = "import os,sys;sys.stdout.write(os.read(int(sys.argv[1][5:]),9).decode())"
        proc, _feed = wayland.popen([sys.executable, "-c", reader, "pipewire-feed:30:1"], feed_factory=PipeFeed,
                                    stdout=subprocess.PIPE)
        self.assertEqual(proc.communicate(timeout=30)[0], b"YUV4MPEG2")

    def _tmp(self):
        import tempfile

        d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, d, True)
        return d


if __name__ == "__main__":
    unittest.main()
