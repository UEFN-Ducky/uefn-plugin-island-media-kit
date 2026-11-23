"""Linux capture inputs: x11grab for the screen and windows, pulse audio when ffmpeg lists it."""
import unittest
from unittest import mock

from backend.capture import command


class LinuxInputs(unittest.TestCase):
    def test_linux_uses_x11grab_and_pulse(self):
        with mock.patch.object(command, "LINUX", True), mock.patch.dict("os.environ", {"DISPLAY": ":1"}):
            self.assertEqual(command.video_candidates("uefn", "", 30), [["-f", "x11grab", "-framerate", "30", "-i", ":1"]])
            self.assertEqual(command.audio_input("auto", " D  pulse  Pulse audio output"), ["-f", "pulse", "-i", "default"])

    def test_windows_inputs_unchanged(self):
        with mock.patch.object(command, "LINUX", False):
            self.assertEqual(command.video_candidates("screen", "", 30)[1], ["-f", "gdigrab", "-framerate", "30", "-i", "desktop"])
            self.assertEqual(command.audio_input("auto", "pulse"), [])


if __name__ == "__main__":
    unittest.main()
