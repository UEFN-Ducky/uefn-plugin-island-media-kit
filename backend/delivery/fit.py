"""A finished MP4 export written again at a chosen frame rate or bitrate.

The export itself always keeps the recording's rate at the best quality. This second pass makes the
copy a place asks for, measures it, and leaves the export as it is. Sound is copied untouched.
"""
from __future__ import annotations

import json
import subprocess
import threading
from collections import deque
from fractions import Fraction
from pathlib import Path

from ..render.runtime import _NO_WINDOW, h264_arguments

RATES = (0, 24, 25, 30, 50, 60)
BITRATES = (500_000, 100_000_000)


def check_choice(fps, bitrate):
    if isinstance(fps, bool) or fps not in RATES:
        raise ValueError("The frame rate is 24, 25, 30, 50 or 60, or 0 for the recording's own.")
    if isinstance(bitrate, bool) or not isinstance(bitrate, int) or bitrate and not BITRATES[0] <= bitrate <= BITRATES[1]:
        raise ValueError("The bitrate goes from 500000 to 100000000 bits a second, or 0 for the best quality.")
    return int(fps), bitrate


def arguments(name, bitrate):
    """Encoder arguments: the export's own quality, or an average bitrate with a ceiling."""
    if not bitrate:
        return h264_arguments(name)
    rate = ["-b:v", str(bitrate), "-maxrate", str(bitrate * 3 // 2), "-bufsize", str(bitrate * 2)]
    own = {"h264_nvenc": ["-preset", "p5", "-rc", "vbr", "-profile:v", "high", "-pix_fmt", "yuv420p"],
           "h264_qsv": ["-preset", "medium", "-pix_fmt", "nv12"],
           "h264_amf": ["-quality", "quality", "-rc", "vbr_peak", "-pix_fmt", "yuv420p"],
           "libx264": ["-preset", "medium", "-profile:v", "high", "-pix_fmt", "yuv420p"],
           "h264_mf": ["-hw_encoding", "0", "-rate_control", "pc_vbr", "-pix_fmt", "nv12"],
           "libopenh264": ["-profile:v", "high", "-pix_fmt", "yuv420p"]}
    if name not in own:
        raise ValueError("Unknown H.264 encoder.")
    return ["-c:v", name] + own[name] + rate


def measure(ffprobe, path):
    """What the file really is, read back from its own packets."""
    run = subprocess.run([str(ffprobe), "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
        "stream=codec_name,width,height,avg_frame_rate,bit_rate,nb_read_packets:format=duration,size", "-of", "json", str(path)],
        capture_output=True, text=True, timeout=300, creationflags=_NO_WINDOW)
    try:
        got = json.loads(run.stdout)
        stream, whole = got["streams"][0], got["format"]
        return dict(codec=stream["codec_name"], width=stream["width"], height=stream["height"],
            fps=float(Fraction(stream["avg_frame_rate"])), frames=int(stream["nb_read_packets"]),
            duration=float(whole["duration"]), size=int(whole["size"]), video_bitrate=int(stream.get("bit_rate") or 0))
    except (ValueError, KeyError, IndexError, TypeError, ZeroDivisionError):
        raise ValueError("The new file could not be read back.") from None


def write(pair, encoders, source, target, fps=0, bitrate=0, progress=None, stop=None):
    """Encode ``source`` to ``target`` with the first encoder that works here; returns the measured file."""
    ffmpeg, ffprobe = pair
    source, target = Path(source), Path(target)
    before = measure(ffprobe, source)
    if fps and fps > before["fps"] + .01:
        raise ValueError("The recording has %g frames a second; %d would only repeat pictures." % (round(before["fps"], 2), fps))
    if fps and abs(fps - before["fps"]) < .01:
        fps = 0
    part = target.with_name(target.name + ".part")
    problem = "No H.264 encoder is available."
    for name in encoders:
        if stop and stop.is_set():
            raise InterruptedError()
        argv = [str(ffmpeg), "-nostdin", "-hide_banner", "-v", "error", "-y", "-i", str(source), "-map", "0:v:0", "-map", "0:a:0?",
                *(["-vf", "fps=%d" % fps] if fps else []), *arguments(name, bitrate), "-c:a", "copy", "-movflags", "+faststart",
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
            if bitrate and after["video_bitrate"] > bitrate * 1.25:
                problem = "This encoder does not keep to the bitrate."
                continue
            part.replace(target)
            return dict(after, encoder=name)
        finally:
            part.unlink(missing_ok=True)
    raise ValueError(problem)


class Fits:
    """The second passes of this PC, one at a time. An id names its result, so asking twice makes one file."""

    def __init__(self, data, actions, tools):
        self.data, self.actions, self.tools = data, actions, tools
        self.jobs, self.lock, self.slot = {}, threading.Lock(), threading.Lock()

    def show(self, fit_id):
        with self.lock:
            job = self.jobs.get(fit_id)
            if job:
                return {k: v for k, v in job.items() if k != "stop"}
        path = (self.data.get("export.saved") or {}).get("fit." + fit_id)
        if path and Path(path).is_file():
            return dict(id=fit_id, status="succeeded", progress=100, path=path, size=Path(path).stat().st_size, error="")
        return None

    def start(self, job_id, fps, bitrate, filename):
        fps, bitrate = check_choice(fps, bitrate)
        if not (fps or bitrate):
            raise ValueError("Choose a frame rate or a bitrate; without one the export is already the file.")
        fit_id = "%s-%d-%d" % (job_id, fps, bitrate)
        known = self.show(fit_id)
        if known and known["status"] in ("queued", "running", "succeeded") and (known["status"] != "succeeded" or Path(known["path"]).is_file()):
            return known
        got = self.actions["imk_render_get"](job_id)
        if not got.get("ok"):
            raise ValueError(got.get("error") or "This export is not known.")
        job = got["item"]
        if job["kind"] != "mp4" or job["status"] != "succeeded" or not job.get("outputs"):
            raise ValueError("Only a finished MP4 export can be written at another rate.")
        asset = self.data.get("asset." + str(job["outputs"][0].get("asset_ref"))) or {}
        source = asset.get("local_output_path")
        if not source or not Path(source).is_file():
            raise ValueError("The finished export is no longer on this PC; export it again.")
        folder = self.actions["imk_export_folder"]()
        if not folder.get("ok"):
            raise ValueError(folder.get("error") or "The export folder is not available.")
        from ..render.background import safe_name
        name = safe_name(filename or "export") + ("_%dfps" % fps if fps else "") + ("_%gMbps" % (bitrate / 1e6) if bitrate else "")
        row = dict(id=fit_id, status="queued", progress=0, path="", size=0, error="", stop=threading.Event())
        with self.lock:
            self.jobs[fit_id] = row
        threading.Thread(target=self.run, args=(row, source, Path(folder["folder"]), name, fps, bitrate), daemon=True, name="imk-delivery-fit").start()
        return self.show(fit_id)

    def run(self, row, source, folder, name, fps, bitrate):
        def put(**values):
            with self.lock:
                row.update(values)
        with self.slot:
            try:
                if row["stop"].is_set():
                    raise InterruptedError()
                put(status="running")
                folder.mkdir(parents=True, exist_ok=True)
                target, n = folder / (name + ".mp4"), 2
                while target.exists():
                    target, n = folder / ("%s (%d).mp4" % (name, n)), n + 1
                pair, encoders = self.tools()
                made = write(pair, encoders, source, target, fps, bitrate, lambda v: put(progress=v), row["stop"])
                # The same record imk_export_reveal reads, so Show in folder opens this file too.
                record = dict(self.data.get("export.saved") or {})
                record["fit." + row["id"]] = str(target)
                self.data.put("export.saved", record)
                put(status="succeeded", progress=100, path=str(target), size=made["size"], video_bitrate=made["video_bitrate"], fps=made["fps"])
            except InterruptedError:
                put(status="cancelled")
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                put(status="failed", error=str(exc) if isinstance(exc, ValueError) else "The file could not be written to the export folder.")

    def cancel(self, fit_id):
        with self.lock:
            row = self.jobs.get(fit_id)
            if row and row["status"] in ("queued", "running"):
                row["stop"].set()
        return self.show(fit_id)

    def stop(self):
        with self.lock:
            for row in self.jobs.values():
                row["stop"].set()


def managed_tools():
    """Ducky's own FFmpeg pair and the H.264 encoders it offers here."""
    from ..render.runtime import _helper, runtime_status
    status = runtime_status()
    pair = _helper()[0]() if status.get("mp4_available") else None
    if not pair:
        raise ValueError("Ducky's video tool is not installed, so no file was written.")
    return pair, status["h264_encoders"]
