"""Trusted media observations from Ducky's managed decoder, using byte pipes only."""
from __future__ import annotations
import hashlib
import math
import subprocess
import threading
import time
from fractions import Fraction

from .runtime import _helper, _NO_WINDOW, observed_runtime

_CHUNK = 8 * 1024 * 1024
_LINE = 16384
_STDOUT = 64 * 1024 * 1024
_STDERR = 256 * 1024
_SLOTS = threading.BoundedSemaphore(2)

def _finite(value):
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (ValueError, TypeError):
        return None

def _stopped(cancel):
    try:
        return bool(cancel and cancel())
    except Exception:
        return True

def _scope(data):
    s = data.scope()
    return (s.get("kind"), (s.get("spaceId") or s.get("teamId")))

def _stream_process(argv, data, asset, consume, cancel, timeout=120):
    """One chunk in flight; no input/output paths, shell, logs or whole-media buffers."""
    initial_scope = _scope(data)
    stop = threading.Event()
    fault_lock = threading.Lock()
    faults = []
    fed = dict(size=0, sha256="")
    def fault(code):
        with fault_lock:
            if not faults:
                faults.append(code)
        stop.set()
    try:
        proc = subprocess.Popen(argv, shell=False, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, creationflags=_NO_WINDOW, bufsize=0)
    except OSError:
        return dict(ok=False, code="runtime_unexecutable")
    def write_all(raw):
        view = memoryview(raw)
        while view and not stop.is_set():
            sent = proc.stdin.write(view)
            if not sent:
                raise OSError("Pipe closed.")
            view = view[sent:]
    def feed():
        h = hashlib.sha256()
        try:
            for chunk in asset["chunks"]:
                if stop.is_set() or _stopped(cancel):
                    fault("cancelled")
                    break
                if _scope(data) != initial_scope:
                    fault("scope_changed")
                    break
                raw = data.get_file(chunk["path"])
                if not isinstance(raw, bytes) or not 0 < len(raw) <= _CHUNK:
                    fault("artifact_invalid")
                    break
                if len(raw) != chunk["size"] or hashlib.sha256(raw).hexdigest() != chunk["sha256"]:
                    fault("artifact_changed")
                    break
                write_all(raw)
                if stop.is_set():
                    break
                h.update(raw)
                fed["size"] += len(raw)
            fed["sha256"] = h.hexdigest()
        except (OSError, ValueError, KeyError, PermissionError):
            if not stop.is_set():
                fault("input_pipe_failed")
        finally:
            try:
                proc.stdin.close()
            except OSError:
                pass
    def stdout():
        pending, count = bytearray(), 0
        try:
            while not stop.is_set():
                raw = proc.stdout.read(4096)
                if not raw:
                    break
                count += len(raw)
                if count > _STDOUT:
                    fault("observation_limit")
                    break
                pending.extend(raw)
                while b"\n" in pending:
                    at = pending.index(10)
                    if at > _LINE:
                        fault("observation_limit")
                        return
                    line = bytes(pending[:at]).decode("utf-8", errors="replace").rstrip("\r")
                    del pending[:at+1]
                    consume(line)
                if len(pending) > _LINE:
                    fault("observation_limit")
                    break
            if pending and not stop.is_set():
                consume(bytes(pending).decode("utf-8", errors="replace"))
        except Exception:
            fault("observation_invalid")
        finally:
            proc.stdout.close()
    def stderr():
        count = 0
        try:
            while not stop.is_set():
                raw = proc.stderr.read(4096)
                if not raw:
                    break
                count += len(raw)
                if count > _STDERR:
                    fault("decoder_error_limit")
                    break
                # Diagnostic contents are deliberately neither stored nor returned.
        except (OSError, ValueError):
            fault("decoder_pipe_failed")
        finally:
            proc.stderr.close()
    workers = [threading.Thread(target=fn, daemon=True) for fn in (feed, stdout, stderr)]
    for worker in workers:
        worker.start()
    deadline = time.monotonic()+timeout
    try:
        while proc.poll() is None:
            if _stopped(cancel):
                fault("cancelled")
            if _scope(data) != initial_scope:
                fault("scope_changed")
            if time.monotonic() >= deadline:
                fault("verification_timeout")
            if stop.is_set():
                proc.kill()
                break
            stop.wait(.05)
        proc.wait(timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        fault("decoder_stop_failed")
        try:
            proc.kill()
        except OSError:
            pass
    finally:
        for worker in workers:
            worker.join(timeout=3)
        if any(w.is_alive() for w in workers):
            fault("decoder_thread_timeout")
        if proc.poll() is None:
            try:
                proc.kill()
            except OSError:
                pass
    if faults:
        return dict(ok=False, code=faults[0])
    if proc.returncode != 0:
        return dict(ok=False, code="decode_failed")
    if fed["size"] != asset["size"] or fed["sha256"] != asset["sha256"]:
        return dict(ok=False, code="artifact_changed")
    return dict(ok=True)

class _Frames:
    def __init__(self):
        self.streams = {}
        self.format = {}
        self.frames = {}
        self.count = 0

    def line(self, line):
        parts = line.split("|")
        if not parts:
            return
        values = {}
        for part in parts[1:]:
            if "=" in part:
                key, value = part.split("=", 1)
                values[key] = value
        kind = parts[0]
        if kind == "stream":
            index = int(values["index"])
            if len(self.streams) >= 8 and index not in self.streams:
                raise ValueError("Too many streams.")
            self.streams[index] = values
        elif kind == "format":
            self.format = values
        elif kind == "frame":
            self.count += 1
            if self.count > 500000:
                raise ValueError("Too many decoded frames.")
            index = int(values["stream_index"])
            row = self.frames.setdefault(index, dict(count=0, samples=0, first=None, last=None, end=None))
            row["count"] += 1
            if values.get("media_type") == "audio":
                row["samples"] += int(values.get("nb_samples", 0))
            pts = _finite(values.get("best_effort_timestamp_time"))
            dur = _finite(values.get("duration_time"))
            if dur is None:
                dur = _finite(values.get("pkt_duration_time"))
            if pts is not None:
                row["first"] = pts if row["first"] is None else min(row["first"], pts)
                row["last"] = pts if row["last"] is None else max(row["last"], pts)
                end = pts + max(0, dur or 0)
                row["end"] = end if row["end"] is None else max(row["end"], end)

def inspect(data, asset, request, cancel=None):
    """Decode the same stored asset twice and normalize only actual native observations."""
    if _stopped(cancel):
        return dict(ok=False, code="cancelled", error="Verification was cancelled.")
    container = request.get("output", {}).get("container")
    if container not in ("webm", "mov", "mp4"):
        return dict(ok=False, code="pipe_verification_unsupported", error="Unsupported container.")
    observed = observed_runtime()
    if not observed or not observed.get("ffprobe_available") or not observed.get("decoder_available"):
        return dict(ok=False, code="verification_unavailable",
            error="Probe the managed decoder runtime before media verification.")
    age = int(time.time()*1000)-observed.get("checked_at", 0)
    if age < 0 or age > 300000:
        return dict(ok=False, code="verification_unavailable", error="The managed decoder probe needs refreshing.")
    if not _SLOTS.acquire(blocking=False):
        return dict(ok=False, code="verifier_busy", error="Both bounded decoder slots are busy; retry verification.")
    try:
        binaries, _ = _helper()
        pair = binaries()
        if not pair:
            return dict(ok=False, code="verification_unavailable", error="The managed decoder is no longer present.")
        ffmpeg, ffprobe = map(str, pair)
        observation = _Frames()
        # Two full decodes of the stored bytes through a pipe: a 1.2 GB ProRes master needs
        # minutes, not the two that suit a WebM review copy. Budget one second per 4 MiB.
        budget = 120 + int(int(asset.get("size") or 0) / (4 * 1024 * 1024))
        entries = ("stream=index,codec_name,codec_type,codec_tag_string,width,height,pix_fmt,"
                   "avg_frame_rate,r_frame_rate,channels,sample_rate:"
                   "format=format_name,duration:"
                   "frame=media_type,stream_index,best_effort_timestamp_time,pkt_duration_time,duration_time,nb_samples")
        first = _stream_process([ffprobe, "-v", "error", "-err_detect", "explode", "-show_streams",
            "-show_format", "-show_frames", "-show_entries", entries, "-of", "compact=p=1:nk=0",
            "-i", "pipe:0"], data, asset, observation.line, cancel, timeout=budget)
        if not first.get("ok"):
            return dict(first, error="Native frame inspection did not complete successfully.")
        videos = [(i, s) for i, s in observation.streams.items() if s.get("codec_type") == "video"]
        audios = [(i, s) for i, s in observation.streams.items() if s.get("codec_type") == "audio"]
        if len(videos) != 1 or len(audios) > 1:
            return dict(ok=False, code="artifact_invalid", error="Expected one composed video stream and at most one mixed audio stream.")
        index, video = videos[0]
        allowed_video = {"webm": ("vp8", "vp9"), "mp4": ("h264",)}.get(container, ("prores",))
        if video.get("codec_name") not in allowed_video:
            return dict(ok=False, code="artifact_invalid", error="The decoded video codec does not match the export container.")
        if container in ("mov", "mp4") and len(audios) != 1:
            return dict(ok=False, code="artifact_invalid", error="Delivery export requires an actual stereo audio stream.")
        expected_audio = {"webm": "opus", "mp4": "aac"}.get(container, "pcm_s16le")
        if audios and audios[0][1].get("codec_name") != expected_audio:
            return dict(ok=False, code="artifact_invalid", error="The decoded audio codec does not match the export container.")
        frames = observation.frames.get(index, {})
        if frames.get("count", 0) <= 0:
            return dict(ok=False, code="artifact_invalid", error="No video frames actually decoded.")
        fps = None
        for field in ("avg_frame_rate", "r_frame_rate"):
            try:
                candidate = Fraction(video.get(field, "0/0"))
                if candidate > 0:
                    fps = str(candidate)
                    break
            except (ValueError, ZeroDivisionError):
                pass
        if fps is None:
            return dict(ok=False, code="timing_unavailable", error="The decoder did not report a positive rational frame rate.")
        # Fragmented MOV headers describe initial fragments, not necessarily the
        # entire pipe. Measure the fully decoded presentation timeline instead.
        # Preserve relative stream offsets; subtract only the common time origin.
        timed = [r for r in observation.frames.values()
            if r.get("end") is not None and r.get("first") is not None]
        duration = (max(r["end"] for r in timed)-min(r["first"] for r in timed)) if timed else None
        if duration is None or duration <= 0:
            return dict(ok=False, code="timing_unavailable", error="Decoded frame timestamps did not establish duration.")
        names = observation.format.get("format_name", "").split(",")
        if container not in names:
            return dict(ok=False, code="artifact_invalid", error="The native demuxer did not identify the requested container.")
        progress = {}
        def on_progress(line):
            if "=" in line:
                key, value = line.split("=", 1)
                if key in ("frame", "out_time_us", "progress"):
                    progress[key] = value
        second = _stream_process([ffmpeg, "-nostdin", "-hide_banner", "-v", "error", "-xerror",
            "-err_detect", "explode", "-i", "pipe:0", "-map", "0:v:0", "-map", "0:a:0?",
            "-progress", "pipe:1", "-nostats", "-fps_mode", "passthrough", "-f", "null", "-"],
            data, asset, on_progress, cancel, timeout=budget)
        if not second.get("ok"):
            return dict(second, error="The full native decoder rejected the stored media.")
        if progress.get("progress") != "end" or int(progress.get("frame", 0)) != frames["count"]:
            return dict(ok=False, code="decode_incomplete", error="Independent full decode frame counts do not agree.")
        audio_index, audio = audios[0] if audios else (None, {})
        samples = observation.frames.get(audio_index, {}).get("samples", 0)
        if audios and samples <= 0:
            return dict(ok=False, code="decode_incomplete", error="No audio samples actually decoded.")
        return dict(ok=True, decoded=True, sha256=asset["sha256"], size=asset["size"],
            container=container, width=int(video["width"]), height=int(video["height"]), fps=fps,
            timing=dict(format_duration=_finite(observation.format.get("duration")), streams=observation.frames),
            duration=duration, video_codec=video["codec_name"], codec_tag=video.get("codec_tag_string"),
            pixel_format=video.get("pix_fmt"), audio_codec=audio.get("codec_name"),
            channels=int(audio["channels"]) if audio.get("channels") else None,
            decoded_frames=frames["count"], decoded_audio_samples=samples,
            decoder="managed-ffprobe-and-ffmpeg", decoder_version=observed.get("ffmpeg_version"))
    except ImportError:
        return dict(ok=False, code="verification_unavailable", error="The managed decoder helper is unavailable.")
    except Exception:
        return dict(ok=False, code="verification_failed", error="Native artifact verification failed without producing trusted proof.")
    finally:
        _SLOTS.release()
