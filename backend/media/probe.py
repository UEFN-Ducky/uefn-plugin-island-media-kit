"""Actual seekless source metadata; managed binaries and scoped immutable bytes only."""
from __future__ import annotations
import math
import threading
import time
from collections import deque
from fractions import Fraction
from ..render.runtime import _helper, observed_runtime, runtime_status
from ..render.verifier import _stream_process, _Frames

_SLOTS = threading.BoundedSemaphore(2)

def _positive(value):
    try:
        result = float(value)
        return result if math.isfinite(result) and result > 0 else None
    except (ValueError, TypeError):
        return None

def _rational(value):
    try:
        result = Fraction(value)
        return str(result) if result > 0 else None
    except (ValueError, TypeError, ZeroDivisionError):
        return None


REORDER = 16  # frames a codec may hold back at most


class _Cadence:
    """Bounded exact observations of decoded presentation timestamps. ``cut``: the reading stops inside the
    file, where frames that B-frames wait for are still missing, so the last ones do not count."""
    def __init__(self, cut=False):
        self.rows, self.cut = {}, cut

    def line(self, line):
        if not line.startswith("frame|"):
            return
        fields = dict(part.split("=", 1) for part in line.split("|")[1:] if "=" in part)
        if fields.get("media_type") != "video":
            return
        index = int(fields["stream_index"])
        row = self.rows.setdefault(index, dict(count=0, first=None, last=None, valid=True, tail=deque(maxlen=REORDER + 1)))
        row["count"] += 1
        try:
            stamp = Fraction(fields["best_effort_timestamp_time"])
            if row["last"] is not None and stamp <= row["last"]:
                row["valid"] = False
            if row["first"] is None:
                row["first"] = stamp
            row["last"] = stamp
            row["tail"].append(stamp)
        except (KeyError, ValueError, ZeroDivisionError):
            row["valid"] = False

    def fps(self, index, video):
        row = self.rows.get(index, {})
        if not row.get("valid") or row.get("count", 0) < 2:
            return None
        last, count = row["last"], row["count"]
        if self.cut and count > 3 * REORDER:
            last, count = row["tail"][0], count - REORDER
        span = last - row["first"]
        if span <= 0:
            return None
        intervals = count - 1
        measured = Fraction(intervals, 1) / span
        tick = Fraction(_rational(video.get("time_base")) or "0")
        # A declared rate is usable only when decoded timestamps corroborate it.
        # Allow timestamp quantization and 0.1% capture jitter across the full span.
        tolerance = min(2 * tick + span / 1000, span / 100)
        for name in ("avg_frame_rate", "r_frame_rate"):
            declared = _rational(video.get(name))
            if declared and abs(Fraction(intervals, 1) / Fraction(declared) - span) <= tolerance:
                return declared
        # Preserve the actual rational average for VFR/clock-derived declarations.
        return str(measured)

SAMPLE_PACKETS = 600

_ALPHA_PIX = ("yuva", "rgba", "bgra", "argb", "abgr", "gbrap", "ya8", "ya16", "rgba64", "bgra64")


def stream_has_alpha(stream):
    """True when a video stream carries transparency: an alpha pixel format (ProRes 4444,
    QuickTime Animation, PNG) or a WebM ``alpha_mode=1`` tag (VP8/VP9 keep alpha in a side
    channel and report yuv420p)."""
    stream = stream or {}
    pix = str(stream.get("pix_fmt") or "").lower()
    tag = str(stream.get("tag:alpha_mode") or stream.get("tag:ALPHA_MODE") or "").strip()
    return pix.startswith(_ALPHA_PIX) or tag == "1"

