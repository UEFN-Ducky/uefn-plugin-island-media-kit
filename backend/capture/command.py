"""ffmpeg command lines for screen, window, UEFN and Fortnite capture. Pure functions, no processes.

Screen capture prefers ``ddagrab`` (Desktop Duplication, GPU) and falls back to ``gdigrab``; a window
is captured by title with ``gdigrab`` (never PrintWindow). Audio is WASAPI when this ffmpeg lists it,
or a named DirectShow device; otherwise the recording is silent and says so.
"""
from __future__ import annotations
import math
import os
import re
import sys

from . import wayland

LINUX = sys.platform.startswith("linux")
MAC = sys.platform == "darwin"
# avfoundation's main display by name (indices move when a camera is plugged in)
MAC_SCREEN = "Capture screen 0"

TARGETS = {"screen": "", "uefn": "Unreal Editor for Fortnite", "fortnite": "Fortnite", "window": ""}
MAX_FPS = 60
MAX_SECONDS = 4 * 3600
SEGMENT_SECONDS = 5
ENCODE = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "23", "-pix_fmt", "yuv420p"]
EVEN = "scale=trunc(iw/2)*2:trunc(ih/2)*2"


def encode_args(encoder="libx264"):
    """Video encode args. The app's bundled ffmpeg has no libx264, so the session picks one that works."""
    if encoder == "libx264":
        return ENCODE
    if encoder == "h264_nvenc":
        return ["-c:v", encoder, "-preset", "p1", "-cq", "23", "-pix_fmt", "yuv420p"]
    return ["-c:v", encoder, "-b:v", "8M", "-pix_fmt", "yuv420p"]


def audio_input(audio, devices_text):
    """ffmpeg input args for the audio choice, or [] when none can be used."""
    audio = str(audio or "auto").strip()
    if audio in ("none", "off", ""):
        return []
    if audio.startswith("dshow:"):
        return ["-f", "dshow", "-i", "audio=" + audio[len("dshow:"):]]
    if re.search(r"\bwasapi\b", devices_text or ""):
        return ["-f", "wasapi", "-i", "default"]
    if LINUX and re.search(r"\bpulse\b", devices_text or ""):
        return ["-f", "pulse", "-i", "default"]  # PulseAudio or PipeWire's pulse server
    if MAC and audio.startswith("avfoundation:"):
        # ponytail: macOS has no system-audio loopback; only a named input (mic, BlackHole) records
        return ["-f", "avfoundation", "-i", ":" + audio[len("avfoundation:"):]]
    return []


def video_candidates(target, title, fps):
    """Video input arg lists in the order to try them."""
    if LINUX and wayland.is_wayland():
        # The portal's picker chooses: a screen, or for a window target a screen or a window.
        return [wayland.video_input(fps, wayland.MONITOR if target == "screen" else wayland.MONITOR | wayland.WINDOW)]
    if LINUX:
        # ponytail: x11grab records the whole X display (UEFN under Proton is an X11 window, so it shows);
        # one window by title needs its X window id. Wayland needs the portal and PipeWire.
        return [["-f", "x11grab", "-framerate", str(fps), "-i", os.environ.get("DISPLAY") or ":0"]]
    if MAC:
        # ponytail: avfoundation records the main display; one window by title needs ScreenCaptureKit
        return [mac_screen_input(fps)]
    if target == "screen":
        return [["-f", "lavfi", "-i", "ddagrab=framerate=%d:output_idx=0,hwdownload,format=bgra" % fps],
                ["-f", "gdigrab", "-framerate", str(fps), "-i", "desktop"]]
    name = title or TARGETS.get(target, "")
    if not name:
        raise ValueError("Give the window title to record.")
    return [["-f", "gdigrab", "-framerate", str(fps), "-i", "title=" + name]]


def mac_screen_input(fps):
    return ["-f", "avfoundation", "-capture_cursor", "1", "-framerate", str(fps), "-i", MAC_SCREEN + ":none"]


def candidates(target, title, fps, audio_args):
    """Full input sets, best first; the last one drops audio so a missing device never blocks recording."""
    out = [(video + audio_args, bool(audio_args)) for video in video_candidates(target, title, fps)]
    if audio_args:
        out += [(video, False) for video in video_candidates(target, title, fps)]
    return out


def record_command(ffmpeg, inputs, has_audio, out, max_seconds, encoder="libx264"):
    cmd = [str(ffmpeg), "-hide_banner", "-y", *inputs, "-vf", EVEN, *encode_args(encoder)]
    if has_audio:
        cmd += ["-c:a", "aac", "-b:a", "160k"]
    return cmd + ["-t", str(max_seconds), "-movflags", "+frag_keyframe+empty_moov+default_base_moof", str(out)]


def replay_command(ffmpeg, inputs, has_audio, pattern, seconds, encoder="libx264"):
    """Ring of MPEG-TS segments: ``seconds`` of history plus the one being written."""
    keep = int(math.ceil(seconds / SEGMENT_SECONDS)) + 2
    cmd = [str(ffmpeg), "-hide_banner", "-y", *inputs, "-vf", EVEN, *encode_args(encoder), "-g", "30"]
    if has_audio:
        cmd += ["-c:a", "aac", "-b:a", "160k"]
    return cmd + ["-f", "segment", "-segment_format", "mpegts", "-segment_time", str(SEGMENT_SECONDS),
                  "-segment_wrap", str(keep), "-reset_timestamps", "1", str(pattern)]


def pick_segments(rows, seconds):
    """rows: (path, mtime). The newest segments covering ``seconds``; the live one is partial, so one extra."""
    ordered = [p for p, _ in sorted(rows, key=lambda r: r[1])]
    need = int(math.ceil(seconds / SEGMENT_SECONDS)) + 1
    return ordered[-need:]


def concat_list(paths):
    return "".join("file '%s'\n" % str(p).replace("\\", "/").replace("'", "'\\''") for p in paths)
