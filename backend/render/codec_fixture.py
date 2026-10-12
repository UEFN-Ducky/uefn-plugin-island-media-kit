"""Explicit synthetic codec fixtures; isolated memory only, never user footage.

No import-time subprocess or default semantic-selftest execution.
Call codec_selftest(kind="webm") or codec_selftest(kind="mov") explicitly.
"""
from __future__ import annotations
import copy
import hashlib
import subprocess
import threading
import time
from types import SimpleNamespace

from .runtime import _helper, _NO_WINDOW, observed_runtime
from .verifier import inspect
from .artifacts import inspect_asset, verify_output

_LIMIT = 64 * 1024 * 1024
_CHUNK = 8 * 1024 * 1024

class _MemoryData:
    def __init__(self, asset, files):
        self.asset, self.files = copy.deepcopy(asset), files
    def scope(self):
        return dict(kind="local", teamId=None, readOnly=False)
    def get(self, key, default=None):
        return copy.deepcopy(self.asset) if key == "asset." + self.asset["id"] else default
    def get_file(self, path):
        return self.files.get(path)

def _generate(argv, input_blocks=None):
    buffers = [bytearray(), bytearray()]
    fault = threading.Event()
    try:
        proc = subprocess.Popen(argv, shell=False, stdin=subprocess.PIPE if input_blocks is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=_NO_WINDOW)
    except OSError:
        return dict(ok=False, code="fixture_runtime_unexecutable")
    def drain(stream, target, limit):
        try:
            while True:
                raw = stream.read(65536)
                if not raw:
                    break
                if len(target)+len(raw) > limit:
                    fault.set()
                    proc.kill()
                    return
                target.extend(raw)
        except Exception:
            fault.set()
        finally:
            stream.close()
    threads = [
        threading.Thread(target=drain, args=(proc.stdout, buffers[0], _LIMIT), daemon=True),
        threading.Thread(target=drain, args=(proc.stderr, buffers[1], 256*1024), daemon=True)]
    if input_blocks is not None:
        def feed():
            try:
                for block in input_blocks:
                    view = memoryview(block)
                    while view:
                        sent = proc.stdin.write(view)
                        if not sent:
                            raise OSError("Fixture input pipe closed.")
                        view = view[sent:]
            except Exception:
                fault.set()
                try:
                    proc.kill()
                except OSError:
                    pass
            finally:
                proc.stdin.close()
        threads.append(threading.Thread(target=feed, daemon=True))
    for thread in threads:
        thread.start()
    timeout = False
    try:
        proc.wait(timeout=60)
    except subprocess.TimeoutExpired:
        timeout = True
        proc.kill()
        proc.wait(timeout=3)
    finally:
        for thread in threads:
            thread.join(timeout=3)
    if timeout or any(t.is_alive() for t in threads):
        return dict(ok=False, code="fixture_timeout")
    if fault.is_set():
        return dict(ok=False, code="fixture_output_limit")
    if proc.returncode != 0 or len(buffers[0]) < 64:
        return dict(ok=False, code="fixture_encode_failed", exit_code=proc.returncode)
    # Deliberately do not expose stderr or an unbounded media response.
    return dict(ok=True, bytes=bytes(buffers[0]))

