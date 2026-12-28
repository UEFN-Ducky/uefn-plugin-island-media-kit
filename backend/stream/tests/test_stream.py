"""Streaming against local RTMP receivers. Run: py -3 -m pytest backend/stream/tests -q"""
import math
import os
import re
import socket
import struct
import subprocess
import sys
import threading
import time
import types

import psutil
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from stream import engine, hotkey, profiles, program, rtmp  # noqa: E402

# Tests never take the real key from the person at this PC: Ctrl+Alt+Shift+F24 stands in for it.
hotkey.MODS, hotkey.VK = 0x0001 | 0x0002 | 0x0004, 0x87

try:
    FFMPEG = engine.find_ffmpeg()
except RuntimeError:
    FFMPEG = None
pytestmark = pytest.mark.skipif(not FFMPEG, reason="ffmpeg not found")
RATE = program.RATE


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Listener:
    """One local RTMP server (ffmpeg -listen 1) that writes what it receives to a file."""

    def __init__(self, tmp_path, name, port=None):
        self.port = port or free_port()
        self.server, self.key = f"rtmp://127.0.0.1:{self.port}/live", f"secretkey-{name}"
        self.out = tmp_path / f"{name}-{time.time_ns()}.flv"
        self.proc = subprocess.Popen([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-listen", "1",
                                      "-i", f"{self.server}/{self.key}", "-c", "copy", "-flush_packets", "1",
                                      "-f", "flv", str(self.out)],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.0)

    def size(self):
        return self.out.stat().st_size if self.out.exists() else 0

    def kill(self):
        self.proc.kill()
        self.proc.wait(5)

    def finish(self):
        """After the stream ended: the server closes its file by itself."""
        try:
            self.proc.wait(8)
        except subprocess.TimeoutExpired:
            self.kill()
        return self.out


class Refuser:
    """A service that answers publish with ``code``, or hangs up when ``code`` is empty."""

    def __init__(self, code="NetStream.Publish.BadName"):
        self.code, self.tries = code, 0
        self.door = socket.create_server(("127.0.0.1", 0))
        self.server, self.key = "rtmp://127.0.0.1:%d/live" % self.door.getsockname()[1], "secretkey-wrong"
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while True:
            try:
                sock = self.door.accept()[0]
            except OSError:
                return
            self.tries += 1
            c = rtmp.Connection(self.server, "")
            c.sock, c.chunk_in = sock, rtmp.CHUNK
            sock.setblocking(False)
            try:
                hello = c._need(1537)[1:]
                c._write(b"\x03" + bytes(1536) + hello)
                c._need(1536)
                while True:
                    got = c._next()
                    if got is None:
                        c._fill() or time.sleep(0.01)
                        continue
                    values = rtmp.amf_read(got[1]) if got[0] == 20 else [""]
                    if values[0] in ("connect", "createStream"):
                        c._message(20, rtmp.amf("_result", values[1], None, 1.0))
                    elif values[0] == "publish":
                        if self.code:
                            c._message(20, rtmp.amf("onStatus", 0, None, dict(
                                level="error", code=self.code, description="Unknown stream key " + values[3])))
                        break
            except (OSError, struct.error):
                pass
            time.sleep(0.1)
            c.close()

    def kill(self):
        self.door.close()


def wait_for(cond, timeout=20.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.1)
    return False


def start(receivers, preset="720p30", source=None, overlay=None, share="auto", names=("youtube", "twitch", "kick"), **kw):
    p = profiles.PRESETS[preset]
    show = program.Program(FFMPEG, p["width"], p["height"], p["fps"]).start()
    spec = engine.simple_scene(source or {"kind": "test"}, p["width"], p["height"], p["fps"], overlay)
    try:
        show.switch(spec)
    except RuntimeError:
        show.stop()
        raise
    targets = [dict(name=n, server=r.server, key=r.key) for n, r in zip(names, receivers)]
    keys = [r.key for r in receivers]
    return engine.Streamer(show, targets, profiles.plan([t["name"] for t in targets], preset, share), FFMPEG,
                           engine.pick_encoder(FFMPEG), scrub=lambda s: re.sub("|".join(keys), "[key]", s), **kw).start()


def target(s, i):
    return s.stats()["targets"][i]


