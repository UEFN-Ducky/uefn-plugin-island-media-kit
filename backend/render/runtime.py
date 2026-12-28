"""Read-only probes of Ducky's existing managed encoder; no PATH or custom install."""
from __future__ import annotations
import copy
import re
import subprocess
import sys
import threading
import time

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
# Delivery-quality H.264 encoders in preference order; the renderer tries each until one works.
H264_ENCODERS = ("h264_nvenc", "h264_qsv", "h264_amf", "libx264", "h264_mf", "libopenh264")

# The same encoders held to an average bitrate instead of a quality.
_RATED = dict(h264_nvenc=["-preset", "p5", "-rc", "vbr", "-profile:v", "high", "-pix_fmt", "yuv420p"],
    h264_qsv=["-preset", "medium", "-pix_fmt", "nv12"],
    h264_amf=["-quality", "quality", "-rc", "vbr_peak", "-pix_fmt", "yuv420p"],
    libx264=["-preset", "medium", "-profile:v", "high", "-pix_fmt", "yuv420p"],
    h264_mf=["-hw_encoding", "0", "-rate_control", "cbr", "-pix_fmt", "nv12"],
    libopenh264=["-profile:v", "high", "-pix_fmt", "yuv420p"])

def h264_order(encoders, bitrate=0):
    """The order to try encoders in. Windows' own overshoots a chosen bitrate several times over, so it goes last there."""
    return sorted(encoders, key=lambda name: name == "h264_mf") if bitrate else list(encoders)