def inspect_source(data, asset, cancel=None, runner=None, bounded=False):
    """Decode frames through scoped byte pipes and establish real source timing.

    bounded=True reads stream/format headers plus the first SAMPLE_PACKETS packets,
    enough to corroborate the declared frame rate; it never decodes a whole file.
    """
    def fresh(observed):
        age = int(time.time()*1000) - (observed or {}).get("checked_at", 0)
        return bool(observed and observed.get("ffprobe_available") and 0 <= age <= 300000)
    observed = observed_runtime()
    if not fresh(observed):
        # Only an open panel re-runs the bounded probes; with it hidden or closed, refresh here.
        try:
            runtime_status()
        except Exception:
            pass
        observed = observed_runtime()
        if not fresh(observed):
            return dict(ok=False, code="probe_unavailable", error="Refresh the managed runtime observation before probing source media.")
    if not _SLOTS.acquire(blocking=False):
        return dict(ok=False, code="probe_busy", error="Both source probe slots are busy.")
    try:
        binaries, _ = _helper()
        pair = binaries()
        if not pair:
            return dict(ok=False, code="probe_unavailable", error="The managed ffprobe binary is unavailable.")
        frames = _Frames()
        cadence = _Cadence(cut=bounded)
        streams, formats = frames.streams, frames.format
        def consume(line):
            frames.line(line)
            cadence.line(line)
            if line.startswith("format|"):
                formats.update(frames.format)
        entries = ("stream=index,codec_type,codec_name,codec_tag_string,width,height,pix_fmt,"
                   "avg_frame_rate,r_frame_rate,time_base,duration,channels,sample_rate,nb_read_packets:"
                   "stream_tags=alpha_mode:"
                   "format=format_name,duration:frame=media_type,stream_index,best_effort_timestamp_time,duration_time,pkt_duration_time,nb_samples")
        sample = ["-read_intervals", "%+#" + str(SAMPLE_PACKETS)] if bounded else []
        result = (runner or _stream_process)([str(pair[1]), "-v", "error", "-err_detect", "explode",
            *sample, "-show_frames", "-show_streams", "-show_format", "-show_entries", entries,
            "-of", "compact=p=1:nk=0", "-i", "pipe:0"], data, asset, consume, cancel, timeout=60)
        if not result.get("ok"):
            return dict(result, error="Seekless managed ffprobe did not complete; this container may require seeking (including trailing-moov MOV). No source metadata was persisted.")
        videos = [s for s in streams.values() if s.get("codec_type") == "video"]
        audios = [s for s in streams.values() if s.get("codec_type") == "audio"]
        if len(videos) > 1 or len(audios) > 1 or not (videos or audios):
            return dict(ok=False, code="source_streams_unsupported", error="Expected at most one video and one audio stream.")
        if any(frames.frames.get(i, {}).get("count", 0) <= 0 for i, s in streams.items() if s in videos + audios):
            return dict(ok=False, code="source_packets_unavailable", error="No packets were readable for a source stream through the seekless pipe.")
        video = videos[0] if videos else {}
        audio = audios[0] if audios else {}
        video_index = next((i for i, value in streams.items() if value is video), None)
        fps = cadence.fps(video_index, video) if videos else None
        timebase = _rational(video.get("time_base"))
        duration = _positive(formats.get("duration")) or max(
            (_positive(s.get("duration")) or 0 for s in videos + audios), default=0)
        image = asset["mime"].startswith("image/")
        if not duration:
            duration = max((r["end"]-r["first"] for r in frames.frames.values() if r.get("end") is not None and r.get("first") is not None), default=0)
        if image:
            duration, fps, timebase = 5, None, None
        if not duration or (videos and not image and (not fps or not timebase)):
            return dict(ok=False, code="timing_unavailable", error="Native demux metadata did not establish positive duration/FPS/timebase; browser estimates were not substituted.")
        width, height = int(video.get("width", 0)), int(video.get("height", 0))
        channels = int(audio.get("channels", 0)) if audios else None
        sample_rate = int(audio.get("sample_rate", 0)) if audios else None
        if (videos and not (0 < width <= 65536 and 0 < height <= 65536)) or (
            audios and not (0 < channels <= 64 and 0 < sample_rate <= 768000)):
            return dict(ok=False, code="source_metadata_invalid", error="Native dimensions or audio layout are unsupported.")
        return dict(ok=True, metadata_verified=True, metadata_origin="managed_ffprobe",
            decode_verified=True, metadata_sha256=asset["sha256"], fps=fps, nativeFPS=fps,
            timebase=timebase, duration=duration, w=width, h=height, has_audio=bool(audios),
            audio_channels=channels, audio_sample_rate=sample_rate,
            video_codec=video.get("codec_name"), audio_codec=audio.get("codec_name"),
            codec=video.get("codec_name") or audio.get("codec_name"), has_alpha=stream_has_alpha(video),
            container=formats.get("format_name"), probe_version=observed.get("ffprobe_version"),
            probed_at=int(time.time()*1000))
    except ImportError:
        return dict(ok=False, code="probe_unavailable", error="The managed runtime helper is unavailable.")
    except Exception:
        return dict(ok=False, code="source_probe_failed", error="Source probing failed without trusted observations.")
    finally:
        _SLOTS.release()
