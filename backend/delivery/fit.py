"""A finished MP4 written again at another bitrate or frame rate, for a file that is over a size limit.

The export takes a chosen frame rate and bitrate itself; encoding twice costs time and quality, so this is
only for a file that is there already. It measures the copy and leaves the export as it is. Sound is copied untouched.
"""
from __future__ import annotations

import json
import subprocess
import threading
from collections import deque
from fractions import Fraction
from pathlib import Path

from ..render.runtime import _NO_WINDOW, h264_arguments, h264_order


def measure(ffprobe, path):
    """What the file really is, read back from its own packets."""
    run = subprocess.run([str(ffprobe), "-v", "error", "-count_packets", "-show_entries",
        "stream=codec_type,codec_name,width,height,avg_frame_rate,bit_rate,nb_read_packets,sample_rate,channels:format=duration,size", "-of", "json", str(path)],
        capture_output=True, text=True, timeout=300, creationflags=_NO_WINDOW)
    try:
        got = json.loads(run.stdout)
        stream, whole = next(s for s in got["streams"] if s["codec_type"] == "video"), got["format"]
        sound = next((s for s in got["streams"] if s["codec_type"] == "audio"), {})
        return dict(codec=stream["codec_name"], width=stream["width"], height=stream["height"],
            fps=float(Fraction(stream["avg_frame_rate"])), frames=int(stream["nb_read_packets"]),
            duration=float(whole["duration"]), size=int(whole["size"]), video_bitrate=int(stream.get("bit_rate") or 0),
            audio_codec=sound.get("codec_name") or "", audio_rate=int(sound.get("sample_rate") or 0), channels=int(sound.get("channels") or 0))
    except (ValueError, KeyError, StopIteration, TypeError, ZeroDivisionError):
        raise ValueError("The new file could not be read back.") from None


def write(pair, encoders, source, target, fps=0, bitrate=0, progress=None, stop=None):
    """Encode ``source`` to ``target`` with the first encoder that works here; returns the measured file."""
    ffmpeg, ffprobe = pair
    source, target = Path(source), Path(target)
    before = measure(ffprobe, source)
    if fps and fps > before["fps"] + .01:
        raise ValueError("The recording has %g frames a second; %g would only repeat pictures." % (round(before["fps"], 2), fps))
    if fps and abs(fps - before["fps"]) < .01:
        fps = 0
    part = target.with_name(target.name + ".part")
    problem = "No H.264 encoder is available."
    for name in h264_order(encoders, bitrate):
        if stop and stop.is_set():
            raise InterruptedError()
        argv = [str(ffmpeg), "-nostdin", "-hide_banner", "-v", "error", "-y", "-i", str(source), "-map", "0:v:0", "-map", "0:a:0?",
                *(["-vf", "fps=%s" % Fraction(fps).limit_denominator(1001)] if fps else []), *h264_arguments(name, bitrate=bitrate), "-c:a", "copy", "-movflags", "+faststart",
                "-progress", "pipe:1", "-nostats", "-f", "mp4", str(part)]
        tail = deque(maxlen=6)
        try:
            proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    text=True, encoding="utf-8", errors="replace", creationflags=_NO_WINDOW)
        except OSError:
            raise ValueError("Ducky's video tool could not start.") from None
        reader = threading.Thread(target=lambda p=proc, t=tail: t.extend(p.stderr), daemon=True)
        # A stopped encode ends at once, also while it prints nothing.
        done = threading.Event()

        def guard(p=proc, d=done):
            while not d.wait(.2):
                if stop and stop.is_set():
                    p.kill()
                    return
        watcher = threading.Thread(target=guard, daemon=True)
        reader.start()
        watcher.start()
        try:
            for line in proc.stdout:
                key, _, value = line.strip().partition("=")
                if key == "out_time_us" and value.isdigit() and progress:
                    progress(min(99, 100 * int(value) / 1e6 / max(.001, before["duration"])))
            proc.wait()
        finally:
            done.set()
            reader.join(timeout=2)
            watcher.join(timeout=2)
            proc.stdout.close()
            if not reader.is_alive():
                proc.stderr.close()
        try:
            if stop and stop.is_set():
                raise InterruptedError()
            if proc.returncode != 0:
                problem = "The video could not be written: " + ("".join(tail).strip()[-200:] or "the encoder gave no reason.")
                continue
            after = measure(ffprobe, part)
            wrong = [what for what, bad in (("size", (after["width"], after["height"]) != (before["width"], before["height"])),
                ("frame rate", abs(after["fps"] - (fps or before["fps"])) > .05),
                ("length", abs(after["duration"] - before["duration"]) > .25), ("codec", after["codec"] != "h264")) if bad]
            if wrong:
                problem = "The new file came out with a different " + " and ".join(wrong) + "."
                continue
            part.replace(target)
            return dict(after, encoder=name)
        finally:
            part.unlink(missing_ok=True)
    raise ValueError(problem)


def managed_tools():
    """Ducky's own FFmpeg pair and the H.264 encoders it offers here."""
    from ..render.runtime import _helper, runtime_status
    status = runtime_status()
    pair = _helper()[0]() if status.get("mp4_available") else None
    if not pair:
        raise ValueError("Ducky's video tool is not installed, so no file was written.")
    return pair, status["h264_encoders"]
