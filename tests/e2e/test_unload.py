"""unload(): the host's hook stops a running capture and a live stream, and no ffmpeg is left."""
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path

import psutil

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness


def ours():
    """ffmpeg children of this process, not counting the local RTMP listener (-listen)."""
    out = []
    for p in psutil.Process().children(recursive=True):
        try:
            if "ffmpeg" in p.name().lower() and "-listen" not in p.cmdline():
                out.append(p)
        except psutil.NoSuchProcess:
            pass
    return out


def wait_for(check, seconds=30):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        time.sleep(.1)
    return False


class Unload(unittest.TestCase):
    def setUp(self):
        self.host = harness.Host()
        self.backend = harness.plugin()
        session = self.backend.capture.session
        saved = (session.ffmpeg_path, session.device_text, session.root, session.command.candidates)
        # A test pattern instead of the desktop: the check is about real ffmpeg children.
        session.ffmpeg_path = lambda: harness.FFMPEG
        session.device_text = lambda f: ""
        session.root = lambda: self.host.tmp
        session.command.candidates = lambda *a, **k: [(["-re", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30"], False)]
        self.addCleanup(lambda: (setattr(session, "ffmpeg_path", saved[0]), setattr(session, "device_text", saved[1]),
                                 setattr(session, "root", saved[2]), setattr(session.command, "candidates", saved[3])))
        self.addCleanup(self.host.close)
        self.addCleanup(self.backend.unload)

    def test_unload_stops_capture_and_stream(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        url = "rtmp://127.0.0.1:%d/live/key" % port
        listener = subprocess.Popen([harness.FFMPEG, "-v", "error", "-listen", "1", "-i", url, "-c", "copy", "-f", "flv",
                                     str(self.host.tmp / "rx.flv")], stdin=subprocess.DEVNULL)
        self.addCleanup(listener.kill)
        time.sleep(1)

        rec = self.host.call("imk_record_start", target="screen", fps=30, max_seconds=60)
        engine = self.backend.stream.engine
        cmd = engine.build_command(harness.FFMPEG, [url], preset="720p30", source={"kind": "test"},
                                   encoder=engine.pick_encoder(harness.FFMPEG))
        streamer = engine.Streamer(cmd, ["local"], scrub=lambda t: t).start()
        self.assertTrue(wait_for(lambda: streamer.state == "live" and len(ours()) == 2), (streamer.state, ours()))
        self.assertTrue(rec["record"]["running"])

        stopped = self.backend.unload()
        print("unload:", stopped)
        self.assertEqual(stopped, dict(captures=1, streams=1))
        self.assertTrue(wait_for(lambda: not ours(), 5), ours())
        self.assertEqual(streamer.state, "stopped")
        self.assertFalse(self.host.call("imk_record_list")["records"][0]["running"])


if __name__ == "__main__":
    unittest.main()
