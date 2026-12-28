"""ffmpeg command lines for screen, window, UEFN and Fortnite capture. Pure functions, no processes.

Screen capture prefers ``ddagrab`` (Desktop Duplication, GPU) and falls back to ``gdigrab``. A window is
bound to its handle and process (windows.py) or refused: only target ``screen`` ever records the desktop.
On Windows the sound comes from audio.py; the inputs of both are opened by ``wayland.popen``.
"""
from __future__ import annotations
import math
import os
import re
import sys

from . import audio as sound, feed, wayland, windows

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
WALL_CLOCK = "setpts='if(eq(N,0),0*st(0,RTCTIME/(TB*1000000)-PTS)+PTS+ld(0),PTS+ld(0))'"


def encode_args(encoder="libx264"):
    """Video encode args. The app's bundled ffmpeg has no libx264, so the session picks one that works."""
    if encoder == "libx264":
        return ENCODE
    if encoder == "h264_nvenc":
        return ["-c:v", encoder, "-preset", "p1", "-cq", "23", "-pix_fmt", "yuv420p"]
    return ["-c:v", encoder, "-b:v", "8M", "-pix_fmt", "yuv420p"]


def audio_input(audio, devices_text):
    """ffmpeg input args for the audio choice, or [] when none can be used.

    On Windows the answer is a request that candidates() finishes once it knows the window.
    """
    audio = str(audio or "auto").strip()
    if audio in ("none", "off"):
        return []
    if LINUX:
        if not re.search(r"\bpulse\b", devices_text or ""):
            return []
        named = {"auto": "default", "desktop": "@DEFAULT_MONITOR@", "mic": "@DEFAULT_SOURCE@"}
        if audio not in named:
            raise ValueError(sound.NO_APP)
        return ["-f", "pulse", "-i", named[audio]]  # PulseAudio or PipeWire's pulse server
    if MAC:
        if audio.startswith("avfoundation:"):
            # ponytail: macOS has no system-audio loopback; only a named input (mic, BlackHole) records
            return ["-f", "avfoundation", "-i", ":" + audio[len("avfoundation:"):]]
        return []
    return [sound.WANTED, audio] if windows.WINDOWS else []


def video_candidates(target, title, fps, binding=None):
    """Video input arg lists in the order to try them. Raises ValueError when a window can't be isolated."""
    if LINUX and wayland.is_wayland():
        # The portal's picker chooses: a screen, or for a window target a window.
        return [wayland.video_input(fps, wayland.MONITOR if target == "screen" else wayland.WINDOW)]
    if target != "screen":
        return [feed.window_input(binding or windows.resolve(target, title), fps)]
    if LINUX:
        # ponytail: x11grab records the whole X display; one window alone needs Wayland's picker
        return [["-f", "x11grab", "-framerate", str(fps), "-i", os.environ.get("DISPLAY") or ":0"]]
    if MAC:
        # ponytail: avfoundation records the main display; one window alone needs ScreenCaptureKit
        return [mac_screen_input(fps)]
    # Both count in wall-clock time, which is what the sound is lined up with.
    return [["-f", "lavfi", "-i", "ddagrab=framerate=%d:output_idx=0,hwdownload,format=bgra,%s" % (fps, WALL_CLOCK)],
            ["-f", "gdigrab", "-framerate", str(fps), "-i", "desktop"]]


def mac_screen_input(fps):
    return ["-f", "avfoundation", "-capture_cursor", "1", "-framerate", str(fps), "-i", MAC_SCREEN + ":none"]


def candidates(target, title, fps, audio_args):
    """Full input sets, best first; the last one drops audio so a missing device never blocks recording."""
    binding = None
    if target != "screen" and not (LINUX and wayland.is_wayland()):
        binding = windows.resolve(target, title)  # once, so every try is the same window
    videos = video_candidates(target, title, fps, binding)
    if audio_args and audio_args[0] == sound.WANTED:
        tracks = sound.tracks(audio_args[1], target, bool(binding and binding.game))
        audio_args = sound.input_args(tracks, binding.id if binding else "", None if binding else 0)
    out = [(video + audio_args, bool(audio_args)) for video in videos]
    if audio_args:
        out += [(video, False) for video in videos]
    return out


def record_command(ffmpeg, inputs, has_audio, out, max_seconds, encoder="libx264"):
    cmd = [str(ffmpeg), "-hide_banner", "-y", *inputs, *sound.track_args(inputs), "-vf", EVEN, *encode_args(encoder)]
    if has_audio:
        cmd += ["-c:a", "aac", "-b:a", "160k"]
    return cmd + ["-t", str(max_seconds), "-movflags", "+frag_keyframe+empty_moov+default_base_moof", str(out)]


def replay_command(ffmpeg, inputs, has_audio, pattern, seconds, encoder="libx264"):
    """Ring of MPEG-TS segments: ``seconds`` of history plus the one being written."""
    keep = int(math.ceil(seconds / SEGMENT_SECONDS)) + 2
    cmd = [str(ffmpeg), "-hide_banner", "-y", *inputs, *sound.track_args(inputs), "-vf", EVEN, *encode_args(encoder),
           "-g", "30"]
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
