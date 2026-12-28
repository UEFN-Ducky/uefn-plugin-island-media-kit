"""What the Live screen shows is what a service gets. Local receivers only."""
import array
import base64
import math
import os
import subprocess
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_stream import FFMPEG, Listener, build_actions, engine, loudness, profiles, program, rtmp, wait_for  # noqa: E402

import stream  # noqa: E402
from stream import inputs  # noqa: E402

pytestmark = pytest.mark.skipif(not FFMPEG, reason="ffmpeg not found")


def small(source, *before):
    """A picture as 64x36 RGB bytes; source is bytes or a file."""
    raw = isinstance(source, bytes)
    out = subprocess.run([FFMPEG, "-loglevel", "error", *before, "-i", "pipe:0" if raw else str(source), "-frames:v", "1",
                          "-vf", "scale=64:36:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         input=source if raw else None, capture_output=True, timeout=30).stdout
    assert len(out) == 64 * 36 * 3
    return out


@pytest.fixture
def still(tmp_path):
    path = tmp_path / "still.png"
    subprocess.run([FFMPEG, "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=1280x720", "-frames:v", "1", str(path)], check=True)
    return dict(name="Still", sources=[dict(kind="picture", path=str(path))])


class Ear:
    """Stands in for Capture's listeners: a 440 Hz tone from the microphone, nothing from anything else."""
    made: list = []

    def __init__(self, src, device, pid, push):
        self.src, self.device, self.error, self.open = src, device, "", True
        Ear.made.append(self)
        threading.Thread(target=self.talk, args=(push,), daemon=True).start()

    def talk(self, push):
        tone = array.array("h", [v for i in range(4800) for v in [int(9000 * math.sin(i * 2 * math.pi * 440 / 48000))] * 2]).tobytes()
        began, n = time.monotonic(), 0
        while self.open:
            push(tone if self.src == "mic" else bytes(len(tone)))
            n += 1
            time.sleep(max(0, began + n * .1 - time.monotonic()))

    def close(self):
        self.open = False


@pytest.fixture
def live(tmp_path, monkeypatch, still):
    from scenes import compose
    _, a, store = build_actions(monkeypatch)
    Ear.made = []
    monkeypatch.setattr(inputs.audio, "WINDOWS", True)
    monkeypatch.setattr(inputs.audio, "Listener", Ear)
    monkeypatch.setattr(compose, "find", lambda _core, name: compose.clean_scene(still))
    rx = Listener(tmp_path, "view")
    a["imk_stream_target_set"](service="custom", enabled=True, server=rx.server)
    store["imk_stream_key_custom"] = rx.key
    yield a, rx
    stream.shutdown()
    rx.kill()


def test_the_preview_is_what_the_service_gets(live):
    a, rx = live
    before = a["imk_stream_preview"](scene="Still", preset="720p30")
    assert before["ok"] and before["running"] and not before["live"], before
    assert a["imk_stream_start"](preset="720p30")["ok"]
    assert wait_for(lambda: (a["imk_stream_status"]()["out_time_s"] or 0) > 4)
    during = a["imk_stream_preview"]()
    assert during["live"]
    a["imk_stream_stop"]()
    got = small(rx.finish(), "-ss", "2")
    for seen in (before, during):
        jpeg = base64.b64decode(seen["picture"].split(",", 1)[1])
        assert jpeg[:2] == b"\xff\xd8"
        shown = small(jpeg)
        assert sum(abs(x - y) for x, y in zip(shown, got)) / len(got) / 255 < .02


def test_the_microphone_changes_without_a_restart(live):
    a, rx = live
    assert a["imk_stream_audio"](mic="USB", muted=True)["mic"] == "USB"
    assert a["imk_stream_start"](preset="720p30", source=dict(kind="scene", name="Still"))["ok"]
    status = a["imk_stream_status"]
    now = lambda: status()["out_time_s"] or 0  # noqa: E731
    pid = stream.engine.LIVE.copy().pop().encoder.proc.pid
    assert wait_for(lambda: now() > 5)
    assert status()["muted"] is True and status()["mic"] == "USB"
    open_at = now()
    assert a["imk_stream_audio"](muted=False)["muted"] is False
    assert wait_for(lambda: now() > open_at + 5)
    loud = next(s for s in status()["program"]["sounds"] if s["id"] == "mic")["peak_db"]
    a["imk_stream_audio"](mic_gain_db=-20)
    assert wait_for(lambda: next(s for s in status()["program"]["sounds"] if s["id"] == "mic")["peak_db"] < loud - 15, 5)
    a["imk_stream_audio"](muted=True)
    assert [e.src for e in Ear.made] == ["mic"] and Ear.made[0].open  # the same listener all along
    assert stream.engine.LIVE.copy().pop().encoder.proc.pid == pid and status()["reconnects"] == 0
    a["imk_stream_audio"](mic=False)
    assert not Ear.made[0].open and status()["mic"] == ""
    a["imk_stream_stop"]()
    path = rx.finish()

    def part(start, seconds):
        cut = path.with_suffix(".%d.wav" % start)
        subprocess.run([FFMPEG, "-loglevel", "error", "-y", "-ss", str(start), "-t", str(seconds), "-i", str(path), "-vn", str(cut)], check=True)
        return loudness(cut, 0)
    assert part(1, 2) < -85  # muted: silent at the receiver
    assert part(open_at + 2, 2) > -30


def test_health_per_service(live):
    a, rx = live
    assert a["imk_stream_status"]() | {} and a["imk_stream_status"]()["services"] == []
    assert a["imk_stream_start"](preset="720p30", source=dict(kind="test"))["ok"]
    assert wait_for(lambda: a["imk_stream_status"]()["services"][0]["bitrate_kbps"] > 1000)
    st = a["imk_stream_status"]()
    row = st["services"][0]
    assert (row["name"], row["health"], row["reason"], row["dropped"]) == ("custom", "good", "", 0)
    assert st["upload_kbps"] == row["bitrate_kbps"]
    rx.kill()
    assert wait_for(lambda: a["imk_stream_status"]()["services"][0]["health"] == "bad")
    row = a["imk_stream_status"]()["services"][0]
    assert row["reason"] and rx.key not in repr(row)


def test_a_slow_upload_is_weak_then_bad():
    d = engine.Destination("kick", "rtmp://x/live", "k", profiles.settings("kick", "720p30"), str, print, lambda: False, 1, 1)
    d.state, frame = "live", b"\x17\x01\x00\x00\x00"
    for i in range(50):
        d.put(rtmp.VIDEO, i * 33, frame)
    assert d.info()["health"] == "weak" and "behind" in d.info()["reason"]
    for i in range(50, 150):
        d.put(rtmp.VIDEO, i * 33, frame)
    assert d.info()["health"] == "bad" and d.info()["dropped"]


def test_a_preview_nobody_looks_at_ends(live, monkeypatch):
    a, _ = live
    assert a["imk_stream_preview"](scene="Still", preset="720p30")["running"]
    show = program.current()
    assert show.running
    monkeypatch.setattr(stream, "UNSEEN", 1.0)
    assert wait_for(lambda: program.current() is None) and not show.running
    monkeypatch.setattr(stream, "UNSEEN", 15.0)
    assert a["imk_stream_preview"]() == dict(ok=True, running=False, live=False, picture="")
    assert a["imk_stream_preview"](scene="Still", preset="720p30")["running"]
    assert a["imk_stream_preview"](on=False)["running"] is False and program.current() is None