def codec_selftest(kind="webm"):
    """Explicit real native encode + two independent decodes in isolated memory.

    kind "webm": VP8/Opus; "mov"/"prores": fragmented ProRes HQ/PCM stereo.
    Returns compact observations/proof, never media bytes or user-ready claims.
    Requires a fresh successful actual managed runtime_status probe.
    """
    if kind == "prores":
        kind = "mov"
    if kind not in ("webm", "mov"):
        return dict(ok=False, code="invalid_fixture_kind")
    observed = observed_runtime()
    age = int(time.time()*1000)-(observed or {}).get("checked_at", 0)
    if not observed or not observed.get("ffprobe_available") or not observed.get("decoder_available") or not 0 <= age <= 300000:
        return dict(ok=False, code="fixture_runtime_unavailable",
            error="Explicitly probe the managed runtime before this codec fixture.")
    try:
        binaries, _ = _helper()
        pair = binaries()
        if not pair:
            return dict(ok=False, code="fixture_runtime_unavailable")
        argv = [str(pair[0]), "-nostdin", "-hide_banner", "-v", "error", "-xerror",
            "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=1",
            "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
            "-map", "0:v:0", "-map", "1:a:0", "-t", "1", "-threads", "2"]
        if kind == "webm":
            argv += ["-c:v", "libvpx", "-deadline", "realtime", "-cpu-used", "8",
                "-b:v", "1000000", "-c:a", "libopus", "-ac", "2", "-f", "webm", "pipe:1"]
        else:
            argv += ["-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le",
                "-tag:v", "apch", "-c:a", "pcm_s16le", "-ac", "2",
                "-fps_mode", "passthrough", "-movflags", "frag_keyframe+empty_moov", "-f", "mov", "pipe:1"]
        encoded = _generate(argv)
        if not encoded.get("ok"):
            return dict(encoded, fixture="generated-codec-test", kind=kind)
        raw = encoded.pop("bytes")
        files, chunks = {}, []
        for offset in range(0, len(raw), _CHUNK):
            part = raw[offset:offset+_CHUNK]
            path = "fixtures/codec/" + str(len(chunks)) + ".bin"
            files[path] = part
            chunks.append(dict(path=path, size=len(part), sha256=hashlib.sha256(part).hexdigest()))
        asset = dict(id="codec-fixture", project_id="codec-fixture", size=len(raw),
            sha256=hashlib.sha256(raw).hexdigest(), chunks=chunks,
            mime="video/webm" if kind == "webm" else "video/quicktime")
        del raw
        data = _MemoryData(asset, files)
        output = dict(container=kind, width=1280, height=720, fps="30")
        request = dict(output=output, range=dict(start=0, end=1, duration=1))
        core = SimpleNamespace(inspect_render_artifact=lambda a, r, cancel=None: inspect(data, a, r, cancel))
        stored, integrity = inspect_asset(data, asset["id"], asset["project_id"])
        verified = verify_output(core, stored, integrity, request)
        result = dict(verified, fixture="generated-codec-test", kind=kind,
            synthetic=True, user_footage=False, persistent_writes=0,
            encoded_size=asset["size"], encoded_sha256=asset["sha256"],
            submission_compatibility="unattested" if kind == "mov" else "not-applicable")
        if verified.get("ok"):
            media = verified["proof"]["media"]
            expected_audio = "opus" if kind == "webm" else "pcm_s16le"
            if media.get("decoded_frames") != 30 or media.get("audio_codec") != expected_audio or media.get("channels") != 2 or media.get("decoded_audio_samples", 0) <= 0:
                result.update(ok=False, code="fixture_observations_mismatch",
                    error="Actual decoded frame/audio observations differ from fixture specification.")
            if kind == "mov" and media.get("decoded_audio_samples") != 48000:
                result.update(ok=False, code="fixture_pcm_sample_count_mismatch")
        if kind == "mov" and result.get("ok"):
            from .native_fixture import native_selftest
            result["transport"] = transport_selftest()
            result["native_executor"] = native_selftest()
            result["ok"] = result["transport"].get("ok") is True and result["native_executor"].get("ok") is True
        return result
    except Exception:
        return dict(ok=False, code="fixture_failed", fixture="generated-codec-test", kind=kind)


