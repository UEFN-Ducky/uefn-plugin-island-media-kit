"""Read back immutable asset chunks before accepting renderer completion."""
from __future__ import annotations
import copy
import hashlib
import math
import re
from fractions import Fraction

CHUNK_LIMIT = 8 * 1024 * 1024
PATH = re.compile(r"[a-z0-9][a-z0-9._/-]{0,255}")
HASH = re.compile(r"[a-f0-9]{64}")

def inspect_asset(data, asset_id, project_id, cancel=None):
    asset = data.get("asset." + asset_id)
    if not isinstance(asset, dict) or asset.get("id") != asset_id:
        raise ValueError("Rendered asset manifest not found.")
    if asset.get("project_id") != project_id:
        raise ValueError("Rendered asset belongs to another project.")
    chunks = asset.get("chunks")
    if not isinstance(chunks, list) or not chunks or len(chunks) > 4096:
        raise ValueError("Rendered asset needs a bounded nonempty chunk manifest.")
    whole, size, head, seen = hashlib.sha256(), 0, b"", set()
    for chunk in chunks:
        if cancel and cancel():
            raise ValueError("Artifact inspection was cancelled.")
        if not isinstance(chunk, dict):
            raise ValueError("Invalid artifact chunk.")
        path = str(chunk.get("path") or "")
        if not PATH.fullmatch(path) or ".." in path or path in seen:
            raise ValueError("Invalid or duplicate artifact chunk path.")
        seen.add(path)
        sha = str(chunk.get("sha256") or "")
        if not HASH.fullmatch(sha):
            raise ValueError("Artifact chunk checksum is missing.")
        raw = data.get_file(path)
        if not isinstance(raw, bytes) or not 0 < len(raw) <= CHUNK_LIMIT:
            raise ValueError("Artifact chunk bytes are missing or exceed 8 MiB.")
        if len(raw) != chunk.get("size") or hashlib.sha256(raw).hexdigest() != sha:
            raise ValueError("Artifact chunk bytes differ from their manifest.")
        whole.update(raw)
        size += len(raw)
        if len(head) < 64:
            head += raw[:64-len(head)]
    sha = whole.hexdigest()
    if size != asset.get("size") or sha != asset.get("sha256"):
        raise ValueError("Rendered artifact size or checksum does not match stored bytes.")
    if size < 64:
        raise ValueError("Rendered artifact is empty or truncated.")
    return copy.deepcopy(asset), dict(size=size, sha256=sha, header_hex=head.hex())

def verify_output(core, asset, integrity, request, cancel=None):
    # Adapter is installed by the root only after a real decoder runtime is tested.
    # A caller's asserted codec/proof is deliberately never trusted.
    verifier = getattr(core, "inspect_render_artifact", None)
    if not callable(verifier):
        return dict(ok=False, code="verification_unavailable",
            error="Stored bytes are intact, but a trusted media decoder is not available.")
    if cancel and cancel():
        return dict(ok=False, code="cancelled", error="Artifact verification was cancelled.")
    probe = verifier(copy.deepcopy(asset), copy.deepcopy(request), cancel=cancel)
    if isinstance(probe, dict) and probe.get("ok") is False:
        return probe
    if not isinstance(probe, dict) or probe.get("ok") is not True or probe.get("decoded") is not True:
        return dict(ok=False, code="artifact_invalid", error="The stored artifact failed actual media decoding.")
    if probe.get("sha256") != integrity["sha256"] or probe.get("size") != integrity["size"]:
        return dict(ok=False, code="artifact_invalid", error="Decoder proof does not identify the stored bytes.")
    spec = request["output"]
    errors = []
    for field in ("container", "width", "height"):
        if probe.get(field) != spec[field]:
            errors.append(field)
    try:
        fps = Fraction(str(probe.get("fps")))
        expected = Fraction(spec["fps"])
        if fps != expected:
            errors.append("fps")
        duration = float(probe.get("duration"))
        if not math.isfinite(duration) or abs(duration-request["range"]["duration"]) > max(.1, 2/float(expected)):
            errors.append("duration")
        frames = int(probe.get("decoded_frames", 0))
        if frames < 1:
            errors.append("decoded_frames")
    except (TypeError, ValueError, ZeroDivisionError):
        errors.append("timing")
    if spec["container"] == "mov":
        for field, value in (("video_codec", "prores"), ("codec_tag", "apch"),
                             ("pixel_format", "yuv422p10le"), ("audio_codec", "pcm_s16le"), ("channels", 2)):
            if probe.get(field) != value:
                errors.append(field)
        if probe.get("decoded_audio_samples", 0) <= 0:
            errors.append("decoded_audio_samples")
    elif spec["container"] == "mp4":
        for field, value in (("video_codec", "h264"), ("pixel_format", "yuv420p"),
                             ("audio_codec", "aac"), ("channels", 2)):
            if probe.get(field) != value:
                errors.append(field)
        if probe.get("decoded_audio_samples", 0) <= 0:
            errors.append("decoded_audio_samples")
    elif probe.get("video_codec") not in ("vp8", "vp9"):
        errors.append("video_codec")
    if errors:
        return dict(ok=False, code="artifact_invalid",
            error="Rendered media does not meet the frozen output specification.", mismatches=errors,
            measured={k: probe.get(k) for k in ("container", "width", "height", "fps", "duration",
                "video_codec", "codec_tag", "pixel_format", "audio_codec", "channels",
                "decoded_frames", "decoded_audio_samples", "timing")})
    clean = {k: probe.get(k) for k in ("container", "width", "height", "fps", "duration",
        "video_codec", "codec_tag", "pixel_format", "audio_codec", "channels",
        "decoded_frames", "decoded_audio_samples", "decoder", "decoder_version")}
    return dict(ok=True, proof=dict(**integrity, media=clean, decoded=True))
