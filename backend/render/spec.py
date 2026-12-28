"""Immutable source-compatible render requests; no simulated export readiness."""
from __future__ import annotations
import copy
import hashlib
import json
import math
from fractions import Fraction
from .context import canonicalize
from .hooks import clip_length

ASPECTS = {"16:9": (1280, 720), "9:16": (720, 1280), "1:1": (960, 960), "4:5": (864, 1080)}
# Delivery kinds (ProRes master, MP4 share) render at 1080 lines; the panel preview and
# the WebM review copy keep the 720 base the editor composes on.
DELIVERY_ASPECTS = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080), "4:5": (1080, 1350)}
RESOLUTIONS = (480, 720, 1080, 1440, 2160)


def output_size(aspect, kind, resolution=0):
    """Frame size for an aspect; ``resolution`` is the short side in lines (480 … 2160, 0 = default)."""
    width, height = (DELIVERY_ASPECTS if kind in DELIVERY_KINDS else ASPECTS)[aspect]
    if not resolution:
        return width, height
    if isinstance(resolution, str) and resolution.isdigit():
        resolution = int(resolution)
    if resolution not in RESOLUTIONS:
        raise ValueError("Choose an export resolution of 480, 720, 1080, 1440 or 2160 lines.")
    factor = resolution / min(width, height)
    even = lambda v: max(2, int(round(v * factor / 2)) * 2)
    return even(width), even(height)
DELIVERY_KINDS = ("prores", "mp4")
CLIP_DEFAULTS = dict(speed=1, volume=1, muted=False, fadeIn=0, fadeOut=0, opacity=1,
    scale=1, x=0, y=0, rot=0, flip=False, fit="contain", exp=1, con=1, sat=1, temp=0,
    blend="source-over", effect="none", trans="none", transDur=.5, transOut="none", transOutDur=.5)
SK = ("clips", "markers", "inPt", "outPt", "vMode", "target", "ga", "lanes", "aspect")

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False).encode("utf-8")).hexdigest()

def number(value, label, minimum=None):
    if isinstance(value, bool):
        raise ValueError(label + " must be a finite number.")
    n = float(value)
    if not math.isfinite(n) or (minimum is not None and n < minimum):
        raise ValueError(label + " is outside its supported range.")
    return n

def wished_rate(fps):
    """A chosen frame rate as an exact fraction (29.97 means 30000/1001), or None for the recording's own."""
    try:
        rate = None if isinstance(fps, bool) else Fraction(str(fps or 0))
    except (ValueError, ZeroDivisionError):
        rate = None
    if rate == 0:
        return None
    if rate is None or not 1 <= rate <= 240:
        raise ValueError("The frame rate goes from 1 to 240 frames a second, or 0 for the recording's own.")
    from ..retime.rates import STANDARD
    return STANDARD.get(str(fps), rate)

def wished_bitrate(bitrate, kind):
    """A chosen average video bitrate in bits a second; 0 keeps the best quality."""
    try:
        value = -1 if isinstance(bitrate, bool) else Fraction(str(bitrate or 0))
    except (ValueError, ZeroDivisionError):
        value = -1
    if value == 0:
        return 0
    if not 100000 <= value <= 400000000 or value != int(value):
        raise ValueError("The video bitrate goes from 100000 to 400000000 bits a second, or 0 for the best quality.")
    if kind != "mp4":
        raise ValueError("Only an MP4 export takes a video bitrate. Choose MP4, or 0 for the best quality.")
    return int(value)

