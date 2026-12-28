"""A project for the panel in one call: the document, direct links to its stored pictures and sounds,
and where its linked videos play from.

Stored bytes used to cross to the panel as base64 in 512 KiB messages, each slice re-reading and
re-hashing its whole chunk, plus one call per linked video: a project with a dozen pictures took about
ninety calls to open. Now each stored file is checked once, kept as a plain file on this PC under its
own SHA-256, and the panel shows it through api.media_url like it already plays videos. The panel falls
back to the old calls when it can't reach those links (a phone, an unknown file type).
"""
from __future__ import annotations

import hashlib
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .linked import _part_for, _replace

EXT = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp", "image/gif": ".gif",
       "audio/wav": ".wav", "audio/x-wav": ".wav", "audio/mpeg": ".mp3", "audio/mp3": ".mp3", "audio/ogg": ".ogg",
       "audio/mp4": ".m4a", "audio/x-m4a": ".m4a", "audio/flac": ".flac", "audio/x-flac": ".flac",
       "video/mp4": ".mp4", "video/webm": ".webm", "video/quicktime": ".mov"}
BUDGET = .8        # seconds the open waits for pictures nobody looks at yet; the rest come right after
WORKERS = 6
CACHE_BYTES = 4 * 1024 ** 3
THUMB_WIDTH = 320


def refs_in(value, out):
    """Every stored (not linked) asset a value shows, in order: artwork, frame samples, waveforms."""
    if isinstance(value, list):
        for v in value:
            refs_in(v, out)
    elif isinstance(value, dict):
        if isinstance(value.get("asset_ref"), str) and value.get("source_kind") != "linked":
            out.setdefault(value["asset_ref"])
        for k, v in value.items():
            if k == "frame_refs" and isinstance(v, list):
                for ref in v:
                    if isinstance(ref, str):
                        out.setdefault(ref)
            elif k == "wave_ref" and isinstance(v, str):
                out.setdefault(v)
            elif isinstance(v, (dict, list)):
                refs_in(v, out)
    return out


def wanted(project):
    """(first, later): what the first screen shows, and what can follow a moment after it."""
    thumbs = dict(project.get("thumbs") or {})
    variants = [thumbs.pop("variants", None), project.get("variants")]
    media = (project.get("video") or {}).get("media") or []
    first = refs_in(thumbs, {})
    refs_in(project.get("preview"), first)
    for row in media:
        refs_in({k: row.get(k) for k in ("frame_refs", "wave_ref")}, first)
    later = refs_in([media, variants], {})
    return list(first), [ref for ref in later if ref not in first]


