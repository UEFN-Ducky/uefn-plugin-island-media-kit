"""macOS capture/stream inputs (avfoundation), paths and the Edge/Chrome canvas runtime. No ffmpeg needed."""
import os
import sys
from pathlib import Path

import pytest

sys.path[:0] = [os.path.abspath(os.path.join(os.path.dirname(__file__), *up)) for up in (("..", ".."), ("..", "..", ".."))]
from capture import command, session  # noqa: E402
from backend.edit import export_canvas  # noqa: E402
from stream import engine  # noqa: E402


def test_mac_records_the_main_display_with_avfoundation(monkeypatch):
    monkeypatch.setattr(command, "MAC", True)
    monkeypatch.setattr(command, "LINUX", False)
    monkeypatch.setattr(command.windows, "WINDOWS", False)
    want = ["-f", "avfoundation", "-capture_cursor", "1", "-framerate", "30", "-i", "Capture screen 0:none"]
    assert command.video_candidates("screen", "", 30) == [want]
    with pytest.raises(ValueError):  # one window can't be captured there, and the screen never stands in for it
        command.video_candidates("uefn", "", 30)
    assert command.audio_input("auto", "avfoundation only") == []
    assert command.audio_input("avfoundation:BlackHole 2ch", "") == ["-f", "avfoundation", "-i", ":BlackHole 2ch"]


def test_mac_stream_screen_source_and_encoder_order(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    args = engine.source_args({"kind": "screen"}, 30)
    assert args[:2] == ["-f", "avfoundation"] and "anullsrc=channel_layout=stereo:sample_rate=48000" in args
    assert engine.ENCODERS[0] == "h264_videotoolbox"


def test_mac_recordings_live_in_application_support(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    assert session.root() == Path.home() / "Library" / "Application Support" / "UEFN-Ducky" / "imk-recordings"


def test_mac_canvas_runtime_finds_the_chrome_bundle(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    for name in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        monkeypatch.delenv(name, raising=False)
    exe = tmp_path / "Applications" / "Google Chrome.app" / "Contents" / "MacOS" / "Google Chrome"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    real_is_file = Path.is_file
    # the PC's own Edge must not win: only paths under the fake home count
    monkeypatch.setattr(Path, "is_file", lambda p: str(p).startswith(str(tmp_path)) and real_is_file(p))
    assert export_canvas.edge_runtime() == exe