def ffprobe_text(path):
    return subprocess.run([FFMPEG, "-hide_banner", "-i", str(path)], capture_output=True, text=True, errors="replace").stderr


def loudness(path, seek=1.0):
    out = subprocess.run([FFMPEG, "-hide_banner", "-ss", str(seek), "-i", str(path), "-vn", "-af", "volumedetect",
                          "-f", "null", "-"], capture_output=True, text=True, errors="replace").stderr
    return float(re.search(r"mean_volume: ([-\d.]+) dB", out)[1])


def pixel(path, x, y, seek=1):
    out = subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-ss", str(seek), "-i", str(path),
                          "-vf", f"crop=2:2:{x}:{y}", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, timeout=30)
    assert len(out.stdout) >= 3, (path.stat().st_size, out.stderr[-500:])
    return tuple(out.stdout[:3])


@pytest.mark.parametrize("preset", sorted(engine.PRESETS))
def test_rtmp_out_reaches_the_receiver_with_picture_and_sound(tmp_path, preset):
    rx = Listener(tmp_path, "one")
    s = start([rx], preset=preset, names=("kick",))
    try:
        assert wait_for(lambda: s.state == "live" and (s.stats()["out_time_s"] or 0) > 6, 30), (s.stats(), s.errors)
        st = s.stats()
        assert st["fps"] and st["frames"] > 0 and target(s, 0)["state"] == "live"
        assert st["skipped_frames"] < (st["frames"] or 0) / 4, st  # a busy test PC may skip a few
        assert st["bitrate_kbps"] <= profiles.settings("kick", preset)["video_kbps"] * 1.3
    finally:
        s.stop()
        rx.finish()
    assert s.stats()["state"] == "stopped"
    text = ffprobe_text(rx.out)
    p = engine.PRESETS[preset]
    assert f"{p['width']}x{p['height']}" in text and "Audio: aac" in text and f"{p['fps']} fps" in text, text
    assert loudness(rx.out) > -40


def test_key_is_never_on_a_command_line(tmp_path):
    rx = Listener(tmp_path, "hidden")
    s = start([rx])
    try:
        assert wait_for(lambda: s.state == "live"), s.errors
        for child in psutil.Process().children(recursive=True):
            if child.pid != rx.proc.pid:
                assert rx.key not in " ".join(child.cmdline())
    finally:
        s.stop()
        rx.kill()


def test_one_drop_leaves_the_rest_alone_and_comes_back(tmp_path):
    a, b = Listener(tmp_path, "a"), Listener(tmp_path, "b")
    s = start([a, b], max_backoff=1.0)
    try:
        assert wait_for(lambda: a.size() > 20_000 and b.size() > 20_000), s.errors
        pid = s.encoder.proc.pid
        a.kill()
        assert wait_for(lambda: target(s, 0)["state"] == "reconnecting"), s.errors
        grown = b.size()
        assert wait_for(lambda: b.size() > grown + 100_000, 5) and target(s, 1)["state"] == "live"
        assert s.stats()["health"] == "degraded" and s.state == "live"
        a2 = Listener(tmp_path, "a", port=a.port)
        try:
            assert wait_for(lambda: a2.size() > 20_000 and target(s, 0)["state"] == "live", 30), s.errors
            assert target(s, 1)["reconnects"] == 0 and target(s, 1)["dropped"] == 0
            assert s.encoder.proc.pid == pid  # nothing was restarted for it
        finally:
            a2.kill()
    finally:
        s.stop()
        b.finish()
    assert "1280x720" in ffprobe_text(b.out)


def test_separate_encodes_reach_their_own_service(tmp_path):
    a, b = Listener(tmp_path, "a"), Listener(tmp_path, "b")
    s = start([a, b], preset="1080p60")  # YouTube 9,000 and Twitch 6,000
    try:
        assert wait_for(lambda: (s.stats()["out_time_s"] or 0) > 8, 40), s.errors
        assert s.stats()["encodes"] == 2
        rates = [target(s, i)["bitrate_kbps"] for i in (0, 1)]
        assert 6500 < rates[0] < 11000 and 4000 < rates[1] < 7600, rates
    finally:
        s.stop()
        a.kill()
        b.kill()


