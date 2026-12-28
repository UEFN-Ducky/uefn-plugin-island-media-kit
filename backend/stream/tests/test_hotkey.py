"""The hide key, without pressing one: the message Windows would send is posted to its thread."""
import os
import sys
import time
import types

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_stream import (FFMPEG, Listener, build_actions, engine, free_port, hotkey, loudness, pixel, program, start,  # noqa: E402
                         wait_for)

import stream  # noqa: E402

pytestmark = pytest.mark.skipif(not FFMPEG, reason="ffmpeg not found")
windows = pytest.mark.skipif(not hotkey.WINDOWS, reason="Windows only")


def press(key):
    assert hotkey._user32().PostThreadMessageW(key.thread_id, hotkey.WM_HOTKEY, hotkey.ID, 0)


def key_is_free():
    user = hotkey._user32()
    if not user.RegisterHotKey(None, 7, hotkey.MODS, hotkey.VK):
        return False
    user.UnregisterHotKey(None, 7)
    return True


@windows
def test_the_key_hides_the_stream_and_is_free_after_it(tmp_path):
    rx = Listener(tmp_path, "key")
    s = start([rx])
    try:
        assert wait_for(lambda: (s.stats()["out_time_s"] or 0) > 3, 30), s.errors
        assert s.stats()["hide_key"] == dict(key="Ctrl+Shift+H", active=True, reason="") and not key_is_free()
        began = time.monotonic()
        press(s.hide_key)
        assert wait_for(lambda: s.show.last == s.show.slate, 5)
        assert time.monotonic() - began < .5
        hidden_at = s.stats()["out_time_s"]
        press(s.hide_key)  # only ever hides
        assert wait_for(lambda: s.stats()["out_time_s"] > hidden_at + 4)
        assert s.show.privacy == "Hidden by you." and s.state == "live"
    finally:
        s.stop()
        rx.finish()
    seen = pixel(rx.out, 640, 360, hidden_at + 2)
    assert max(seen) - min(seen) < 12 and loudness(rx.out, hidden_at + 2) < -80
    assert key_is_free() and s.stats()["hide_key"]["active"] is False


@windows
def test_the_key_is_free_after_a_failure_and_an_unload():
    nobody = types.SimpleNamespace(server=f"rtmp://127.0.0.1:{free_port()}/live", key="secretkey")
    s = start([nobody], max_reconnects=0)
    assert wait_for(lambda: s.state == "failed" and not s.alive, 30) and key_is_free()
    s = start([nobody])
    assert wait_for(lambda: s.hide_key.active)
    assert stream.shutdown() == 1 and key_is_free()


@windows
def test_a_taken_key_is_said_and_the_stream_goes_on(tmp_path):
    user = hotkey._user32()
    assert user.RegisterHotKey(None, 7, hotkey.MODS, hotkey.VK)
    rx = Listener(tmp_path, "taken")
    try:
        s = start([rx])
        try:
            assert wait_for(lambda: s.state == "live"), s.errors
            assert s.stats()["hide_key"] == dict(key="Ctrl+Shift+H", active=False, reason="Another program already uses Ctrl+Shift+H.")
        finally:
            s.stop()
            rx.kill()
        assert not key_is_free()  # still the other program's
    finally:
        user.UnregisterHotKey(None, 7)


def test_other_systems_say_so(monkeypatch):
    monkeypatch.setattr(hotkey, "WINDOWS", False)
    key = hotkey.HideKey(lambda: None).start()
    assert key.info()["active"] is False and "Windows" in key.info()["reason"]
    key.stop()


def test_no_stream_no_key(monkeypatch):
    _, a, _ = build_actions(monkeypatch)
    assert a["imk_stream_preview"](preset="720p30", source={"kind": "test"})["running"]
    try:
        assert a["imk_stream_status"]()["hide_key"]["active"] is False
        assert not hotkey.WINDOWS or key_is_free()
    finally:
        a["imk_stream_preview"](on=False)
    assert program.current() is None and not engine.LIVE