def make_request(project, sequence_id, kind, render_context=None, resolution=0, fps=0, video_bitrate=0):
    wish, bitrate = wished_rate(fps), wished_bitrate(video_bitrate, kind)
    video = project.get("video") or {}
    # With the live values of the open video; nested videos, adjustment clips and detached sound as plain clips.
    from ..edit.ops import resolved
    seq = resolved(video, sequence_id)
    if not seq:
        raise ValueError("Sequence not found.")
    aspect = seq.get("aspect", "16:9")
    if aspect not in ASPECTS:
        raise ValueError("Choose a supported aspect ratio.")
    clips = seq.get("clips") or []
    if not isinstance(clips, list) or not clips:
        raise ValueError("Add clips before exporting.")
    media = {m["id"]: copy.deepcopy(m) for m in video.get("media", [])
             if isinstance(m, dict) and m.get("id")}
    selected, ends, native = {}, [], set()
    for raw in clips:
        if not isinstance(raw, dict):
            raise ValueError("Every clip must be an object.")
        c = {**CLIP_DEFAULTS, **raw}
        start = number(c.get("start"), "Clip start", 0)
        speed = number(c["speed"], "Clip speed", .000001)
        a = number(c.get("in", 0), "Clip in", 0)
        b = number(c.get("out"), "Clip out", 0)
        if b <= a:
            raise ValueError("Clip out must follow its in point.")
        ends.append(start + clip_length({**c, "in": a, "out": b, "speed": speed}))
        mid = c.get("mediaId")
        if mid:
            m = media.get(mid)
            if not m:
                raise ValueError("A clip's media record is missing.")
            if not m.get("asset_ref") and not (m.get("demo") and kind == "webm"):
                raise ValueError("Persist source media as asset references before exporting.")
            if m.get("source_kind") == "linked":
                if m.get("ingest_status") != "ready" or m.get("metadata_verified") is not True:
                    raise ValueError("Wait for original linked-media ingest before exporting.")
                if (not m.get("linked_source_id") or not isinstance(m.get("source_stat"), dict)
                        or m.get("asset_ref") != m.get("linked_source_id")
                        or m.get("asset_ref") == m.get("proxy_asset_ref")
                        or not isinstance(m.get("sha256"), str) or len(m["sha256"]) != 64):
                    raise ValueError("Linked export requires verified original identity, never its preview proxy.")
            m.pop("url", None)
            m.pop("blob", None)
            selected[mid] = m
            if m.get("kind") == "video":
                try:
                    fps = Fraction(str(m.get("fps")))
                    if fps <= 0:
                        raise ValueError()
                    native.add(str(fps))
                except (ValueError, ZeroDivisionError):
                    if kind in ("prores", "mp4"):
                        raise ValueError("Probe each source video's rational FPS before native export.")
    a = number(seq["inPt"], "Range in", 0) if seq.get("inPt") is not None else 0
    b = number(seq["outPt"], "Range out", 0) if seq.get("outPt") is not None else max(ends)
    if b <= a or b > max(ends) + .000001:
        raise ValueError("Export range must lie within the timeline.")
    from ..retime.rates import STRICT, name, output_rate
    # The WebM review copy stays at 30 fps unless this video has a rate of its own.
    rate = str(wish) if wish and kind not in STRICT else output_rate(native if kind in DELIVERY_KINDS else (), seq.get("fps") or "", kind)
    if wish and Fraction(rate) != wish:
        if native:
            raise ValueError("Epic wants the trailer at the rate it was recorded at: " + name(rate) + " fps. Leave the frame rate at 0, or export an MP4.")
        rate = str(wish)
    width, height = output_size(aspect, kind, resolution)
    output = dict(container="webm", fps=rate, width=width, height=height,
        video_bitrate=8000000, chunk_ms=250,
        mime_candidates=["video/webm;codecs=vp9,opus", "video/webm;codecs=vp8,opus", "video/webm"])
    if kind == "prores":
        output = dict(container="mov", video_codec="prores", encoder="prores_ks", profile=3,
            codec_tag="apch", pixel_format="yuv422p10le", fps=rate,
            fps_mode="passthrough", width=width, height=height,
            audio_codec="pcm_s16le", channels=2, master=True)
    elif kind == "mp4":
        # Shareable H.264/AAC delivery (social posts, Discord, previews). Epic's Discover
        # trailer master stays ProRes MOV; this is the same timeline in an MP4 everyone plays.
        output = dict(container="mp4", video_codec="h264", pixel_format="yuv420p",
            fps=rate, fps_mode="passthrough", width=width, height=height,
            audio_codec="aac", channels=2, master=False,
            loudness=dict(integrated=-14, true_peak=-1.5, lra=11))
        if bitrate:
            output["video_bitrate"] = bitrate
    request = dict(schema_version=1, sequence=seq, media=list(selected.values()),
        range=dict(start=a, end=b, duration=b-a), output=output,
        composition=dict(renderer="source-canvas", reverse_visible_lanes=True,
            hidden_lane_audio=True, source_clip_defaults=CLIP_DEFAULTS,
            adjacent_transition_tolerance=.05),
        source=dict(project_id=project["id"], sequence_id=sequence_id, revision=project["revision"]))
    context = canonicalize(render_context, seq)
    if context is not None:
        request["render_context"] = context
    request["sha256"] = digest(request)
    if len(json.dumps(request, allow_nan=False).encode("utf-8")) > 700000:
        raise ValueError("The immutable render snapshot is too large; reduce sequence metadata.")
    return request