@pytest.mark.parametrize("code, tries", [("NetStream.Publish.BadName", 1), ("", 3)])
def test_wrong_key_is_not_tried_forever(tmp_path, code, tries):
    good, bad = Listener(tmp_path, "good"), Refuser(code)
    s = start([good, bad], max_backoff=0.2)
    try:
        assert wait_for(lambda: target(s, 1)["state"] == "failed"), s.stats()
        assert bad.tries == tries
        assert wait_for(lambda: good.size() > 20_000) and target(s, 0)["state"] == "live"
        time.sleep(1)
        assert bad.tries == tries and bad.key not in repr(s.stats()) + repr(s.errors)
        assert "key" in target(s, 1)["error"].lower()
    finally:
        s.stop()
        good.kill()
        bad.kill()


def test_nothing_is_called_live_before_the_service_said_so():
    s = start([types.SimpleNamespace(server=f"rtmp://127.0.0.1:{free_port()}/live", key="secretkey-x")], max_backoff=1.0)
    try:
        assert not s.wait_connected(5) and s.state == "reconnecting"
    finally:
        s.stop()


def test_a_slow_service_drops_pictures_and_never_blocks():
    d = engine.Destination("kick", "rtmp://x/live", "k", profiles.settings("kick", "720p30"), str, print, lambda: False, 1, 1)
    d.state = "live"
    key, other = b"\x17\x01\x00\x00\x00", b"\x27\x01\x00\x00\x00"
    d.put(rtmp.VIDEO, 0, other)
    assert not d.box  # starts at a keyframe
    for i in range(200):  # nobody sends: 6.6 s pile up
        d.put(rtmp.VIDEO, i * 33, key if i % 60 == 0 else other)
    assert d.dropped > 100 and d.box[-1][1] - d.box[0][1] < 4100 and d.box[0][2] == key


def test_privacy_stop_hides_picture_and_sound_and_holds_new_connections(tmp_path):
    rx, gone = Listener(tmp_path, "p"), types.SimpleNamespace(server=f"rtmp://127.0.0.1:{free_port()}/live", key="kkkk")
    s = start([rx, gone], max_backoff=0.5)
    try:
        assert wait_for(lambda: (s.stats()["out_time_s"] or 0) > 3 and target(s, 1)["reconnects"] >= 1, 30), s.errors
        s.show.hide("Hidden by you.")
        hidden_at = s.stats()["out_time_s"]
        assert wait_for(lambda: target(s, 1)["state"] == "held"), s.stats()
        assert s.state == "live" and s.show.last == s.show.slate
        tries = target(s, 1)["reconnects"]
        assert wait_for(lambda: s.stats()["out_time_s"] > hidden_at + 4)
        assert target(s, 1)["reconnects"] == tries
    finally:
        s.stop()
        rx.finish()
    late = hidden_at + 2
    assert max(pixel(rx.out, 640, 360, late)) - min(pixel(rx.out, 640, 360, late)) < 12
    assert loudness(rx.out, late) < -80


def test_encoder_that_dies_is_started_again_and_time_goes_on(tmp_path):
    rx = Listener(tmp_path, "enc")
    s = start([rx])
    try:
        assert wait_for(lambda: s.state == "live" and s.last_ts > 2000), s.errors
        s.encoder.proc.kill()
        before = s.last_ts
        assert wait_for(lambda: s.restarts == 1 and s.last_ts > before + 2000), s.errors
        assert target(s, 0)["state"] == "live" and target(s, 0)["reconnects"] == 0
    finally:
        s.stop()
        rx.kill()


def test_sound_inputs_are_mixed_with_levels(tmp_path):
    tone = tmp_path / "tone.wav"
    subprocess.run([FFMPEG, "-loglevel", "error", "-f", "lavfi", "-i", "sine=1000:d=3", str(tone)], check=True)
    show = program.Program(FFMPEG, 320, 180, 30).start()
    try:
        assert show.info()["master"]["peak_db"] < -90
        show.set_sounds([program.Input(FFMPEG, ["-re", "-stream_loop", "-1", "-i", str(tone)], id="mic", mic=True)])
        level = lambda: show.info()["sounds"][0]["peak_db"]  # noqa: E731
        assert wait_for(lambda: level() > -30, 10), show.info()
        loud = level()
        show.set_level("mic", gain_db=-20)
        assert wait_for(lambda: abs(level() - (loud - 20)) < 2.5, 5), show.info()
        show.set_level("mic", mute=True)
        assert wait_for(lambda: show.info()["master"]["peak_db"] < -60, 5)
    finally:
        show.stop()


