"""Streaming against local ffmpeg RTMP listeners. Run: py -3 -m pytest backend/stream/tests -q"""
import os
import shutil
import socket
import subprocess
import sys
import time

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from stream import engine  # noqa: E402

try:
    FFMPEG = engine.find_ffmpeg()
except RuntimeError:
    FFMPEG = None
pytestmark = pytest.mark.skipif(not FFMPEG, reason="ffmpeg not found")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Listener:
    """One local RTMP server (ffmpeg -listen 1) that writes what it receives to a file."""

    def __init__(self, tmp_path, name, port=None):
        self.port = port or free_port()
        self.url = f"rtmp://127.0.0.1:{self.port}/live/secretkey-{name}"
        self.out = tmp_path / f"{name}-{time.time_ns()}.flv"
        self.proc = subprocess.Popen([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-listen", "1",
                                      "-i", self.url, "-c", "copy", "-f", "flv", str(self.out)],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.0)

    def size(self):
        return self.out.stat().st_size if self.out.exists() else 0

    def kill(self):
        self.proc.kill()
        self.proc.wait(5)


def wait_for(cond, timeout=20.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.25)
    return False


def start(urls, preset="720p30", overlay=None, **kw):
    cmd = engine.build_command(FFMPEG, urls, preset=preset, source={"kind": "test"}, overlay=overlay,
                               encoder=engine.pick_encoder(FFMPEG))
    return engine.Streamer(cmd, [f"t{i}" for i in range(len(urls))], scrub=lambda s: s, **kw).start()


def test_presets_and_command():
    assert set(engine.PRESETS) == {"720p30", "1080p30", "1080p60"}
    cmd = engine.build_command("ffmpeg", ["rtmp://a/b/k1", "rtmps://c/d/k2"], preset="1080p60", source={"kind": "test"})
    assert cmd[cmd.index("-g") + 1] == "120" and "9000k" in cmd
    assert cmd[-1] == "[f=flv:onfail=ignore]rtmp://a/b/k1|[f=flv:onfail=ignore]rtmps://c/d/k2"
    with pytest.raises(ValueError):
        engine.build_command("ffmpeg", ["rtmp://a/b/k"], preset="4k")
    with pytest.raises(ValueError):
        engine.build_command("ffmpeg", [], source={"kind": "test"})


def test_stats_from_progress_block():
    s = engine.Streamer(["x"], ["youtube", "twitch"], scrub=lambda t: t, target_kbps=6160)
    s.state = "live"
    s.progress = dict(frame="900", fps="30.01", bitrate="N/A", total_size="N/A", out_time_us="30000000",
                      drop_frames="2", dup_frames="0", speed="1.01x", progress="continue")
    st = s.stats()
    assert (st["health"], st["fps"], st["frames"], st["bitrate_kbps"], st["out_time_s"], st["dropped_frames"],
            st["speed"]) == ("good", 30.01, 900, 6160, 30.0, 2, 1.01)
    s.progress["speed"] = "0.7x"
    assert s.stats()["health"] == "slow"
    s.dropped = {1: 0.0}
    st = s.stats()
    assert st["health"] == "degraded" and [t["state"] for t in st["targets"]] == ["live", "dropped"]
    s.state = "reconnecting"
    assert s.stats()["health"] == "reconnecting"


@pytest.mark.parametrize("preset", sorted(engine.PRESETS))
def test_rtmp_out_reaches_listener(tmp_path, preset):
    rx = Listener(tmp_path, "one")
    s = start([rx.url], preset=preset)
    try:
        assert wait_for(lambda: s.stats()["state"] == "live" and rx.size() > 50_000), (s.stats(), s.errors, rx.size())
        st = s.stats()
        assert st["fps"] and st["frames"] > 0 and st["out_time_s"] and st["targets"][0]["state"] == "live"
    finally:
        s.stop()
        rx.kill()
    assert s.stats()["state"] == "stopped"