def transport_selftest():
    """Explicit AVI -> fragmented MOV test with actual pixel/audio/timing checks.

    Synthetic quadrant RGBA and nonzero stereo PCM, rational 30000/1001 FPS.
    Uses isolated memory; does not enable production executor or submission.
    """
    from .transport import iter_avi
    import struct
    observed = observed_runtime()
    age = int(time.time()*1000)-(observed or {}).get("checked_at", 0)
    if not observed or not observed.get("encoder_available") or not observed.get("decoder_available") or not 0 <= age <= 300000:
        return dict(ok=False, code="fixture_runtime_unavailable")
    try:
        binaries, _ = _helper()
        pair = binaries()
        if not pair:
            return dict(ok=False, code="fixture_runtime_unavailable")
        width, height, count, samples = 1280, 720, 30, 48048
        cfg = dict(width=width, height=height, fps="30000/1001", frame_count=count,
            sample_rate=48000, sample_count=samples)
        top = bytes((255,0,0,255))*(width//2) + bytes((0,0,255,255))*(width//2)
        bottom = bytes((0,255,0,255))*(width//2) + bytes((255,255,0,255))*(width//2)
        frame = top*(height//2) + bottom*(height//2)
        def frames():
            for _ in range(count):
                yield frame
        def pcm():
            for i in range(count):
                n = (i+1)*samples//count-i*samples//count
                # Actual distinct nonzero stereo channels, not implicit silence.
                yield struct.pack("<hh", 8192, -4096)*n
        argv = [str(pair[0]), "-nostdin", "-hide_banner", "-v", "error", "-xerror",
            "-f", "avi", "-i", "pipe:0", "-map", "0:v:0", "-map", "0:a:0",
            "-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le",
            "-tag:v", "apch", "-threads", "2", "-c:a", "pcm_s16le", "-ac", "2",
            "-fps_mode", "passthrough", "-movflags", "frag_keyframe+empty_moov",
            "-f", "mov", "pipe:1"]
        encoded = _generate(argv, iter_avi(cfg, frames(), pcm()))
        if not encoded.get("ok"):
            return dict(encoded, fixture="generated-avi-transport-test")
        raw = encoded["bytes"]
        files, chunks = {}, []
        for offset in range(0, len(raw), _CHUNK):
            part = raw[offset:offset+_CHUNK]
            path = "fixtures/avi/" + str(len(chunks)) + ".bin"
            files[path] = part
            chunks.append(dict(path=path, size=len(part), sha256=hashlib.sha256(part).hexdigest()))
        asset = dict(id="avi-fixture", project_id="avi-fixture", size=len(raw),
            sha256=hashlib.sha256(raw).hexdigest(), chunks=chunks, mime="video/quicktime")
        data = _MemoryData(asset, files)
        request = dict(output=dict(container="mov", width=width, height=height, fps="30000/1001"),
            range=dict(start=0, end=1.001, duration=1.001))
        core = SimpleNamespace(inspect_render_artifact=lambda a,r,cancel=None: inspect(data,a,r,cancel))
        stored, integrity = inspect_asset(data, asset["id"], asset["project_id"])
        verified = verify_output(core, stored, integrity, request)
        result = dict(verified, fixture="generated-avi-transport-test", synthetic=True,
            user_footage=False, persistent_writes=0, submission_compatibility="unattested",
            encoded_size=len(raw), encoded_sha256=asset["sha256"])
        if not verified.get("ok"):
            return result
        media = verified["proof"]["media"]
        if media.get("decoded_frames") != count or media.get("decoded_audio_samples") != samples:
            return dict(result, ok=False, code="fixture_frame_sample_count_mismatch")
        pixels = _generate([str(pair[0]), "-nostdin", "-hide_banner", "-v", "error", "-xerror",
            "-i", "pipe:0", "-map", "0:v:0", "-vf", "select=not(n)",
            "-fps_mode", "passthrough", "-f", "rawvideo",
            "-pix_fmt", "rgb24", "pipe:1"], [raw])
        if not pixels.get("ok") or len(pixels.get("bytes", b"")) != width*height*3:
            return dict(result, ok=False, code="fixture_pixel_decode_failed")
        rgb = pixels["bytes"]
        observed_colors = []
        expected_colors = [(255,0,0), (0,0,255), (0,255,0), (255,255,0)]
        for x,y in ((width//4,height//4), (3*width//4,height//4),
                    (width//4,3*height//4), (3*width//4,3*height//4)):
            at = (y*width+x)*3
            observed_colors.append(list(rgb[at:at+3]))
        if any(abs(a-b)>12 for actual,expected in zip(observed_colors,expected_colors)
               for a,b in zip(actual,expected)):
            return dict(result, ok=False, code="fixture_orientation_color_mismatch",
                observed_quadrant_rgb=observed_colors)
        decoded_audio = _generate([str(pair[0]), "-nostdin", "-hide_banner", "-v", "error", "-xerror",
            "-i", "pipe:0", "-map", "0:a:0", "-c:a", "pcm_s16le", "-f", "s16le", "pipe:1"], [raw])
        if not decoded_audio.get("ok") or decoded_audio.get("bytes") != struct.pack("<hh",8192,-4096)*samples:
            return dict(result, ok=False, code="fixture_stereo_pcm_bytes_mismatch")
        return dict(result, orientation_verified=True, observed_quadrant_rgb=observed_colors,
            pcm_bytes_verified=True, rational_fps_verified=True)
    except Exception:
        return dict(ok=False, code="transport_fixture_failed", fixture="generated-avi-transport-test")
