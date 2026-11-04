"""What an agent gets back from an imk_* tool: the same answer without the bulk.

Panel RPCs and workflow nodes keep full documents; only the MCP tool registered through
``agent_api(api).tool`` passes its result through ``compact``. Measured on a 41-clip project:
imk_timeline_get answered 59 KB (every sequence, every media row with frame refs and hashes,
every clip with ~25 fields at their defaults) and edits echoed the whole project back.

Paths agents already use stay where they were: ``item.id``, ``item.revision``,
``item.video.seqCur``, ``item.video.seqs[].id``, ``item.video.media[].id``, ``item.clips[]``
with ``id/mediaId/track/start/in/out`` and every field that differs from the clip defaults
(a clip without ``speed`` plays at 1). Ids, revisions, job ids, statuses, errors and output
paths are never dropped.
"""
from __future__ import annotations

import functools
import inspect

from ..edit.presets import CLIP0

# Bookkeeping nobody acts on: integrity hashes, preview asset refs, probe provenance,
# worker leases and timestamps.
NOISE = frozenset((
    "frame_refs", "frame_samples", "wave_ref", "sha256", "metadata_sha256", "preview_sha256", "source_stat",
    "probe_version", "probed_at", "metadata_origin", "preview_origin", "scene_origin", "decode_verified",
    "metadata_verified", "linked_source_id", "hue", "worker", "lease_until", "attempt_token", "executor",
    "heartbeat", "checked_at", "timebase", "nativeFPS", "proxy_asset_ref", "schema_version", "created",
    "updated", "observations", "team_chunks", "proxy_attempts",
))
# Inside a project document only: the artwork state (imk_artwork_* answer it) and render bookkeeping.
PROJECT_NOISE = frozenset(("thumbs", "variants", "policy", "preview", "exports"))
LANE_DEFAULTS = dict(hide=False, lock=False, mute=False)


def _is_project(d):
    return isinstance(d.get("video"), dict) and "seqs" in d["video"] and "id" in d


def _is_video(d):
    return "seqs" in d and isinstance(d.get("seqs"), list) and "lanes" in d


def _is_clip(d):
    return "track" in d and "start" in d and ("mediaId" in d or d.get("kind") == "text")


def _is_media(d):
    return "kind" in d and ("asset_ref" in d or "mime" in d) and "id" in d and "track" not in d


TEXT_DEFAULTS = dict(glow=False, outline=0, outlineColor="var(--bg)", align="center")


def clip(c):
    text = c.get("kind") == "text"
    return {k: v for k, v in c.items() if k not in NOISE and v is not None and not (k in CLIP0 and CLIP0[k] == v)
            and not (text and k in TEXT_DEFAULTS and TEXT_DEFAULTS[k] == v)}


def media(m, listed=True):
    out = {k: v for k, v in m.items() if k not in NOISE and v is not None}
    if listed and isinstance(out.get("scenes"), list):
        out["scenes"] = len(out["scenes"])  # imk_media_get answers the rows themselves
    return out


def lane(l):
    return {k: v for k, v in l.items() if not (k in LANE_DEFAULTS and LANE_DEFAULTS[k] == v)}


def sequence(s, with_clips=True):
    out = {k: v for k, v in s.items() if k not in ("clips", "lanes", "ga") and k not in NOISE and k not in PROJECT_NOISE}
    clips = s.get("clips") or []
    if with_clips:
        out["lanes"] = [lane(l) for l in s.get("lanes") or []]
        out["clips"] = [clip(c) for c in clips]
    else:
        out["clip_count"] = len(clips)
        ends = [float(c.get("start", 0)) + (float(c.get("out", 0)) - float(c.get("in", 0))) / float(c.get("speed") or 1)
                for c in clips if isinstance(c, dict)]
        out["duration"] = round(max(ends, default=0.), 3)
    return out