def test_multistream_one_drop_keeps_the_rest_and_rejoins(tmp_path):
    a, b = Listener(tmp_path, "a"), Listener(tmp_path, "b")
    s = start([a.url, b.url], rejoin_after=4.0, max_backoff=1.0)
    try:
        assert wait_for(lambda: a.size() > 20_000 and b.size() > 20_000), s.errors
        a.kill()
        assert wait_for(lambda: s.stats()["targets"][0]["state"] == "dropped"), s.errors
        grown = b.size()
        assert wait_for(lambda: b.size() > grown + 20_000, 3)  # b keeps receiving, same ffmpeg
        assert s.reconnects == 0 and s.stats()["targets"][1]["state"] == "live"
        a2 = Listener(tmp_path, "a", port=a.port)
        try:
            assert wait_for(lambda: a2.size() > 20_000, 30), s.errors  # rejoined after rejoin_after
            # b's one-shot `-listen 1` server ends with its session, so only a is checked here.
            assert s.reconnects == 1 and s.stats()["targets"][0]["state"] == "live"
        finally:
            a2.kill()
    finally:
        s.stop()
        b.kill()


def pixel(path, x, y):
    out = subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-ss", "1", "-i", str(path),
                          "-vf", f"crop=2:2:{x}:{y}", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, timeout=30)
    assert len(out.stdout) >= 3, (path.stat().st_size, out.stderr[-500:])
    return tuple(out.stdout[:3])


def test_motion_scene_overlay_keeps_alpha(tmp_path):
    # A rendered motion scene stand-in: left 200x200 opaque red, right half fully transparent (VP9 alpha).
    scene = tmp_path / "scene.webm"
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    "color=c=red:size=200x200:rate=30,format=yuva420p,pad=400:200:0:0:color=black@0",
                    "-t", "2", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-auto-alt-ref", "0", str(scene)],
                   check=True, timeout=60)
    rx = Listener(tmp_path, "ov")
    s = start([rx.url], overlay={"path": str(scene), "x": 0, "y": 0})
    try:
        assert wait_for(lambda: (s.stats()["out_time_s"] or 0) > 2.5, 30), s.errors
    finally:
        s.stop()
        rx.kill()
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
    import types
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
    actions = stream.build(api, types.SimpleNamespace(data=FakeData()))
    return api, actions, store


def test_actions_go_live_and_keep_keys_out_of_logs(tmp_path, monkeypatch):
    api, a, store = build_actions(monkeypatch)
    rx = Listener(tmp_path, "act")
    server, key = rx.url.rsplit("/", 1)
    assert a["imk_stream_start"](preset="720p30", source={"kind": "test"})["code"] == "no_targets"
    assert a["imk_stream_target_set"](service="custom", enabled=True, server=server)["ok"]
    store["imk_stream_key_custom"] = key  # what Settings' secret field saves
    assert a["imk_stream_targets"]()["targets"][3]["has_key"] and not api.rpcs
    out = a["imk_stream_start"](preset="720p30", source={"kind": "test"})
    try:
        assert out["ok"] and out["targets"] == ["custom"], out
        assert a["imk_stream_start"](preset="720p30", source={"kind": "test"})["code"] == "already_live"
        assert wait_for(lambda: a["imk_stream_status"]()["state"] == "live" and rx.size() > 20_000)
        rx.kill()  # the drop puts the ingest URL into ffmpeg's errors
        assert wait_for(lambda: a["imk_stream_status"]()["reconnects"] >= 1)
        status = a["imk_stream_status"]()
    finally:
        a["imk_stream_stop"]()
    everything = repr(status) + repr(api.logs) + repr(a["imk_stream_targets"]())
    assert key not in everything, everything
    assert a["imk_stream_status"]()["state"] == "stopped"


def test_auto_reconnect_after_listener_drops(tmp_path):
    rx = Listener(tmp_path, "re")
    s = start([rx.url], max_backoff=1.0)
    try:
        assert wait_for(lambda: rx.size() > 20_000)
        rx.kill()
        assert wait_for(lambda: s.reconnects >= 1), s.errors
        rx2 = Listener(tmp_path, "re", port=rx.port)
        try:
            assert wait_for(lambda: rx2.size() > 20_000, 40), s.errors
            assert s.stats()["state"] == "live"
        finally:
            rx2.kill()
    finally:
        s.stop()