def film(seconds, change, delay_ms=0):
    """A FilmSound played in made-up time: the tone's samples and, per tick, how far it is from its picture in ms.
    ``change(sound, tick)`` returns how late (s) that tick's frame comes."""
    import numpy as np
    sound = program.FilmSound(30, id="scene", delay_ms=delay_ms)
    tone = (np.sin(np.arange(RATE * (seconds + 1)) * 2 * np.pi * 200 / RATE) * 10000).astype("<i2")
    pcm, out, off = np.repeat(tone, 2).tobytes(), [], []
    for tick in range(seconds * 30):
        at = 100 + tick / 30
        sound.frame(tick, at + change(sound, tick))
        sound.feed(pcm[tick * 6400:(tick + 1) * 6400] if tick else pcm[:RATE])  # a quarter second ahead
        if tick:
            sound.feed(b"")
        got = sound.take(1600, at)
        out.append(np.zeros(1600) if got is None else got[::2])
        off.append((at - sound.origin - 1 / 30 - .01 - sound.delay_ms / 1000 - (sound.place - 1600) / RATE) * 1000)
    return np.concatenate(out), off


def test_a_scene_sound_slides_to_its_picture_without_a_jump():
    import numpy as np
    step = 10000 * 2 * math.pi * 200 / RATE * 1.05  # the steepest the tone itself gets
    out, off = film(20, lambda _s, tick: 0 if tick < 90 else .06)  # the picture falls 60 ms behind for good
    assert max(abs(o) for o in off[155:165]) > 30 and max(abs(o) for o in off[-60:]) < 10.5
    assert np.abs(np.diff(out[RATE:])).max() < step
    out, off = film(12, lambda _s, tick: 0 if tick < 90 else .5)  # half a second: faded over, no click
    assert max(abs(o) for o in off[-60:]) < 10.5 and np.abs(np.diff(out[RATE:])).max() < step * 1.3
    out, off = film(8, lambda _s, tick: .4 if tick % 10 else 0)  # late frames alone change nothing
    assert max(abs(o) for o in off[30:]) < 1


def test_a_scene_sounds_own_delay_adds_to_that():
    def later(sound, tick):
        if tick == 60:
            sound.set("delay_ms", 1000)
        return 0
    import numpy as np
    out, off = film(8, later)
    start = lambda delay: np.nonzero(np.abs(film(3, lambda *_: 0, delay)[0]) > 500)[0][0] / RATE  # noqa: E731
    assert abs(off[-1]) < 1 and abs(start(500) - start(0) - .5) < .04


def test_clock_keeps_real_time():
    class Count:
        n = bytes_ = 0

        def put(self, frame, pcm):
            self.n += 1
            self.bytes_ += len(pcm)
    count, show = Count(), program.Program(FFMPEG, 320, 180, 60)
    show.sinks.append(count)
    show.start()
    began = time.monotonic()
    time.sleep(3)
    span, sent = time.monotonic() - began, count.n
    show.stop()
    assert abs(sent - span * 60) < 20 and count.bytes_ == count.n * 3200


def test_motion_scene_overlay_keeps_alpha(tmp_path):
    # A rendered motion scene stand-in: left 200x200 opaque red, right half fully transparent (VP9 alpha).
    scene = tmp_path / "scene.webm"
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    "color=c=red:size=200x200:rate=30,format=yuva420p,pad=400:200:0:0:color=black@0",
                    "-t", "2", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-auto-alt-ref", "0", str(scene)],
                   check=True, timeout=60)
    rx = Listener(tmp_path, "ov")
    s = start([rx], overlay={"path": str(scene), "x": 0, "y": 0})
    try:
        assert wait_for(lambda: (s.stats()["out_time_s"] or 0) > 4, 30), s.errors
    finally:
        s.stop()
        rx.finish()
    r, g, b = pixel(rx.out, 50, 50)
    assert r > 200 and g < 60 and b < 60, (r, g, b)  # the overlay is drawn
    assert pixel(rx.out, 300, 50) != pixel(rx.out, 50, 50) and sum(pixel(rx.out, 300, 50)) > 60  # alpha kept


class FakeData(dict):
    def put(self, k, v):
        self[k] = v