def video(v, sequence_id=""):
    """A project's video document: sequences as a short list; with sequence_id, that
    sequence in full (its lanes and clips at the top, as imk_timeline_get always had)."""
    seqs = [s for s in v.get("seqs") or [] if isinstance(s, dict)]
    current = sequence_id or v.get("seqCur")
    out = dict(seqCur=v.get("seqCur"), seqs=[sequence(s, with_clips=False) for s in seqs],
               media=[media(m) for m in v.get("media") or [] if isinstance(m, dict)])
    if sequence_id:
        chosen = next((s for s in seqs if s.get("id") == current), None)
        if chosen is not None:
            out.update(sequence(chosen))
            # The timeline names only the media its clips use (imk_media_list has the rest).
            used = {c.get("mediaId") for c in chosen.get("clips") or [] if isinstance(c, dict)}
            out["media"] = [dict((k, m[k]) for k in ("id", "name", "kind", "duration", "w", "h", "has_audio") if m.get(k) is not None)
                            for m in v.get("media") or [] if isinstance(m, dict) and m.get("id") in used]
            out["media_count"] = len(v.get("media") or [])
    return out


def project(d, sequence_id=""):
    out = {k: v for k, v in d.items() if k not in NOISE and k not in PROJECT_NOISE and k != "video"}
    out["video"] = video(d["video"], sequence_id)
    return out


def _walk(value, depth=0):
    if depth > 12:
        return value
    if isinstance(value, list):
        return [_walk(v, depth + 1) for v in value]
    if not isinstance(value, dict):
        return value
    if _is_project(value):
        return project(value)
    if _is_video(value):
        return video(value)
    if _is_clip(value):
        return clip(value)
    if _is_media(value):
        return media(value, listed=False)
    out = {}
    for k, v in value.items():
        if k in NOISE:
            continue
        if k == "request" and isinstance(v, dict) and ("output" in v or "sequence" in v):
            continue  # a render job's frozen request: imk_render_get answers it when needed
        out[k] = _walk(v, depth + 1)
    return out


def compact(name, result, args=None):
    """The agent's copy of ``result`` from tool ``name`` called with ``args``."""
    if not isinstance(result, dict):
        return result
    try:
        args = args or {}
        if name == "imk_timeline_get" and isinstance(result.get("item"), dict) and _is_video(result["item"]):
            out = {k: _walk(v) for k, v in result.items() if k != "item" and k not in NOISE}
            out["item"] = video(result["item"], args.get("sequence_id") or result["item"].get("seqCur") or "")
            return out
        if name == "imk_project_get" and isinstance(result.get("item"), dict) and _is_project(result["item"]):
            out = {k: _walk(v) for k, v in result.items() if k != "item" and k not in NOISE}
            out["item"] = project(result["item"])
            return out
        return _walk(result)
    except Exception:
        return result  # never lose an answer to a shape this module did not expect


def _wrap(fn, name):
    if inspect.iscoroutinefunction(fn):
        @functools.wraps(fn)
        async def run_async(*args, **kwargs):
            return compact(name, await fn(*args, **kwargs), kwargs)
        return run_async

    @functools.wraps(fn)
    def run(*args, **kwargs):
        return compact(name, fn(*args, **kwargs), kwargs)
    return run


class _AgentApi:
    """The plugin api with ``tool`` registering a compacting copy for agents; the function the
    decorator hands back (and the panel RPC registered with it) stays the full one."""

    def __init__(self, api):
        object.__setattr__(self, "_api", api)

    def __getattr__(self, name):
        return getattr(self._api, name)

    def __setattr__(self, name, value):
        setattr(self._api, name, value)

    def tool(self, fn=None, **options):
        name = options.get("name")

        def decorate(f):
            register = self._api.tool(**options)
            register(_wrap(f, name or f.__name__))
            return f
        return decorate(fn) if fn is not None else decorate


def agent_api(api):
    return api if isinstance(api, _AgentApi) else _AgentApi(api)