def h264_arguments(name, delivery=True, bitrate=0):
    """Encoder-specific quality arguments for an MP4 export (or a quick preview proxy).
    ``bitrate`` in bits a second aims at that average instead, with a ceiling a quarter above it."""
    if bitrate and name in _RATED:
        return ["-c:v", name, *_RATED[name], "-b:v", str(bitrate),
                "-maxrate", str(bitrate * 5 // 4), "-bufsize", str(bitrate)]
    if name == "h264_nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p5" if delivery else "p1", "-rc", "vbr",
                "-cq", "19" if delivery else "30", "-b:v", "0", "-profile:v", "high", "-pix_fmt", "yuv420p"]
    if name == "h264_qsv":
        return ["-c:v", "h264_qsv", "-preset", "medium" if delivery else "veryfast",
                "-global_quality", "20" if delivery else "28", "-pix_fmt", "nv12"]
    if name == "h264_amf":
        return ["-c:v", "h264_amf", "-quality", "quality" if delivery else "speed", "-rc", "cqp",
                "-qp_i", "20" if delivery else "28", "-qp_p", "22" if delivery else "30", "-pix_fmt", "yuv420p"]
    if name == "libx264":
        return ["-c:v", "libx264", "-preset", "medium" if delivery else "ultrafast",
                "-crf", "18" if delivery else "28", "-profile:v", "high", "-pix_fmt", "yuv420p"]
    if name == "h264_mf":
        return ["-c:v", "h264_mf", "-hw_encoding", "0", "-rate_control", "quality",
                "-quality", "90" if delivery else "60", "-b:v", "16M" if delivery else "3M", "-pix_fmt", "nv12"]
    if name == "libopenh264":
        return ["-c:v", "libopenh264", "-b:v", "16M" if delivery else "3M", "-profile:v", "high", "-pix_fmt", "yuv420p"]
    raise ValueError("Unknown H.264 encoder.")
_LIMIT = 256 * 1024
_CACHE_LOCK = threading.Lock()
_LAST = None

def _helper():
    # This is an intentional existing HOST module, not a plugin-module import.
    from backend.agent.video.ffmpeg_install import binaries, status
    return binaries, status

def _probe(argv, timeout=8):
    """Drain stdout/stderr concurrently with a strict byte budget and deadline."""
    buffers = [bytearray(), bytearray()]
    overflow = threading.Event()
    failures = threading.Event()
    try:
        proc = subprocess.Popen(argv, shell=False, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=_NO_WINDOW)
    except OSError:
        return dict(ok=False, code="runtime_unexecutable")
    def drain(stream, target):
        try:
            while True:
                block = stream.read(4096)
                if not block:
                    return
                remaining = _LIMIT-len(target)
                target.extend(block[:max(0, remaining)])
                if len(block) > remaining:
                    overflow.set()
                    proc.kill()
                    return
        except (OSError, ValueError):
            failures.set()
        finally:
            stream.close()
    readers = [threading.Thread(target=drain, args=(stream, target), daemon=True)
        for stream, target in zip((proc.stdout, proc.stderr), buffers)]
    for reader in readers:
        reader.start()
    timed_out = False
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        proc.kill()
        proc.wait(timeout=2)
    finally:
        for reader in readers:
            reader.join(timeout=2)
    if timed_out:
        return dict(ok=False, code="runtime_timeout")
    if overflow.is_set() or any(r.is_alive() for r in readers):
        return dict(ok=False, code="runtime_output_limit")
    if failures.is_set() or proc.returncode != 0:
        return dict(ok=False, code="runtime_probe_failed")
    return dict(ok=True, text=bytes(buffers[0]).decode("utf-8", errors="replace"),
        stderr=bytes(buffers[1]).decode("utf-8", errors="replace"))

def _names(text):
    return set(re.findall(r"^\s*[A-Z.]{1,6}\s+([a-z0-9_]+)\s", text, re.MULTILINE))

def runtime_status():
    """Execute bounded version/codec/muxer probes on managed paths only; never download."""
    global _LAST
    try:
        binaries, status = _helper()
        managed = status()
        pair = binaries()
        base = dict(ok=True, managed_state=managed.get("state", "unknown"),
            bundled=bool(managed.get("bundled")), pinned_version=managed.get("version"),
            checked_at=int(time.time()*1000), encoder_available=False, decoder_available=False,
            ffprobe_available=False, available=False)
        if not pair:
            result = dict(base, code="encoder_unavailable",
                error="Ducky's managed FFmpeg runtime is not installed.")
        else:
            ffmpeg, ffprobe = map(str, pair)
            probes = {}
            for label, argv in (("ffmpeg_version", [ffmpeg, "-version"]),
                ("ffprobe_version", [ffprobe, "-version"]),
                ("encoders", [ffmpeg, "-hide_banner", "-encoders"]),
                ("decoders", [ffmpeg, "-hide_banner", "-decoders"]),
                ("muxers", [ffmpeg, "-hide_banner", "-muxers"])):
                probes[label] = _probe(argv)
                if not probes[label]["ok"]:
                    break
            failure = next((p for p in probes.values() if not p["ok"]), None)
            if failure:
                result = dict(base, code=failure["code"],
                    error="The managed runtime did not pass its bounded executable probe.")
            else:
                encoders = _names(probes["encoders"]["text"])
                decoders = _names(probes["decoders"]["text"])
                muxers = _names(probes["muxers"]["text"])
                codec = {"prores_ks", "pcm_s16le"} <= encoders and "mov" in muxers
                decode = {"vp8", "vp9", "prores", "pcm_s16le"} <= decoders
                h264 = [name for name in H264_ENCODERS if name in encoders]
                result = dict(base, encoder_available=codec, decoder_available=decode,
                    ffprobe_available=True, available=codec,
                    h264_encoders=h264, mp4_available=bool(h264) and "aac" in encoders and "mp4" in muxers,
                    ffmpeg_version=probes["ffmpeg_version"]["text"].splitlines()[0][:200],
                    ffprobe_version=probes["ffprobe_version"]["text"].splitlines()[0][:200],
                    codecs=dict(prores_ks="prores_ks" in encoders, pcm_s16le="pcm_s16le" in encoders,
                        mov_muxer="mov" in muxers, vp8_decoder="vp8" in decoders,
                        vp9_decoder="vp9" in decoders, prores_decoder="prores" in decoders,
                        opus_decoder="opus" in decoders),
                    code="ready" if codec else "codec_unavailable")
        with _CACHE_LOCK:
            _LAST = copy.deepcopy(result)
        return result
    except ImportError:
        return dict(ok=False, code="runtime_helper_unavailable",
            error="The installed Ducky build does not expose its managed FFmpeg helper.")
    except Exception:
        return dict(ok=False, code="runtime_probe_failed",
            error="The managed encoder probe failed; no encoder capability was attested.")

def cached_capabilities(core):
    """Never invoke installation or a process from a default queue action."""
    with _CACHE_LOCK:
        observed = copy.deepcopy(_LAST)
    fresh = observed and int(time.time()*1000)-observed.get("checked_at", 0) <= 300000
    encoder = bool(fresh and observed.get("encoder_available"))
    h264 = bool(fresh and observed.get("mp4_available"))
    executor = callable(getattr(core, "native_render_executor", None))
    return dict(prores=dict(available=encoder and executor, encoder_available=encoder,
        executor_available=executor, executor_kind="native", code=(
            "ready" if encoder and executor else "renderer_unavailable" if encoder else "encoder_unavailable"),
        checked_at=(observed or {}).get("checked_at"),
        description="Managed ProRes codec presence and an approved native compositor are separate capabilities."),
        mp4=dict(available=h264 and executor, encoder_available=h264, executor_available=executor,
        executor_kind="native", encoders=list((observed or {}).get("h264_encoders") or []),
        code="ready" if h264 and executor else "renderer_unavailable" if h264 else "encoder_unavailable",
        checked_at=(observed or {}).get("checked_at"),
        description="Managed H.264/AAC MP4 export through the same original-file background renderer."))

def runtime_install(confirm=False):
    """Explicitly start the existing host-managed pinned install; no custom destination."""
    if confirm is not True:
        return dict(ok=False, code="confirmation_required",
            error="Explicit confirmation is required to start the host-managed encoder install.")
    try:
        from backend.agent.video.ffmpeg_install import start_install
        result = start_install()
        return dict(ok=True, item={k: result.get(k) for k in ("state", "progress", "version", "bundled")},
            code="installation_started" if result.get("state") == "installing" else result.get("state", "unknown"))
    except ImportError:
        return dict(ok=False, code="runtime_helper_unavailable",
            error="The installed Ducky build does not expose its managed installer.")
    except Exception:
        return dict(ok=False, code="installation_failed", error="The host-managed encoder installation could not start.")


def observed_runtime():
    """Return only the last actual bounded probe, never trigger an install or process."""
    with _CACHE_LOCK:
        return copy.deepcopy(_LAST)
