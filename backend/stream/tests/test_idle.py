"""After stop, cancel, an error or shutdown no ffmpeg child and no stream thread is left."""
import os
import sys
import threading
import time
import types

import psutil
import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_stream import FFMPEG, Listener, build_actions, free_port, start, wait_for  # noqa: E402

import stream  # noqa: E402
from stream import engine, program  # noqa: E402

pytestmark = pytest.mark.skipif(not FFMPEG, reason="ffmpeg not found")


def stream_children():
    """Our ffmpeg children, not counting the local RTMP listeners (-listen)."""
    out = []
    for p in psutil.Process().children(recursive=True):
        try:
            if "ffmpeg" in p.name().lower() and "-listen" not in p.cmdline():
                out.append(p)
        except psutil.NoSuchProcess:
            pass
    return out


def stream_threads():
    return [t for t in threading.enumerate() if t.name.startswith("imk-stream")]


def assert_idle():
    assert wait_for(lambda: not stream_children() and not stream_threads(), 5), (stream_children(), stream_threads())
    assert not engine.LIVE and not program.RUNNING


def nobody():
    return types.SimpleNamespace(server=f"rtmp://127.0.0.1:{free_port()}/live", key="secretkey")


def test_stop_while_live(tmp_path):
    rx = Listener(tmp_path, "stop")
    s = start([rx])
    try:
        assert wait_for(lambda: s.state == "live", 30)
        assert stream_children() and stream_threads()
        s.stop()
        assert s.state == "stopped" and not s.alive
        assert_idle()
    finally:
        rx.kill()


def test_cancel_during_reconnect_backoff():
    s = start([nobody()], max_backoff=30.0)
    assert wait_for(lambda: s.state == "reconnecting", 30), s.errors
    began = time.time()
    s.stop()
    assert time.time() - began < 3
    assert_idle()


def test_error_gives_up_and_leaves_nothing():
    s = start([nobody()], max_reconnects=0)
    assert wait_for(lambda: s.state == "failed", 30), s.errors
    assert_idle()


def test_ffmpeg_that_cannot_start(monkeypatch):
    monkeypatch.setattr(engine, "encoder_command", lambda *a: ["no-such-ffmpeg-binary.exe"])
    s = start([nobody()])
    assert wait_for(lambda: s.state == "failed")
    assert_idle()


def test_scene_that_cannot_start_leaves_nothing():
    with pytest.raises(RuntimeError):
        start([nobody()], source={"kind": "file", "path": "no-such-file.mp4"})
    assert_idle()


def test_shutdown_stops_every_stream(tmp_path, monkeypatch):
    a, b = Listener(tmp_path, "a"), Listener(tmp_path, "b")
    try:
        start([a])
        api, acts, store = build_actions(monkeypatch)
        acts["imk_stream_target_set"](service="custom", enabled=True, server=b.server)
        store["imk_stream_key_custom"] = b.key
        assert acts["imk_stream_start"](preset="720p30", source={"kind": "test"})["ok"]
        assert wait_for(lambda: len(stream_children()) == 4, 30)  # a scene and an encoder each
        assert stream.shutdown() == 2
        assert_idle()
        assert acts["imk_stream_status"]()["state"] == "stopped"
        assert stream.shutdown() == 0
    finally:
        a.kill()
        b.kill()
