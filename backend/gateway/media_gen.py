"""Video and music makers that provider plugins register with the host (media_generators(kind)).

A registered row is ``{plugin_id, kind, fn, label, paid?, cost?, estimate?, models?}``; ``fn(prompt, **options)``
returns ``{path|b64, mime}``. The host lists only enabled providers whose saved key exists.
"""
from __future__ import annotations
import asyncio
import base64
import hashlib
import io
import uuid
import wave
from pathlib import Path

from .. import media

KINDS = ("video", "music")
MIME_PREFIX = {"video": "video/", "music": "audio/", "image": "image/"}


def _registry(kind):
    from backend.uefn_plugins.host import media_generators
    return media_generators(kind)


def _paid(row):
    return row.get("paid", True) is not False


def providers(kind):
    """Picker rows: never the callable or a credential."""
    return [dict(id=r["plugin_id"], provider=r["plugin_id"], kind=kind, label=str(r.get("label") or r["plugin_id"]),
                 models=list(r.get("models") or []), paid=_paid(r), available=True) for r in _registry(kind)]


def listing():
    out = {}
    for kind in KINDS:
        try:
            out[kind + "_gateways"] = providers(kind)
        except ImportError:  # hosts older than register_media_generator
            out[kind + "_gateways"] = []
    return out


def cost_of(row, prompt, options):
    """The provider's own price when it declares one; never a paid call."""
    estimate = row.get("estimate")
    if callable(estimate):
        try:
            return estimate(prompt, **options)
        except Exception as exc:
            return "unknown (" + str(exc)[:200] + ")"
    return row.get("cost") or "unknown: the provider bills each generation"


def result_bytes(made, kind):
    if not isinstance(made, dict):
        raise ValueError("The provider returned no media.")
    mime = str(made.get("mime") or "").strip().lower()
    if not mime.startswith(MIME_PREFIX[kind]):
        raise ValueError("The provider returned " + (mime or "no media type") + ", not " + kind + ".")
    if made.get("b64"):
        raw = base64.b64decode(made["b64"], validate=True)
    elif made.get("path"):
        raw = Path(made["path"]).read_bytes()
    else:
        raise ValueError("The provider returned only a link; Media Kit keeps files it can read on this PC.")
    if not raw:
        raise ValueError("The provider returned an empty file.")
    name = Path(str(made.get("path") or "")).name or (kind + "." + mime.split("/", 1)[1])
    return raw, mime, name[:120]


def _retry(fn, core, pid, **kw):
    result = {}
    for _attempt in range(3):
        result = fn(project_id=pid, expected_revision=(core.get_project(pid) or {}).get("revision"), **kw)
        if result.get("ok") or result.get("code") != "revision_conflict":
            break
    return result


def store(actions, core, project_id, raw, mime, name, extra):
    """Keep the bytes as a media row (same asset path music and voice-over use); returns the media id."""
    pid = core.safe_id(project_id)
    sha = hashlib.sha256(raw).hexdigest()
    begun = actions["imk_asset_begin"](project_id=pid, name=name, mime=mime, size=len(raw), sha256=sha)
    if not begun.get("ok"):
        raise ValueError(begun.get("error") or "The file could not be stored.")
    aid = begun["item"]["id"]
    for index, start in enumerate(range(0, len(raw), media.CHUNK_BYTES)):
        part = raw[start:start + media.CHUNK_BYTES]
        put = actions["imk_asset_putchunk"](asset_id=aid, index=index, b64=base64.b64encode(part).decode("ascii"),
                                            sha256=hashlib.sha256(part).hexdigest())
        if not put.get("ok"):
            raise ValueError(put.get("error") or "The file could not be stored.")
    done = actions["imk_asset_commit"](asset_id=aid)
    if not done.get("ok"):
        raise ValueError(done.get("error") or "The file could not be stored.")
    duration = 5.
    if mime in ("audio/wav", "audio/x-wav"):
        try:
            with wave.open(io.BytesIO(raw)) as w:
                duration = w.getnframes() / w.getframerate()
        except Exception:
            pass
    mid = uuid.uuid4().hex[:12]
    fields = dict(asset_ref=aid, name=name, kind=mime.split("/")[0], duration=round(duration, 3), hue=200, **extra)
    added = _retry(actions["imk_media_put"], core, pid, media_id=mid, fields=fields)
    if not added.get("ok"):
        raise ValueError(added.get("error") or "The file could not be added to the project.")
    if "imk_media_probe" in actions:  # real duration and size; a failed probe keeps the row
        _retry(actions["imk_media_probe"], core, pid, media_id=mid)
    return mid


async def generate(kind, prompt, gateway_id, confirm, options, project_id, core, actions):
    """Run one registered maker. A paid one first answers {needs_confirm, cost} and makes nothing."""
    rows = _registry(kind)
    row = next((r for r in rows if gateway_id in ("", r["plugin_id"])), None)
    if row is None:
        return dict(ok=False, code="gateway_unavailable",
                    error="No connected " + kind + " provider" + (" '" + gateway_id + "'" if gateway_id else "")
                    + ". Install one (Higgsfield makes video) and save its key in Settings.",
                    available=[r["plugin_id"] for r in rows])
    options = {k: v for k, v in options.items() if v not in ("", 0, None)}
    base = dict(kind=kind, gateway_id=row["plugin_id"], label=str(row.get("label") or row["plugin_id"]))
    if _paid(row) and not confirm:
        return dict(ok=False, needs_confirm=True, code="spend_confirmation_required", cost=cost_of(row, prompt, options),
                    error="This is a paid call: show the cost, ask the person, then call again with confirm=true.", **base)
    if _paid(row):
        options["confirm_spend"] = True
    try:
        made = await asyncio.to_thread(row["fn"], prompt, **options)
        raw, mime, name = result_bytes(made, kind)
        mid = store(actions, core, project_id, raw, mime, name, {})
    except Exception as exc:
        error = str(exc)[:300] or "The provider failed."
        if _paid(row) and getattr(exc, "charged", None) is not False:
            error += " It may have been billed: check the provider's history before trying again."
        return dict(ok=False, code="gateway_generation_failed", error=error, may_have_paid=_paid(row), **base)
    core.emit("imk_gateway_result", dict(project_id=project_id, gateway_id=row["plugin_id"], media_id=mid, kind=kind))
    return dict(ok=True, state="media_added", media_id=mid, mime=mime, **base)