class FakeApi:
    def __init__(self):
        self.logs, self.rpcs = [], {}

    def log(self, msg):
        self.logs.append(msg)

    def register_panel_rpc(self, name, fn):
        self.rpcs[name] = fn


def build_actions(monkeypatch):
    import stream
    store = {}
    mod = types.ModuleType("backend.agent.secrets")
    mod.get_key_fresh = store.get
    mod.set_key = lambda k, v: store.__setitem__(k, v) if v else store.pop(k, None)
    for name in ("backend", "backend.agent"):
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    monkeypatch.setitem(sys.modules, "backend.agent.secrets", mod)
    monkeypatch.setenv("IMK_FFMPEG", FFMPEG)
    api = FakeApi()
    core = types.SimpleNamespace(data=FakeData())
    actions = stream.build(api, core)
    return api, dict(actions, **core.stream_extras), store


def test_actions_preview_go_live_and_keep_keys_out_of_logs(tmp_path, monkeypatch):
    api, a, store = build_actions(monkeypatch)
    rx = Listener(tmp_path, "act")
    assert a["imk_stream_start"](preset="720p30", source={"kind": "test"})["code"] == "no_targets"
    assert a["imk_stream_target_set"](service="custom", enabled=True, server=rx.server)["ok"]
    store["imk_stream_key_custom"] = rx.key  # what Settings' secret field saves
    assert a["imk_stream_targets"]()["targets"][3]["has_key"] and not api.rpcs
    assert a["imk_stream_start"](preset="720p30", source={"kind": "screen", "window": ""})["ok"] is False
    seen = a["imk_stream_preview"](preset="720p30", source={"kind": "test"})
    assert seen["running"] and seen["picture"].startswith("data:image/jpeg;base64,")
    show = program.current()
    out = a["imk_stream_start"](preset="720p30")  # keeps the previewed scene
    try:
        assert out["ok"] and out["live"] == ["custom"] and program.current() is show, out
        assert a["imk_stream_start"](preset="720p30", source={"kind": "test"})["code"] == "already_live"
        assert wait_for(lambda: rx.size() > 20_000)
        assert a["imk_stream_privacy"]()["program"]["privacy"]
        assert a["imk_stream_privacy"](on=False)["program"]["privacy"] == ""
        rx.kill()
        assert wait_for(lambda: a["imk_stream_status"]()["reconnects"] >= 1)
        status = a["imk_stream_status"]()
    finally:
        a["imk_stream_stop"]()
    everything = repr(status) + repr(api.logs) + repr(a["imk_stream_targets"]()) + repr(out)
    assert rx.key not in everything, everything
    assert a["imk_stream_status"]()["state"] == "stopped" and program.current() is None


def test_options_and_profiles(monkeypatch):
    _, a, _ = build_actions(monkeypatch)
    got = a["imk_stream_profiles"](preset="1080p60")
    assert {r["service"]: r["video_kbps"] for r in got["services"]}["kick"] == 8000 and len(got["encodes"]) == 3
    assert a["imk_stream_options"](share="common", max_kbps={"youtube": 5000})["ok"]
    got = a["imk_stream_profiles"](preset="1080p60")
    assert len(got["encodes"]) == 1 and got["services"][0]["video_kbps"] == 5000
    assert not a["imk_stream_options"](share="all")["ok"]
    assert not a["imk_stream_options"](audio=[{"kind": "desktop"}, {"kind": "app"}])["ok"]  # heard twice
    assert not a["imk_stream_profiles"](preset="4k")["ok"]


def test_a_sound_this_pc_lacks_says_so_and_the_rest_plays():
    from stream import inputs
    rows = inputs.clean_sounds([dict(kind="app", id="game"), dict(kind="mic", id="game", mute=True)])
    assert rows[0]["id"] != rows[1]["id"]
    show = program.Program(FFMPEG, 320, 180, 30).start()
    try:
        show.set_sounds(inputs.sounds(FFMPEG, rows[:1]))  # no window for the app's sound
        assert show.info()["sounds"][0]["error"] and show.running
    finally:
        show.stop()


def test_amf_round_trip():
    values = ["connect", 1.0, None, True, {"app": "live", "n": 2.5}]
    assert rtmp.amf_read(rtmp.amf(*values)) == values
    assert math.isclose(rtmp.amf_read(rtmp.amf(0.1))[0], 0.1)
