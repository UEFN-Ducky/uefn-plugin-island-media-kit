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

def make_request(project, sequence_id, kind, render_context=None, resolution=0):
    video = project.get("video") or {}
    seqs = video.get("seqs") or []
    seq = next((s for s in seqs if isinstance(s, dict) and s.get("id") == sequence_id), None)
    if not seq:
        raise ValueError("Sequence not found.")
    seq = copy.deepcopy(seq)
    # The active sequence has unsaved live SK values in source-compatible video.
    if video.get("seqCur") == sequence_id:
        seq.update({k: copy.deepcopy(video[k]) for k in SK if k in video})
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
    if kind in ("prores", "mp4") and not native:
        # Stills, text and music only: there is no source rate to keep, so deliver at 30 fps.
        native.add("30")
    if kind in ("prores", "mp4") and len(native) != 1:
        raise ValueError("These clips were recorded at different frame rates (" + ", ".join(sorted(native)) +
            " fps). Use recordings with one frame rate in a sequence, or export WebM.")
    width, height = output_size(aspect, kind, resolution)
    output = dict(container="webm", fps="30", width=width, height=height,
        video_bitrate=8000000, chunk_ms=250,
        mime_candidates=["video/webm;codecs=vp9,opus", "video/webm;codecs=vp8,opus", "video/webm"])
    if kind == "prores":
        output = dict(container="mov", video_codec="prores", encoder="prores_ks", profile=3,
            codec_tag="apch", pixel_format="yuv422p10le", fps=next(iter(native)),
            fps_mode="passthrough", width=width, height=height,
            audio_codec="pcm_s16le", channels=2, master=True)
    elif kind == "mp4":
        # Shareable H.264/AAC delivery (social posts, Discord, previews). Epic's Discover
        # trailer master stays ProRes MOV; this is the same timeline in an MP4 everyone plays.
        output = dict(container="mp4", video_codec="h264", pixel_format="yuv420p",
            fps=next(iter(native)), fps_mode="passthrough", width=width, height=height,
            audio_codec="aac", channels=2, master=False,
            loudness=dict(integrated=-14, true_peak=-1.5, lra=11))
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
