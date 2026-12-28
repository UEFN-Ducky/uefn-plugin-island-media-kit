"""Sound sources: which are chosen, that each is heard once in the mix and alone on its own track, and silence on loss."""
import array
import json
import math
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
from backend.capture import audio, command, feed, wayland, windows
from backend.stream import sources
from test_source_binding import FFMPEG, live
from window_fixture import Window

TONES = {"app": 500, "mic": 1100, "desktop": 1700}
QUIET_TONE = """
import winsound,wave,array,math,tempfile,os,sys,time
f=float(sys.argv[1]);d=tempfile.mkdtemp();p=os.path.join(d,'t.wav')
w=wave.open(p,'wb');w.setnchannels(1);w.setsampwidth(2);w.setframerate(48000)
w.writeframes(array.array('h',[int(160*math.sin(2*math.pi*f*i/48000)) for i in range(48000*8)]).tobytes());w.close()
winsound.PlaySound(p,winsound.SND_FILENAME|winsound.SND_ASYNC);print('on',flush=True);time.sleep(8)
"""


class ToneListener:
    """Stands in for a device: a steady tone per source, 10 ms at a time."""

    def __init__(self, src, device, pid, push):
        self.error, self._stop = "", threading.Event()
        self.args = (src, device, pid)
        step = 2 * math.pi * TONES[src] / audio.RATE
        second = array.array("h", [int(6000 * math.sin(step * (i // 2))) for i in range(2 * audio.RATE)]).tobytes() * 2

        def run():
            sent, began = 0, time.monotonic()
            while not self._stop.wait(0.01):
                due = min(int((time.monotonic() - began) * audio.RATE), sent + audio.RATE // 4)
                at = sent % audio.RATE * 4
                push(second[at:at + (due - sent) * 4])
                sent = due

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()

    def wait_ready(self, timeout=0):
        return True

    def close(self):
        self._stop.set()


def strength(samples, tone):
    count = len(samples)
    real = sum(v * math.cos(2 * math.pi * tone * i / audio.RATE) for i, v in enumerate(samples))
    imag = sum(v * math.sin(2 * math.pi * tone * i / audio.RATE) for i, v in enumerate(samples))
    return 2 * math.hypot(real, imag) / max(1, count)


def heard(path, track, start, seconds=0.5):
    raw = subprocess.run([FFMPEG, "-v", "error", "-i", str(path), "-map", "0:a:%d" % track, "-ss", str(start), "-t",
                          str(seconds), "-ac", "1", "-ar", str(audio.RATE), "-f", "s16le", "-"], capture_output=True).stdout
    samples, part = array.array("h", raw), audio.RATE // 20
    parts = [samples[i:i + part] for i in range(0, len(samples) - part + 1, part)]
    # the middle of ten short looks: one hiccup of a busy PC does not count
    return {name: sorted(strength(p, tone) for p in parts)[len(parts) // 2] for name, tone in TONES.items()}


def recorded(run, seconds):
    """Wait until this much of the recording itself has passed."""
    until = time.monotonic() + 30
    while (run._began is None or time.monotonic() - run._began < seconds) and time.monotonic() < until:
        time.sleep(0.02)


class Choices(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(audio, "app_sound_available", lambda: True)
        patch.start()
        self.addCleanup(patch.stop)

    def test_labels_and_order(self):
        self.assertEqual([t["label"] for t in audio.tracks("app+mic", "fortnite", True)], ["Game", "Mic"])
        self.assertEqual([t["label"] for t in audio.tracks("app", "window")], ["App"])
        self.assertEqual([t["label"] for t in audio.tracks("desktop+mic:a+mic:b", "screen")], ["Desktop", "Mic", "Mic 2"])
        self.assertEqual(audio.tracks("none", "screen"), [])

    def test_auto_is_the_app_or_the_desktop_and_never_a_microphone(self):
        self.assertEqual([t["src"] for t in audio.tracks("auto", "window")], ["app"])
        self.assertEqual([t["src"] for t in audio.tracks("auto", "screen")], ["desktop"])

    def test_the_same_sound_twice_is_refused(self):
        with self.assertRaisesRegex(ValueError, "twice"):
            audio.tracks("app+desktop", "window")
        self.assertEqual(len(audio.tracks("mic+mic", "screen")), 1)

    def test_missing_app_sound_is_said_and_not_replaced(self):
        with mock.patch.object(audio, "app_sound_available", lambda: False):
            self.assertEqual(audio.tracks("auto", "window"), [])
            with self.assertRaisesRegex(ValueError, "App sound isn't available"):
                audio.tracks("app+mic", "window")

    def test_the_older_microphone_name_still_works(self):
        self.assertEqual(audio.tracks("dshow:My Mic", "screen")[0]["id"], "My Mic")

    @unittest.skipUnless(windows.WINDOWS, "Windows sound inputs")
    def test_screen_sound_is_lined_up_with_the_picture(self):
        inputs, has = command.candidates("screen", "", 30, command.audio_input("auto", ""))[0]
        self.assertTrue(has)
        self.assertEqual(inputs[inputs.index("-isync") + 1], "0")
        self.assertIn("RTCTIME", inputs[3])

    @unittest.skipUnless(windows.WINDOWS, "Windows sound inputs")
    def test_a_microphone_that_is_gone_is_not_replaced(self):
        listener = audio.Listener("mic", "no such microphone", 0, lambda data: None)
        self.addCleanup(listener.close)
        self.assertFalse(listener.wait_ready())
        self.assertIn("not connected", listener.error)


@live
class Recorded(unittest.TestCase):
    def setUp(self):
        self.window = Window("IMK Sound", "00c040")
        self.addCleanup(self.window.kill)
        self.binding = windows._bind(self.window.hwnd)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def record(self, choice, during, out="take.mp4"):
        inputs, has = command.candidates("window", self.binding.id, 30, command.audio_input(choice, ""))[0]
        self.assertTrue(has)
        out = Path(self.tmp.name) / out
        cmd = command.record_command(FFMPEG, inputs, has, out, 30, "mpeg4")
        proc, run = wayland.popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.addCleanup(run.close)
        during(run)
        _out, said = proc.communicate(b"q\n", 20)
        run.close()
        self.assertEqual(proc.returncode, 0, said[-800:])
        return out

    def streams(self, path):
        probe = str(Path(FFMPEG).with_name("ffprobe" + Path(FFMPEG).suffix))
        return json.loads(subprocess.run([probe, "-v", "error", "-show_streams", "-of", "json", str(path)],
                                         capture_output=True, text=True).stdout)["streams"]

    def test_app_and_mic_are_heard_once_and_go_silent_with_the_window(self):
        levels = {}

        def during(run):
            recorded(run, 4)
            levels.update(run.levels())
            self.window.kill()
            time.sleep(2)

        with mock.patch.object(feed.Feed, "listen", ToneListener):
            take = self.record("app+mic", during)
        video, *sound = self.streams(take)
        self.assertEqual([s["tags"]["handler_name"] for s in sound], ["Mix", "App", "Mic"])
        self.assertLess(abs(float(video["duration"]) - float(sound[0]["duration"])), 0.4)
        self.assertGreater(min(levels.values()), 0.1)
        for track, expect in ((0, {"app", "mic"}), (1, {"app"}), (2, {"mic"})):
            got = heard(take, track, 3)
            for name, value in got.items():
                if name in expect:
                    self.assertAlmostEqual(value, 6000, delta=900, msg="track %d %s" % (track, got))
                else:
                    self.assertLess(value, 60, "track %d %s" % (track, got))
            self.assertLess(max(heard(take, track, float(video["duration"]) - 1).values()), 5)

    def test_mute_silences_one_source_only(self):
        with mock.patch.object(feed.Feed, "listen", ToneListener):
            take = self.record("app+mic", lambda run: (run.mute("Mic"), recorded(run, 4)))
        got = heard(take, 0, 3)
        self.assertGreater(got["app"], 5000)
        self.assertLess(got["mic"], 60)

    def test_sound_that_fails_to_open_is_refused_when_it_was_asked_for(self):
        broken = mock.Mock(return_value=mock.Mock(wait_ready=lambda: False, error="the microphone is not connected"))
        with mock.patch.object(feed.Feed, "listen", broken), self.assertRaisesRegex(OSError, "Mic sound is not available"):
            self.record("mic", lambda run: None)
        self.assertIsNone(self.window.proc.poll())

    def test_stream_inputs_carry_picture_and_sound(self):
        args = sources.inputs({"kind": "window", "window": self.binding.id}, 30, "app+mic")
        self.assertEqual(args.count("-i"), 2)
        self.assertIn("[1:a]", sources.mix(args))
        self.assertTrue(sources.mix(args).endswith("[mix]"))
        self.assertEqual(sources.mix(sources.inputs({"kind": "window", "window": self.binding.id}, 30, "none")), "")

    @unittest.skipUnless(audio.app_sound_available() and audio.available()["desktop"], "needs a sound output")
    def test_only_the_chosen_app_is_heard(self):
        """Two real programs play very quiet tones; process loopback hears just the one asked for."""
        one, two = [subprocess.Popen([sys.executable, "-c", QUIET_TONE, str(f)], stdout=subprocess.PIPE) for f in (500, 1100)]
        for p in (one, two):
            self.addCleanup(p.stdout.close)
            self.addCleanup(p.wait)
            self.addCleanup(p.kill)
            p.stdout.readline()
        time.sleep(0.5)
        got = []
        listener = audio.Listener("app", "", one.pid, got.append)
        self.assertTrue(listener.wait_ready(), listener.error)
        time.sleep(1.2)
        listener.close()
        samples = array.array("h", b"".join(got))[::2][-24000:]
        self.assertGreater(strength(samples, 500), 80)
        self.assertLess(strength(samples, 1100), 2)


if __name__ == "__main__":
    unittest.main()
