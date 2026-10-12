"""Candidate lossless-input native master encoder; no implicit installation or readiness.

Root must bind a job-owned execution context and attest transport fixtures before
enabling this executor. Inputs are immutable opaque api.data asset references.
"""
from __future__ import annotations
import copy
import hashlib
import subprocess
import threading
import time
import uuid
from fractions import Fraction

from .artifacts import inspect_asset
from .original import original_provenance
from .runtime import _helper, _NO_WINDOW, observed_runtime
from .transport import layout, iter_avi
from .verifier import _scope

_CHUNK = 8 * 1024 * 1024
_SLOT = threading.BoundedSemaphore(1)

class _Reader:
    def __init__(self, data, asset, stopped):
        self.data, self.asset, self.stopped = data, asset, stopped
        self.index, self.offset, self.raw, self.size = 0, 0, b"", 0
        self.hash = hashlib.sha256()

    def read(self, count):
        out = bytearray()
        while len(out) < count:
            if self.stopped():
                raise InterruptedError("Input cancelled.")
            if self.offset == len(self.raw):
                if self.index == len(self.asset["chunks"]):
                    raise ValueError("Lossless asset ended early.")
                chunk = self.asset["chunks"][self.index]
                self.raw = self.data.get_file(chunk["path"])
                self.index += 1
                self.offset = 0
                if not isinstance(self.raw, bytes) or len(self.raw) != chunk["size"] or hashlib.sha256(self.raw).hexdigest() != chunk["sha256"]:
                    raise ValueError("Lossless asset changed.")
                self.hash.update(self.raw)
                self.size += len(self.raw)
            take = min(count-len(out), len(self.raw)-self.offset)
            out.extend(self.raw[self.offset:self.offset+take])
            self.offset += take
        return bytes(out)

    def finish(self):
        if self.offset != len(self.raw) or self.index != len(self.asset["chunks"]) or self.size != self.asset["size"] or self.hash.hexdigest() != self.asset["sha256"]:
            raise ValueError("Lossless asset byte count/checksum mismatch.")