def build(api, core, actions):
    data = api.data
    known, guard = {}, threading.Lock()   # (scope, asset id) -> (path, mime, size): a ready asset never changes
    pruned = [0.]

    def scope_key():
        scope = data.scope()
        return (scope.get("kind"), scope.get("spaceId") or scope.get("teamId"))

    def folder():
        return Path(api.local_dir("stored"))

    def stored_file(aid, scope):
        """The asset as a file on this PC, written once and checked while writing. None: no such type
        or a linked original. ValueError: its bytes are not here or are damaged."""
        hit = known.get((scope, aid))
        if hit and hit[0].is_file():
            return hit
        asset = data.get("asset." + core.safe_id(aid))
        if not isinstance(asset, dict) or asset.get("status") != "ready":
            raise ValueError("Asset is unavailable in the selected scope.")
        ext = EXT.get(asset.get("mime"))
        if asset.get("storage") == "linked" or not ext or not asset.get("chunks") or not asset.get("sha256"):
            return None
        size = int(asset.get("size") or 0)
        target = folder() / (asset["sha256"] + ext)
        try:
            ready = target.stat().st_size == size
        except OSError:
            ready = False
        if not ready:
            from . import read_chunk_bytes
            part, whole = _part_for(target), hashlib.sha256()
            try:
                with part.open("wb") as out:
                    for row in sorted(asset["chunks"], key=lambda r: r["index"]):
                        raw = read_chunk_bytes(data, row)
                        if not isinstance(raw, bytes) or len(raw) != row["size"]:
                            raise ValueError("Stored chunk is not on this PC.")
                        whole.update(raw)
                        out.write(raw)
                if whole.hexdigest() != asset["sha256"]:
                    raise ValueError("Stored media integrity check failed.")
                _replace(part, target)
            finally:
                if part.exists():
                    part.unlink()
        hit = (target, asset["mime"], size)
        with guard:
            known[(scope, aid)] = hit
        return hit

    def link(aid, scope):
        hit = stored_file(aid, scope)
        url = api.media_url(str(hit[0])) if hit else ""
        return dict(url=url, mime=hit[1], size=hit[2]) if url else None

    def link_many(ids, scope, until=None):
        """links by id, the ids that can't be read here, and the ids left when time ran out."""
        links, missing, left = {}, [], []
        cold = []
        for aid in ids:
            hit = known.get((scope, aid))
            if hit and hit[0].is_file():
                links[aid] = link(aid, scope)
            else:
                cold.append(aid)

        def one(aid):
            if until is not None and time.monotonic() > until:
                return aid, "later"
            try:
                return aid, link(aid, scope)
            except (ValueError, OSError):
                return aid, "missing"
        if cold:
            with ThreadPoolExecutor(max_workers=min(WORKERS, len(cold))) as pool:
                for aid, got in pool.map(one, cold):
                    if got == "later":
                        left.append(aid)
                    elif got == "missing":
                        missing.append(aid)
                    else:
                        links[aid] = got
            prune()
        return {k: v for k, v in links.items() if v}, missing, left

    def prune():
        """Keep the copies under CACHE_BYTES, oldest first; a removed one is written again when shown."""
        now = time.monotonic()
        if pruned[0] and now - pruned[0] < 600:
            return
        pruned[0] = now
        rows = []
        for path in folder().glob("*.*"):
            try:
                st = path.stat()
                rows.append((st.st_mtime, st.st_size, path))
            except OSError:
                continue
        total = sum(size for _, size, _ in rows)
        for _, size, path in sorted(rows, key=lambda r: r[0]):
            if total <= CACHE_BYTES:
                break
            try:
                path.unlink()
                total -= size
            except OSError:
                continue

    def thumb(aid, scope):
        """A small JPEG of a stored picture, for its tile in the media list and on the timeline."""
        hit = stored_file(aid, scope)
        if not hit or not hit[1].startswith("image/"):
            return None
        target = hit[0].with_name(hit[0].stem + "-w%d.jpg" % THUMB_WIDTH)
        if not target.is_file():
            from PIL import Image
            part = _part_for(target)
            try:
                with Image.open(hit[0]) as im:
                    im.draft("RGB", (THUMB_WIDTH * 2, THUMB_WIDTH * 2))
                    im.thumbnail((THUMB_WIDTH, THUMB_WIDTH * 2))
                    flat = Image.new("RGB", im.size, (24, 24, 24))
                    rgba = im.convert("RGBA")
                    flat.paste(rgba, (0, 0), rgba)
                    with part.open("wb") as out:
                        flat.save(out, "JPEG", quality=82)
                _replace(part, target)
            finally:
                if part.exists():
                    part.unlink()
        return api.media_url(str(target)) or None

    def safe(fn):
        def run(*args, **kwargs):
            try:
                return fn(*args, **kwargs)
            except (ValueError, PermissionError) as exc:
                return dict(ok=False, code="invalid_or_unavailable", error=str(exc))
            except Exception:
                return dict(ok=False, code="storage_error", error="The project could not be read. Reload and retry.")
        run.__name__ = fn.__name__
        return run

    @safe
    def imk_project_open(project_id=""):
        """One project with links to everything it shows. ``later`` lists what was not ready in time
        (ask imk_asset_links), ``missing`` what this PC does not have."""
        started = time.monotonic()
        scope = scope_key()
        doc = core.get_project(project_id)
        if not doc:
            return dict(ok=False, code="not_found", error="Project not found.")
        first, rest = wanted(doc)
        links, missing, _ = link_many(first, scope)
        more, gone, left = link_many(rest, scope, until=started + BUDGET)
        links.update(more)
        ingest = {}
        for row in (doc.get("video") or {}).get("media") or []:
            job = row.get("ingest_job_id")
            if row.get("source_kind") == "linked" and isinstance(job, str) and job not in ingest:
                ingest[job] = core.ingest_state(job, wait=False)
        if scope_key() != scope:
            return dict(ok=False, code="scope_changed", error="Data scope changed; reload before retrying.")
        return dict(ok=True, item=doc, links=links, missing=missing + gone, later=left, ingest=ingest)

    @safe
    def imk_asset_links(asset_ids=None, thumbs=False):
        """Direct links to stored files; ``thumbs`` also gives a small picture for each image."""
        if not isinstance(asset_ids, list) or len(asset_ids) > 500:
            raise ValueError("Give a list of up to 500 asset ids.")
        scope, ids = scope_key(), [str(a) for a in asset_ids]
        links, missing, _ = link_many(ids, scope)
        out = dict(ok=True, links=links, missing=missing)
        if thumbs:
            def small(aid):
                try:
                    return aid, thumb(aid, scope)
                except Exception:
                    return aid, None
            with ThreadPoolExecutor(max_workers=WORKERS) as pool:
                out["thumbs"] = {aid: url for aid, url in pool.map(small, links) if url}
        return out

    return dict(imk_project_open=imk_project_open, imk_asset_links=imk_asset_links)
