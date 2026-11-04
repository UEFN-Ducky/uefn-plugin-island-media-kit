"""Bounded native preview decoding of integrity-checked scoped media bytes."""
from __future__ import annotations
import hashlib
import math
import struct
import subprocess
import threading
import time
from ..render.runtime import _helper, _NO_WINDOW

_LIMIT = 16 * 1024 * 1024
_SLOTS = threading.BoundedSemaphore(2)
WAVE_W, WAVE_H = 720, 64


def waveform_filter(duration):
    """The waveform picture's filter graph for a source of ``duration`` seconds.

    showwavespic needs at least one sample per pixel column ("Too few samples" and no picture
    otherwise), so the usual 1 kHz resample left every sound under 0.72 s without a waveform,
    unverified, and its video unexportable. Short sounds are resampled finer so a 0.04 s click
    still spans the picture; apad is the floor for anything shorter still."""
    try:
        seconds = float(duration)
    except (TypeError, ValueError):
        seconds = 0.
    rate = 1000
    if 0 < seconds < WAVE_W * 1.05 / rate:
        rate = min(48000, int(math.ceil(WAVE_W * 1.05 / seconds)))
    return ("[0:a:0]aformat=channel_layouts=mono,aresample=%d,apad=whole_len=%d,"
            "showwavespic=s=%dx%d:colors=white,format=rgba[preview]" % (rate, WAVE_W, WAVE_W, WAVE_H))

def decode(data, asset, filters, audio=False, cancel=None):
    if not _SLOTS.acquire(False):
        return dict(ok=False, code="preview_busy", error="Both preview decoder slots are busy.")
    proc = None
    try:
        binaries, _ = _helper()
        pair = binaries()
        if not pair:
            return dict(ok=False, code="preview_unavailable", error="Managed FFmpeg is unavailable.")
        scope = data.scope()
        token = (scope.get("kind"), (scope.get("spaceId") or scope.get("teamId")))
        output = bytearray()
        faults = []
        stopped = threading.Event()
        fed = dict(size=0, sha256="")
        argv = [str(pair[0]), "-nostdin", "-hide_banner", "-v", "error", "-xerror",
                "-err_detect", "explode", "-i", "pipe:0"]
        argv += ["-filter_complex", filters, "-map", "[preview]"] if audio else ["-map", "0:v:0", "-vf", filters, "-an"]
        argv += ["-fps_mode", "vfr", "-c:v", "png", "-f", "image2pipe", "pipe:1"]
        proc = subprocess.Popen(argv, shell=False, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, creationflags=_NO_WINDOW, bufsize=0)
        def fail(code):
            faults.append(code)
            stopped.set()
        def feed():
            h = hashlib.sha256()
            try:
                for index, row in enumerate(asset["chunks"]):
                    if stopped.is_set():
                        break
                    current = data.scope()
                    if (current.get("kind"), (current.get("spaceId") or current.get("teamId"))) != token:
                        fail("scope_changed")
                        break
                    raw = data.get_file(row["path"])
                    if row["index"] != index or not isinstance(raw, bytes) or len(raw) != row["size"] or hashlib.sha256(raw).hexdigest() != row["sha256"]:
                        fail("artifact_changed")
                        break
                    view = memoryview(raw)
                    while view and not stopped.is_set():
                        n = proc.stdin.write(view)
                        if not n:
                            raise OSError()
                        view = view[n:]
                    h.update(raw)
                    fed["size"] += len(raw)
                fed["sha256"] = h.hexdigest()
            except Exception:
                fail("preview_input_failed")
            finally:
                proc.stdin.close()
        def read(stream, collect):
            size = 0
            try:
                while True:
                    block = stream.read(65536)
                    if not block:
                        break
                    size += len(block)
                    if size > (_LIMIT if collect else 262144):
                        fail("preview_output_limit")
                        break
                    if collect:
                        output.extend(block)
            except Exception:
                fail("preview_pipe_failed")
            finally:
                stream.close()
        workers = [threading.Thread(target=feed, daemon=True),
                   threading.Thread(target=read, args=(proc.stdout, True), daemon=True),
                   threading.Thread(target=read, args=(proc.stderr, False), daemon=True)]
        for worker in workers:
            worker.start()
        deadline = time.monotonic()+120
        while proc.poll() is None:
            current = data.scope()
            if (current.get("kind"), (current.get("spaceId") or current.get("teamId"))) != token:
                fail("scope_changed")
            if cancel and cancel():
                fail("cancelled")
            if time.monotonic() > deadline:
                fail("preview_timeout")
            if stopped.is_set():
                proc.kill()
                break
            stopped.wait(.05)
        proc.wait(timeout=3)
        for worker in workers:
            worker.join(timeout=3)
        if any(w.is_alive() for w in workers):
            fail("preview_thread_timeout")
        if faults or proc.returncode or fed["size"] != asset["size"] or fed["sha256"] != asset["sha256"]:
            return dict(ok=False, code=faults[0] if faults else "preview_decode_failed",
                        error="Managed preview decoding did not complete; no preview was committed.")
        images, at = [], 0
        while at < len(output):
            begin = at
            if output[at:at+8] != b"\x89PNG\r\n\x1a\n":
                raise ValueError()
            at += 8
            while True:
                if at+12 > len(output):
                    raise ValueError()
                length = struct.unpack(">I", output[at:at+4])[0]
                kind = output[at+4:at+8]
                at += 12+length
                if at > len(output):
                    raise ValueError()
                if kind == b"IEND":
                    break
            images.append(bytes(output[begin:at]))
            if len(images) > 8:
                raise ValueError()
        if not images:
            raise ValueError()
        return dict(ok=True, images=images)
    except Exception:
        return dict(ok=False, code="preview_decode_failed", error="Native preview decoding failed.")
    finally:
        if proc is not None and proc.poll() is None:
            proc.kill()
            proc.wait(timeout=3)
        _SLOTS.release()
