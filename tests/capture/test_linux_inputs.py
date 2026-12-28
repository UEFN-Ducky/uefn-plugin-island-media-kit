"""Linux capture inputs: x11grab for the screen and windows, pulse audio when ffmpeg lists it."""
import unittest
from unittest import mock

from backend.capture import command


class LinuxInputs(unittest.TestCase):
    def test_linux_uses_x11grab_and_pulse(self):
        x11 = {"DISPLAY": ":1", "WAYLAND_DISPLAY": "", "XDG_SESSION_TYPE": "x11"}
        with mock.patch.object(command, "LINUX", True), mock.patch.dict("os.environ", x11), \
                mock.patch.object(command.windows, "WINDOWS", False):
            self.assertEqual(command.video_candidates("screen", "", 30), [["-f", "x11grab", "-framerate", "30", "-i", ":1"]])
            with self.assertRaises(ValueError):  # x11grab would record the whole screen
                command.video_candidates("uefn", "", 30)
            self.assertEqual(command.audio_input("auto", " D  pulse  Pulse audio output"), ["-f", "pulse", "-i", "default"])
            self.assertEqual(command.audio_input("auto", "nothing"), [])

    def test_windows_screen_fallback_unchanged(self):
        with mock.patch.object(command, "LINUX", False), mock.patch.object(command, "MAC", False):
            self.assertEqual(command.video_candidates("screen", "", 30)[1], ["-f", "gdigrab", "-framerate", "30", "-i", "desktop"])


if __name__ == "__main__":
    unittest.main()
