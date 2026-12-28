"""The window picker's list and the sound meter: right window, right source, nothing opened unasked, ends by itself."""
import base64
import io
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from backend.capture import sources_panel, windows
from test_audio_sources import ToneListener
from window_fixture import Window

MICS = [dict(id="m1", name="Desk mic"), dict(id="m2", name="Headset")]


class Levels(unittest.TestCase):
    def setUp(self):
        self.opened = []

        def listen(*args):
            self.opened.append(ToneListener(*args))
            return self.opened[-1]

        self.have = dict(app=True, desktop=True, mics=MICS, note="")
        self.meter = sources_panel.Meter(listen, lambda: self.have)
        self.ask = sources_panel.build(self.meter)["imk_capture_levels"]
        for patch in (mock.patch.object(windows, "still_there", lambda b: b == "win:a:7:1:1"),
                      mock.patch.object(sources_panel, "IDLE_S", 0.6)):
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(lambda: [t.close() for t in self.opened])

    def rows(self, **kw):
        out = self.ask(**kw)
        self.assertTrue(out["ok"])
        return {r["id"]: r for r in out["sources"]}

    def test_a_tone_is_measured_and_the_meter_stops_by_itself(self):
        call = dict(window="win:a:7:1:1", sound="app+mic:m2")
        until = time.monotonic() + 10
        rows = self.rows(**call)
        while min(rows[n]["peak_db"] for n in ("app", "desktop", "mic:m2")) < -20 and time.monotonic() < until:
            time.sleep(0.05)
            rows = self.rows(**call)
        for name in ("app", "desktop", "mic:m2"):  # a tone of 6000: peak -14.7 dB, 3 dB less on average
            self.assertAlmostEqual(rows[name]["peak_db"], -14.7, delta=0.5)
            self.assertAlmostEqual(rows[name]["rms_db"], -17.8, delta=1)
        self.assertEqual({t.args for t in self.opened}, {("app", "", 7), ("desktop", "", 0), ("mic", "m2", 0)})
        self.assertEqual(len(self.opened), 3)  # later questions used the same ears
        self.assertTrue(self.meter.running)
        until = time.monotonic() + 5
        while self.meter.running and time.monotonic() < until:
            time.sleep(0.05)
        self.assertFalse(self.meter.running)
        time.sleep(0.1)
        self.assertTrue(all(t._stop.is_set() for t in self.opened))
        self.rows(sound="")  # and starts again when asked
        self.assertTrue(self.meter.running)

    def test_a_microphone_is_listed_but_only_opened_when_chosen(self):
        rows = self.rows()
        self.assertEqual([i for i in rows if i.startswith("mic")], ["mic", "mic:m1", "mic:m2"])
        self.assertIsNone(rows["mic:m1"]["peak_db"])
        self.assertTrue(rows["mic:m1"]["available"])
        self.assertEqual([t.args[0] for t in self.opened], ["desktop"])

    def test_what_is_missing_says_why(self):
        self.assertIn("Choose a window", self.rows()["app"]["reason"])
        self.assertIn("closed", self.rows(window="win:b:9:1:1")["app"]["reason"])
        self.have = dict(app=False, desktop=False, mics=[], note="")
        self.meter._have = None
        rows = self.rows(window="win:a:7:1:1", sound="mic")
        self.assertEqual([r["available"] for r in rows.values()], [False, False, False])
        self.assertTrue(all(r["reason"] for r in rows.values()))

    def test_another_choice_closes_the_old_ear(self):
        self.rows(sound="mic:m1")
        self.rows(sound="mic:m2")
        mics = {t.args[1]: t._stop.is_set() for t in self.opened if t.args[0] == "mic"}
        self.assertEqual(mics, {"m1": True, "m2": False})

    def test_both_are_panel_calls_only(self):
        self.assertTrue(all(fn.panel_only for fn in sources_panel.build(self.meter).values()))


@unittest.skipUnless(windows.WINDOWS, "real windows")
class Pictures(unittest.TestCase):
    def test_two_windows_with_one_name_have_their_own_id_and_picture(self):
        from PIL import Image
        made = [Window("IMK Pick", "00c040"), Window("IMK Pick", "d02020")]
        for window in made:
            self.addCleanup(window.kill)
        real = windows.bindings
        # Only the test's own windows: a test takes no picture of anything else that is open
        with mock.patch.object(windows, "bindings", lambda: [b for b in real() if b.hwnd in [m.hwnd for m in made]]):
            time.sleep(0.5)
            out = sources_panel.build()["imk_capture_windows"]()
        rows = {windows.parse(r["id"])[0]: r for r in out["windows"]}
        self.assertEqual(set(rows), {m.hwnd for m in made})
        for window, color in zip(made, ((0, 192, 64), (208, 32, 32))):
            row = rows[window.hwnd]
            self.assertEqual((row["title"], row["w"], row["h"], row["minimized"]), ("IMK Pick", 640, 360, False))
            head, data = row["thumb"].split(",", 1)
            self.assertEqual(head, "data:image/jpeg;base64")
            image = Image.open(io.BytesIO(base64.b64decode(data)))
            self.assertEqual(image.size, (320, 180))
            self.assertTrue(all(abs(a - b) < 12 for a, b in zip(image.getpixel((160, 20)), color)), image.getpixel((160, 20)))
            self.assertEqual(windows.resolve("window", row["id"]).hwnd, window.hwnd)

    def test_a_minimized_window_has_no_picture_and_says_so(self):
        one = windows.Binding("window", "Demo", 5, 1, 1, 1, "a.exe")
        with mock.patch.object(windows, "bindings", lambda: [one]), mock.patch.object(windows, "minimized", lambda h: True), \
                mock.patch.object(sources_panel, "_picture") as picture:
            row = sources_panel.build()["imk_capture_windows"]()["windows"][0]
        picture.assert_not_called()
        self.assertEqual((row["thumb"], row["minimized"]), ("", True))
        self.assertIn("Minimized", row["note"])


if __name__ == "__main__":
    unittest.main()
