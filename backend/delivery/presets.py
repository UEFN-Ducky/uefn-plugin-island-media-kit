"""Output presets (Ducky defaults, not platform rules) and the bitrate that fits a size limit."""
from __future__ import annotations

from copy import deepcopy
import math

from ..render.spec import ASPECTS, DELIVERY_KINDS, output_size

SOURCE = "Ducky default"
RESERVE = .95  # 5 % of the size limit is kept back for the container
MIN_VIDEO_BITRATE = 300000

_MP4 = dict(kind="mp4", container="mp4", video_codec="h264", pixel_format="yuv420p", audio_codec="aac",
            audio_bitrate=160000, audio_rate=48000, channels=2, alpha=False)
_MASTER = dict(kind="prores", container="mov", video_codec="prores", profile="422hq", codec_tag="apch",
               pixel_format="yuv422p10le", audio_codec="pcm_s16le", audio_bitrate=1536000, audio_rate=48000,
               channels=2, alpha=False)


def _preset(ident, label, width, height, aspect, base, **more):
    return dict(base, id=ident, label=label, width=width, height=height, aspect=aspect, fps="source",
                color="bt709", source=SOURCE, stems=False, max_bytes=0, **more)


PRESETS = {p["id"]: p for p in (
    _preset("landscape_1080", "Landscape 1080p", 1920, 1080, "16:9", _MP4),
    _preset("landscape_4k", "Landscape 4K", 3840, 2160, "16:9", _MP4),
    _preset("vertical", "Vertical", 1080, 1920, "9:16", _MP4),
    _preset("feed_portrait", "Feed portrait", 1080, 1350, "4:5", _MP4),
    _preset("square", "Square", 1080, 1080, "1:1", _MP4),
    _preset("tall_pin", "Tall pin", 1000, 1500, "2:3", _MP4),
    _preset("cinematic", "Cinematic", 1920, 804, "custom", _MP4),
    _preset("edit_master", "Edit master", 1920, 1080, "16:9", _MASTER),
    _preset("edit_master_stems", "Edit master with stems", 1920, 1080, "16:9", _MASTER),
    _preset("transparent", "Transparent graphics", 1920, 1080, "16:9", dict(_MASTER, kind="prores4444",
        profile="4444", codec_tag="ap4h", pixel_format="yuva444p10le", alpha=True)),
    _preset("message", "Small file for messages", 1280, 720, "16:9", dict(_MP4, audio_bitrate=128000)),
    _preset("review", "Review copy", 1280, 720, "16:9", dict(_MP4, kind="webm", container="webm",
        video_codec="vp9", audio_codec="opus")),
    # Epic's own pair: the same file format, but apart from the generic master and from each other.
    _preset("epic_discover", "Discover trailer", 1920, 1080, "16:9", _MASTER, place="epic_discover"),
    _preset("epic_gameplay", "Gameplay video", 1920, 1080, "16:9", _MASTER, place="epic_gameplay"),
)}
PRESETS["edit_master_stems"]["stems"] = True
PRESETS["message"]["max_bytes"] = 20 * 1000 * 1000


def exportable(preset):
    """True when today's exporter makes this exact file; the rest are plans it must refuse."""
    if preset["kind"] not in DELIVERY_KINDS + ("webm",) or preset["aspect"] not in ASPECTS or preset["stems"]:
        return False
    try:
        size = output_size(preset["aspect"], preset["kind"], min(preset["width"], preset["height"]))
    except ValueError:
        return False
    return size == (preset["width"], preset["height"]) and not preset["max_bytes"]


def size_budget(max_bytes, seconds, audio_bitrate=160000, width=1920, height=1080, fps=30):
    """Video bits/s that keep a file under ``max_bytes``: floor(8 * bytes * 0.95 / seconds - audio)."""
    values = [float(v) for v in (max_bytes, seconds, audio_bitrate, width, height, fps)]
    if not all(math.isfinite(v) for v in values) or min(values[:2] + values[3:]) <= 0 or values[2] < 0:
        raise ValueError("Size, length, frame size and frame rate must be positive numbers.")
    max_bytes, seconds, audio_bitrate, width, height, fps = values
    video = math.floor(8 * max_bytes * RESERVE / seconds - audio_bitrate)
    # Under about 0.04 bits a pixel H.264 falls apart on game footage.
    floor = max(MIN_VIDEO_BITRATE, int(width * height * fps * .04))
    fits = video >= floor
    out = dict(ok=True, video_bitrate=max(0, video), audio_bitrate=int(audio_bitrate), max_bytes=int(max_bytes),
               quality_ok=fits, estimate=True)
    if not fits:
        out["longest_s"] = math.floor(8 * max_bytes * RESERVE / (floor + audio_bitrate) * 10) / 10
        out["advice"] = "Too small for this picture: cut to %g s or choose a smaller frame." % out["longest_s"]
    return out


def get(preset_id, **changes):
    """A preset with custom values laid over it (width, height, fps, video_bitrate, max_bytes ...)."""
    if preset_id not in PRESETS:
        raise ValueError("Unknown preset. Choose one of: " + ", ".join(PRESETS) + ".")
    preset = deepcopy(PRESETS[preset_id])
    allowed = {"width", "height", "fps", "video_bitrate", "audio_bitrate", "max_bytes", "stems"}
    changes = {k: v for k, v in changes.items() if v is not None}
    if set(changes) - allowed:
        raise ValueError("A preset can change: " + ", ".join(sorted(allowed)) + ".")
    for side in ("width", "height"):
        if side in changes:
            value = changes[side]
            if isinstance(value, bool) or not isinstance(value, int) or not 16 <= value <= 8192 or value % 2:
                raise ValueError("Width and height must be even whole numbers from 16 to 8192.")
    preset.update(changes)
    if {"width", "height"} & set(changes):
        w, h = preset["width"], preset["height"]
        preset["aspect"] = next((a for a in list(ASPECTS) + ["2:3"]
            if abs(w / h / (int(a.split(":")[0]) / int(a.split(":")[1])) - 1) < .002), "custom")
    return dict(preset, exportable=exportable(preset))


def listing():
    return [get(ident) for ident in PRESETS]
