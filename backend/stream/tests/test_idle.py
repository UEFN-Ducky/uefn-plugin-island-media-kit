"""After stop, cancel, an error or shutdown no ffmpeg child and no stream thread is left."""
import os
import sys
import threading
import time

import psutil
import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_stream import FFMPEG, Listener, build_actions, free_port, start, wait_for  # noqa: E402

import stream  # noqa: E402
from stream import engine  # noqa: E402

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
    assert not engine.LIVE


def test_stop_while_live(tmp_path):
    rx = Listener(tmp_path, "stop")
    s = start([rx.url])
    try:
        assert wait_for(lambda: s.state == "live", 30)
        assert stream_children() and stream_threads()
        s.stop()
        assert s.state == "stopped" and not s.alive
        assert_idle()
    finally:
        rx.kill()


def test_cancel_during_reconnect_backoff():
    s = start([f"rtmp://127.0.0.1:{free_port()}/live/k"], max_backoff=30.0)
    assert wait_for(lambda: s.state == "reconnecting", 30), s.errors  # a refused connect takes ffmpeg ~10 s
    began = time.time()
    s.stop()
    assert time.time() - began < 3
    assert_idle()


def test_error_gives_up_and_leaves_nothing():
    s = start([f"rtmp://127.0.0.1:{free_port()}/live/k"], max_reconnects=0)
    assert wait_for(lambda: s.state == "failed", 30), s.errors
    assert_idle()


def test_ffmpeg_that_cannot_start():
    s = engine.Streamer(["no-such-ffmpeg-binary.exe", "-version"], ["t0"], scrub=lambda t: t).start()
    assert wait_for(lambda: s.state == "failed")
    assert_idle()


def test_shutdown_stops_every_stream(tmp_path, monkeypatch):
    a, b = Listener(tmp_path, "a"), Listener(tmp_path, "b")
    try:
        start([a.url])
        api, acts, store = build_actions(monkeypatch)
        server, key = b.url.rsplit("/", 1)
        acts["imk_stream_target_set"](service="custom", enabled=True, server=server)
        store["imk_stream_key_custom"] = key
        assert acts["imk_stream_start"](preset="720p30", source={"kind": "test"})["ok"]
        assert wait_for(lambda: len(stream_children()) == 2, 30)
        assert stream.shutdown() == 2
        assert_idle()
        assert acts["imk_stream_status"]()["state"] == "stopped"
        assert stream.shutdown() == 0
    finally:
        a.kill()
        b.kill()