def execute(data, job, inputs, cancel=None, heartbeat=None):
    """Return an actual stored MOV asset reference, never a succeeded job.

    inputs = {request_sha256, rgba_asset_ref, pcm_asset_ref, width, height,
              fps, frame_count, sample_rate, sample_count}.
    RGBA is concatenated top-down Canvas bytes; PCM is interleaved s16le stereo.
    Root/UI must establish exact source-composition provenance separately.
    heartbeat(progress,phase) must refresh the SAME job-owned lease; false stops.
    cancel() must check scope, job status, executor, attempt token and lease.
    """
    if not callable(cancel) or not callable(heartbeat):
        return dict(ok=False, code="execution_context_required")
    if not _SLOT.acquire(blocking=False):
        return dict(ok=False, code="encoder_busy")
    scope = _scope(data)
    proc, threads, chunks = None, [], []
    stop, lock = threading.Event(), threading.Lock()
    faults, output = [], dict(size=0, sha256="")
    aid = uuid.uuid4().hex
    def fail(code):
        with lock:
            if not faults:
                faults.append(code)
        stop.set()
    def stopped():
        try:
            return stop.is_set() or bool(cancel()) or _scope(data) != scope
        except Exception:
            return True
    try:
        request = job["request"]
        spec = request["output"]
        if job.get("kind") != "prores" or spec.get("container") != "mov" or inputs.get("request_sha256") != request["sha256"]:
            raise ValueError("Frozen master request mismatch.")
        cfg = {k: inputs[k] for k in ("width", "height", "fps", "frame_count", "sample_rate", "sample_count")}
        originals = original_provenance(data, job)
        plan = layout(**cfg)
        if cfg["width"] != spec["width"] or cfg["height"] != spec["height"] or Fraction(str(cfg["fps"])) != Fraction(spec["fps"]):
            raise ValueError("Lossless dimensions/FPS mismatch.")
        expected = Fraction(str(request["range"]["duration"])) * Fraction(spec["fps"])
        if abs(Fraction(cfg["frame_count"])-expected) > 1:
            raise ValueError("Lossless frame count/range mismatch.")
        observed = observed_runtime()
        age = int(time.time()*1000)-(observed or {}).get("checked_at", 0)
        if not observed or not observed.get("encoder_available") or not 0 <= age <= 300000:
            return dict(ok=False, code="encoder_unavailable")
        rgba, _ = inspect_asset(data, inputs["rgba_asset_ref"], job["project_id"], cancel=stopped)
        pcm, _ = inspect_asset(data, inputs["pcm_asset_ref"], job["project_id"], cancel=stopped)
        if rgba.get("mime") != "application/x-imk-rgba" or pcm.get("mime") != "application/x-imk-pcm-s16le":
            raise ValueError("Master inputs must be the approved raw intermediate MIME types.")
        if rgba.get("purpose") != "render_intermediate" or pcm.get("purpose") != "render_intermediate":
            raise ValueError("Encoded source media cannot substitute for raw compositor intermediates.")
        if rgba["size"] != cfg["frame_count"] * plan["frame_size"] or pcm["size"] != cfg["sample_count"] * 4:
            raise ValueError("Lossless input byte counts mismatch.")
        original = copy.deepcopy((rgba, pcm))
        binaries, _ = _helper()
        pair = binaries()
        if not pair:
            return dict(ok=False, code="encoder_unavailable")
        video_reader, audio_reader = _Reader(data, rgba, stopped), _Reader(data, pcm, stopped)
        def frames():
            for _ in range(cfg["frame_count"]):
                yield video_reader.read(plan["frame_size"])
            video_reader.finish()
        def audio():
            for i in range(cfg["frame_count"]):
                count = ((i+1)*cfg["sample_count"]//cfg["frame_count"]-i*cfg["sample_count"]//cfg["frame_count"])*4
                yield audio_reader.read(count)
            audio_reader.finish()
        argv = [str(pair[0]), "-nostdin", "-hide_banner", "-v", "error", "-xerror",
            "-f", "avi", "-i", "pipe:0", "-map", "0:v:0", "-map", "0:a:0",
            "-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le",
            "-tag:v", "apch", "-threads", "2", "-c:a", "pcm_s16le", "-ac", "2",
            "-fps_mode", "passthrough", "-movflags", "frag_keyframe+empty_moov",
            "-f", "mov", "pipe:1"]
        proc = subprocess.Popen(argv, shell=False, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, creationflags=_NO_WINDOW, bufsize=0)
        def feed():
            try:
                for block in iter_avi(cfg, frames(), audio(), cancel=stopped):
                    view = memoryview(block)
                    while view:
                        if stopped():
                            raise InterruptedError()
                        sent = proc.stdin.write(view)
                        if not sent:
                            raise OSError()
                        view = view[sent:]
            except InterruptedError:
                fail("cancelled")
            except Exception:
                fail("input_encode_failed")
            finally:
                try:
                    proc.stdin.close()
                except OSError:
                    pass
        def persist(raw):
            if stopped():
                raise InterruptedError()
            path = "assets/" + aid + "/" + str(len(chunks)) + ".bin"
            data.put_file(path, raw)
            chunks.append(dict(path=path, size=len(raw), sha256=hashlib.sha256(raw).hexdigest()))
        def drain():
            pending, whole = bytearray(), hashlib.sha256()
            try:
                while not stopped():
                    raw = proc.stdout.read(256 * 1024)
                    if not raw:
                        break
                    output["size"] += len(raw)
                    whole.update(raw)
                    pending.extend(raw)
                    if len(pending) >= _CHUNK:
                        persist(bytes(pending[:_CHUNK]))
                        del pending[:_CHUNK]
                if stopped():
                    raise InterruptedError()
                if pending:
                    persist(bytes(pending))
                output["sha256"] = whole.hexdigest()
            except InterruptedError:
                fail("cancelled")
            except Exception:
                fail("output_store_failed")
            finally:
                proc.stdout.close()
        def diagnostics():
            size = 0
            try:
                while not stopped():
                    raw = proc.stderr.read(4096)
                    if not raw:
                        break
                    size += len(raw)
                    if size > 256 * 1024:
                        fail("encoder_error_limit")
                        return
            except Exception:
                fail("encoder_pipe_failed")
            finally:
                proc.stderr.close()
        threads = [threading.Thread(target=fn, daemon=True) for fn in (feed, drain, diagnostics)]
        for thread in threads:
            thread.start()
        deadline, next_beat = time.monotonic()+600, 0
        while proc.poll() is None:
            if stopped():
                fail("cancelled")
            now = time.monotonic()
            if now >= deadline:
                fail("encoding_timeout")
            if now >= next_beat:
                if heartbeat(0, "encoding") is False:
                    fail("lease_lost")
                next_beat = now+5
            if stop.is_set():
                proc.kill()
                break
            stop.wait(.05)
        proc.wait(timeout=3)
        for thread in threads:
            thread.join(timeout=3)
        if any(t.is_alive() for t in threads):
            fail("encoder_thread_timeout")
        if faults or proc.returncode != 0 or output["size"] < 64 or not chunks:
            return dict(ok=False, code=faults[0] if faults else "encode_failed")
        if stopped() or data.get("asset."+rgba["id"]) != original[0] or data.get("asset."+pcm["id"]) != original[1]:
            return dict(ok=False, code="input_changed")
        if original_provenance(data, job) != originals:
            return dict(ok=False, code="original_changed")
        # This is an unverified review asset; complete() must independently decode it.
        asset = dict(id=aid, project_id=job["project_id"], mime="video/quicktime",
            size=output["size"], sha256=output["sha256"], chunks=chunks,
            name="render-" + job["id"] + ".mov", created=int(time.time()*1000),
            render_transport="fragmented-mov", submission_compatibility="unattested",
            provenance=dict(job_id=job["id"], request_sha256=request["sha256"],
                original_sources=originals,
                rgba_asset_ref=rgba["id"], pcm_asset_ref=pcm["id"],
                rgba_sha256=rgba["sha256"], pcm_sha256=pcm["sha256"]))
        data.put("asset."+aid, asset)
        return dict(ok=True, asset_ref=aid, verified=False, submission_compatibility="unattested")
    except (ValueError, KeyError, TypeError):
        return dict(ok=False, code="lossless_input_invalid")
    except Exception:
        return dict(ok=False, code="native_encode_failed")
    finally:
        stop.set()
        if proc and proc.poll() is None:
            try:
                proc.kill()
                proc.wait(timeout=3)
            except Exception:
                pass
        for thread in threads:
            thread.join(timeout=3)
        # Keep failed orphan chunks scoped for root cleanup; never delete in a
        # different scope or race a still-running persistence thread.
        _SLOT.release()
