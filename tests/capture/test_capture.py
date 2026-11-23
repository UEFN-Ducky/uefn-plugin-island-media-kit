import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend" / "capture"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend import capture
from backend.capture import command, session


class Core:
    pass


windows_only = unittest.skipUnless(sys.platform == "win32", "Windows capture inputs (gdigrab/ddagrab/WASAPI) and a .cmd fake ffmpeg; Linux: test_linux_inputs, test_wayland")


class CommandTests(unittest.TestCase):
    @windows_only
    def test_screen_prefers_ddagrab_then_gdigrab(self):
        c = command.candidates("screen", "", 30, [])
        self.assertIn("ddagrab", " ".join(c[0][0]))
        self.assertIn("gdigrab", c[1][0])

    @windows_only
    def test_window_uses_title(self):
        c = command.candidates("uefn", "", 30, [])
        self.assertIn("title=Unreal Editor for Fortnite", c[0][0])
        with self.assertRaises(ValueError):
            command.candidates("window", "", 30, [])

    @windows_only
    def test_audio_and_silent_fallback(self):
        a = command.audio_input("auto", "DE wasapi  Windows WASAPI")
        self.assertEqual(a[:2], ["-f", "wasapi"])
        self.assertEqual(command.audio_input("auto", "DE gdigrab"), [])
        self.assertEqual(command.audio_input("dshow:Mic", "")[-1], "audio=Mic")
        c = command.candidates("screen", "", 30, a)
        self.assertEqual([has for _, has in c], [True, True, False, False])

    def test_record_and_replay_commands(self):
        rec = command.record_command("ff", ["-i", "x"], True, "o.mp4", 60)
        self.assertIn("aac", rec)
        self.assertEqual(rec[-1], "o.mp4")
        rep = command.replay_command("ff", ["-i", "x"], False, "seg%03d.ts", 30)
        self.assertEqual(rep[rep.index("-segment_wrap") + 1], "8")
        self.assertNotIn("aac", rep)

    def test_pick_segments_newest_first_window(self):
        rows = [("s%d" % i, i) for i in (3, 1, 2, 5, 4, 0, 6, 7, 8)]
        self.assertEqual(command.pick_segments(rows, 10), ["s6", "s7", "s8"])

    def test_concat_list_quotes(self):
        self.assertEqual(command.concat_list(["a\\b'c.ts"]), "file 'a/b'\\''c.ts'\n")


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.py = sys.executable
        script = Path(self.tmp.name) / "fake.py"
        # Fake "ffmpeg": exits at once for ddagrab input, else writes the output file and waits for q.
        script.write_text(
            "import sys,time\n"
            "a=sys.argv[1:]\n"
            "if any('ddagrab' in x for x in a): sys.exit(1)\n"
            "open(a[-1],'wb').write(b'x'*10) if a[-1].endswith('.mp4') and '-f' in a and 'segment' not in a else None\n"
            "sys.stdin.readline()\n")
        self.script = script

    def fake(self):
        launcher = Path(self.tmp.name) / "ff.cmd"
        launcher.write_text('@"%s" "%s" %%*\r\n' % (self.py, self.script))
        return launcher

    @windows_only
    def test_fallback_and_stop(self):
        ff = self.fake()
        orig = (session.ffmpeg_path, session.STARTUP_SECONDS, session.device_text, session.pick_encoder)
        session.ffmpeg_path = lambda: ff
        session.STARTUP_SECONDS = 10.0  # the fake (cmd -> python) can need several seconds to exit on a busy PC
        session.device_text = lambda f: ""
        session.pick_encoder = lambda f: "libx264"
        s = None
        try:
            s = session.Session("record", "screen", "", 30, "none", base=self.tmp.name).start()
            self.assertEqual(s.backend, "gdigrab")
            self.assertTrue(s.running)
            s.stop()
            self.assertFalse(s.running)
            self.assertTrue(s.output.exists())
        finally:
            if s is not None:
                s.stop(kill=True)
            session.ffmpeg_path, session.STARTUP_SECONDS, session.device_text, session.pick_encoder = orig

    def test_encoder_args(self):
        self.assertEqual(command.encode_args("libx264"), command.ENCODE)
        self.assertEqual(command.encode_args("libopenh264")[:2], ["-c:v", "libopenh264"])
        rec = command.record_command("ff", ["-i", "x"], False, "o.mp4", 60, "h264_nvenc")
        self.assertIn("h264_nvenc", rec)
        self.assertNotIn("libx264", rec)

    def test_replay_save_needs_segments(self):
        s = session.Session("replay", "screen", "", 30, "none", base=self.tmp.name)
        s.folder.mkdir(parents=True)
        with self.assertRaises(ValueError):
            s.save_replay()


class ActionTests(unittest.TestCase):
    def test_validation_and_unknown_id(self):
        core = Core()
        acts = capture.build(None, core)
        self.assertEqual(sorted(acts), ["imk_record_list", "imk_record_save_replay", "imk_record_start", "imk_record_stop"])
        self.assertEqual(acts["imk_record_start"](fps=500)["code"], "invalid_arguments")
        self.assertEqual(acts["imk_record_start"](target="nope")["code"], "invalid_arguments")
        self.assertEqual(acts["imk_record_stop"]("zzz")["code"], "not_found")
        self.assertEqual(acts["imk_record_list"]()["records"], [])
        self.assertEqual(core.playtester_record["stop"]("r1")["code"], "not_found")


if __name__ == "__main__":
    unittest.main()
