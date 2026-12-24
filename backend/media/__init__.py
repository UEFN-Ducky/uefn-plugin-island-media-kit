"""Scoped chunked media storage with managed byte-pipe source probing."""
from __future__ import annotations

import base64
import copy
import functools
import hashlib
import math
import re
import threading
import time
import uuid
from ..contracts import lossless_source_stat
from . import undo_log

CHUNK_BYTES = 8 * 1024 * 1024
MAX_ASSET_BYTES = None
MAX_SCOPE_BYTES = None
MAX_UPLOADS = 16
UPLOAD_IDLE_MS = 10 * 60 * 1000
HUES = [48, 200, 330, 140, 20, 270]
INTERMEDIATE_MIMES = {"application/x-imk-rgba", "application/x-imk-pcm-s16le"}
MIMES = {
    "video/mp4", "video/quicktime", "video/webm", "video/x-msvideo", "video/ogg",
    "audio/mpeg", "audio/mp3", "audio/mp4", "audio/x-m4a", "audio/wav",
    "audio/x-wav", "audio/webm", "audio/ogg", "audio/flac", "audio/x-flac",
    "audio/aac", "image/png", "image/jpeg", "image/webp", "image/gif", "image/avif",
}
AUDIO_META = ("music", "sfx")
HASH = re.compile(r"^[0-9a-f]{64}$")
# An asset's own records: its import job, playback proxy, local link and scene analysis.
BOOKKEEPING = ("ingest.", "proxy.", "link.", "shots.")


def read_chunk_bytes(data, row):
    """Chunk bytes from plugin data, or the byte range of a local derivative file.

    A 720p playback proxy used to be written twice: once as the local file the
    panel streams and again as 8 MiB chunk files in plugin data. Its manifest rows
    now carry ``local_path`` and ``offset``; the row hash still verifies every read.
    On a team copy the chunk files are there too (teammates have no local file):
    a row whose local file isn't on this PC reads them.
    """
    local = row.get("local_path")
    if local:
        try:
            with open(local, "rb") as stream:
                stream.seek(int(row.get("offset", 0)))
                raw = stream.read(int(row["size"]))
            if len(raw) == int(row["size"]):
                return raw
        except OSError:
            pass
    return data.get_file(row["path"])


def same_file_identity(row_stat, asset_stat):
    """True when a media row names the asset's file: exactly, or through a copy whose large integers
    were rounded to binary64 by an older browser save (each field equal as a double, size exact)."""
    try:
        exact = lossless_source_stat(asset_stat)
    except ValueError:
        return False
    try:
        if lossless_source_stat(row_stat) == exact:
            return True
    except ValueError:
        pass
    if not isinstance(row_stat, dict) or set(row_stat) != set(exact):
        return False
    try:
        if str(int(row_stat["size"])) != exact["size"]:
            return False
        return all(float(int(row_stat[k])) == float(int(exact[k])) for k in ("mtime_ns", "device", "inode"))
    except (TypeError, ValueError):
        return False


def build(api, core):
    """Return callables for root registration; all actions use the current scope."""
    data = api.data
    lock = threading.RLock()

    def scope_token():
        scope = data.scope()
        return (scope.get("kind"), (scope.get("spaceId") or scope.get("teamId")), scope.get("label"))

    def sid(value):
        return core.safe_id(value)

    def digest(value):
        value = str(value or "").lower()
        if not HASH.fullmatch(value):
            raise ValueError("Supply a 64-character SHA-256 digest.")
        return value

    def integer(value, label, low=0, high=MAX_ASSET_BYTES):
        if isinstance(value, bool) or not isinstance(value, int) or value < low or (high is not None and value > high):
            raise ValueError(label + " is outside its supported range.")
        return value

    def number(value, label, low=0, high=1e9):
        if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value) or not low <= value <= high:
            raise ValueError(label + " must be a finite number in range.")
        return value

    def text(value, label, limit=512):
        if not isinstance(value, str) or not value.strip() or len(value) > limit or any(ord(c) < 32 for c in value):
            raise ValueError("Invalid " + label + ".")
        return value

    def key(aid):
        return "asset." + sid(aid)

    def asset(aid, states=("ready",)):
        item = data.get(key(aid))
        if not isinstance(item, dict) or item.get("status") not in states:
            raise ValueError("Asset is unavailable in the selected scope.")
        return copy.deepcopy(item)

    def project(pid):
        item = core.get_project(sid(pid))
        if not item:
            raise ValueError("Project is unavailable in the selected scope.")
        return item

    def guard(fn):
        @functools.wraps(fn)
        def wrapped(*args, **kwargs):
            try:
                with lock:
                    token = scope_token()
                    if fn.__name__ not in ("imk_asset_get", "imk_asset_bundle", "imk_asset_list", "imk_media_get", "imk_media_list") and data.scope().get("readOnly"):
                        raise PermissionError("The selected data scope is read-only.")
                    result = fn(*args, **kwargs)
                    if scope_token() != token:
                        return {"ok": False, "code": "scope_changed", "error": "Data scope changed; reload before retrying."}
                    return result
            except (ValueError, PermissionError) as exc:
                return {"ok": False, "code": "invalid_or_unavailable", "error": str(exc)}
            except Exception:
                return {"ok": False, "code": "storage_error", "error": "Media storage could not complete the action. Reload and retry."}
        return wrapped

    def persist(command, aid, before, after):
        # Store a host-scoped inverse snapshot; keep immutable chunk bytes for undo.
        undo_id = undo_log.put(data, aid, before)
        data.put(key(aid), after)
        api.changeset.record(command=command, kind="asset", ident=aid, facet="manifest",
                             before=before, inverse=[{"command": "imk_asset_undo", "params": {"undo_id": undo_id}}],
                             slot=api.plugin_id + "://asset/" + aid + "/manifest")

    def validate_signature(mime, raw):
        if mime == "image/png":
            return raw.startswith(b"\x89PNG\r\n\x1a\n")
        if mime == "image/jpeg":
            return raw.startswith(b"\xff\xd8\xff")
        if mime == "image/gif":
            return raw.startswith((b"GIF87a", b"GIF89a"))
        if mime == "image/webp":
            return raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"
        if mime in ("audio/wav", "audio/x-wav"):
            return raw[:4] in (b"RIFF", b"RF64") and raw[8:12] == b"WAVE"
        if mime == "video/x-msvideo":
            return raw[:4] == b"RIFF" and raw[8:12] == b"AVI "
        if mime.endswith("/webm"):
            return raw.startswith(b"\x1a\x45\xdf\xa3")
        if mime.endswith("/ogg"):
            return raw.startswith(b"OggS")
        if mime in ("audio/flac", "audio/x-flac"):
            return raw.startswith(b"fLaC")
        if mime in ("audio/mpeg", "audio/mp3"):
            return raw.startswith(b"ID3") or (len(raw) > 1 and raw[0] == 255 and raw[1] & 224 == 224)
        if mime == "audio/aac":
            return len(raw) > 1 and raw[0] == 255 and raw[1] & 246 == 240
        if mime in ("video/mp4", "video/quicktime", "audio/mp4", "audio/x-m4a", "image/avif"):
            if raw[4:8] != b"ftyp":
                return mime == "video/quicktime" and raw[4:8] in (b"moov", b"mdat", b"wide")
            if mime == "image/avif":
                return b"avif" in raw[8:128] or b"avis" in raw[8:128]
            return True
        return False

    def chunk_read(row):
        raw = read_chunk_bytes(data, row)
        if raw is None or len(raw) != row["size"] or hashlib.sha256(raw).hexdigest() != row["sha256"]:
            raise ValueError("Stored chunk failed integrity verification.")
        return raw

    def asset_refs(value):
        found = set()
        if isinstance(value, dict):
            for k, v in value.items():
                if k in ("asset_ref", "asset_id", "proxy_asset_ref") and isinstance(v, str):
                    found.add(v)
                elif k in ("frame_refs", "derived_asset_refs") and isinstance(v, list):
                    found.update(x for x in v if isinstance(x, str))
                elif k == "wave_ref" and isinstance(v, str):
                    found.add(v)
                found.update(asset_refs(v))
        elif isinstance(value, list):
            for v in value:
                found.update(asset_refs(v))
        return found

    def live_reference(aid):
        # Follow live project references; old orphan child docs are not live entities.
        # Hydration includes every sequence and media row, including project duplicates.
        for doc in data.items("project.").values():
            if isinstance(doc, dict):
                hydrated = core.get_project(doc.get("id"))
                if hydrated is None:
                    raise ValueError("Reference census changed; retry asset removal.")
                if aid in asset_refs(hydrated):
                    return True
        for doc in data.items("job.").values():
            if aid in asset_refs(doc):
                return True
        return False

    def expire_idle_uploads():
        """Retire only unfinished reservations idle for ten minutes; retain undo bytes."""
        now = int(time.time() * 1000)
        for before in list(data.items("asset.").values()):
            if not isinstance(before, dict) or before.get("status") != "uploading":
                continue
            last_chunk = before.get("last_chunk_at", before.get("created", now))
            if not isinstance(last_chunk, (int, float)) or now - last_chunk < UPLOAD_IDLE_MS:
                continue
            if live_reference(before["id"]):
                continue
            item = {**before, "status": "deleted", "deleted": now,
                    "expiry_reason": "upload_idle_10_minutes"}
            persist("imk_asset_expire", before["id"], before, item)

    @guard
    def imk_asset_begin(project_id="", name="", mime="", size=0, sha256="", chunk_bytes=0):
        """Reserve a scoped asset; bytes stream in bounded, verified chunks (8 MiB, or smaller with chunk_bytes)."""
        pid = sid(project_id)
        project(pid)
        name = text(name, "filename")
        mime = str(mime or "").strip().lower()
        if mime not in MIMES and mime not in INTERMEDIATE_MIMES:
            raise ValueError("Unsupported media MIME type.")
        size = integer(size, "Asset byte size", 1)
        sha256 = digest(sha256)
        expire_idle_uploads()
        rows = list(data.items("asset.").values())
        if sum(r.get("status") == "uploading" for r in rows if isinstance(r, dict)) >= MAX_UPLOADS:
            raise ValueError("Too many active media uploads (16).")
        aid = uuid.uuid4().hex
        chunk_bytes = integer(chunk_bytes, "Chunk bytes", 65536, CHUNK_BYTES) if chunk_bytes else CHUNK_BYTES
        count = (size + chunk_bytes - 1) // chunk_bytes
        item = {"id": aid, "project_id": pid, "name": name, "mime": mime, "size": size,
                "sha256": sha256, "chunk_bytes": chunk_bytes, "chunk_count": count,
                "chunks": [], "status": "uploading", "created": int(time.time() * 1000),
                "last_chunk_at": int(time.time() * 1000),
                "width": 0, "height": 0, "duration": None,
                "purpose": "render_intermediate" if mime in INTERMEDIATE_MIMES else "media"}
        persist("imk_asset_begin", aid, None, item)
        return {"ok": True, "item": item, "limits": {"chunk_bytes": chunk_bytes,
                "asset_bytes": MAX_ASSET_BYTES, "scope_bytes": MAX_SCOPE_BYTES, "active_uploads": MAX_UPLOADS}}

    @guard
    def imk_asset_putchunk(asset_id="", index=0, b64="", sha256=""):
        """Write one exact chunk (8 MiB unless begun smaller, or final remainder) with an independently checked hash."""
        before = asset(asset_id, ("uploading",))
        index = integer(index, "Chunk index", 0, before["chunk_count"] - 1)
        step = before.get("chunk_bytes") or CHUNK_BYTES
        expected = min(step, before["size"] - index * step)
        if not isinstance(b64, str) or len(b64) != 4 * ((expected + 2) // 3):
            raise ValueError("Chunk base64 length does not match its declared byte range.")
        try:
            raw = base64.b64decode(b64, validate=True)
        except Exception:
            raise ValueError("Invalid chunk base64.") from None
        if len(raw) != expected or base64.b64encode(raw).decode("ascii") != b64:
            raise ValueError("Chunk byte size or canonical base64 mismatch.")
        actual = hashlib.sha256(raw).hexdigest()
        if actual != digest(sha256):
            raise ValueError("Chunk SHA-256 mismatch.")
        old = next((r for r in before["chunks"] if r["index"] == index), None)
        if old:
            if old["sha256"] != actual:
                raise ValueError("Chunk index already holds different bytes.")
            chunk_read(old)
            item = {**before, "last_chunk_at": int(time.time() * 1000)}
            persist("imk_asset_putchunk", item["id"], before, item)
            return {"ok": True, "item": old, "changed": False}
        path = "media/" + before["id"] + "/" + str(index) + "-" + actual + ".bin"
        data.put_file(path, raw)
        row = {"index": index, "path": path, "size": len(raw), "sha256": actual}
        item = copy.deepcopy(before)
        item["chunks"] = sorted(item["chunks"] + [row], key=lambda r: r["index"])
        item["last_chunk_at"] = int(time.time() * 1000)
        persist("imk_asset_putchunk", item["id"], before, item)
        return {"ok": True, "item": row, "received": len(item["chunks"]), "total": item["chunk_count"]}

    @guard
    def imk_asset_commit(asset_id=""):
        """Verify all chunk hashes, total size, full SHA-256 and container signature before readiness."""
        before = asset(asset_id, ("uploading", "ready"))
        if len(before["chunks"]) != before["chunk_count"]:
            raise ValueError("Upload is incomplete.")
        total, hasher, head = 0, hashlib.sha256(), b""
        for index, row in enumerate(before["chunks"]):
            if row["index"] != index:
                raise ValueError("Chunk ordering is incomplete.")
            raw = chunk_read(row)
            step = before.get("chunk_bytes") or CHUNK_BYTES
            if len(raw) != min(step, before["size"] - index * step):
                raise ValueError("Chunk byte range mismatch.")
            if index == 0:
                head = raw[:256]
            total += len(raw)
            hasher.update(raw)
        if total != before["size"] or hasher.hexdigest() != before["sha256"]:
            raise ValueError("Whole asset size or SHA-256 mismatch.")
        intermediate = before["mime"] in INTERMEDIATE_MIMES
        if intermediate and (before.get("purpose") != "render_intermediate" or total % 4):
            raise ValueError("Raw render intermediate must contain complete four-byte RGBA pixels or stereo s16le samples.")
        if not intermediate and not validate_signature(before["mime"], head):
            raise ValueError("Media container signature does not match the declared MIME type.")
        if before["status"] == "ready":
            return {"ok": True, "item": before, "changed": False}
        item = {**before, "status": "ready", "committed": int(time.time() * 1000),
                "verification": "bytes_sha256_size_raw_intermediate" if intermediate else "bytes_sha256_size_container_header",
                "decode_verified": False}
        persist("imk_asset_commit", item["id"], before, item)
        return {"ok": True, "item": item}

    @guard
    def imk_asset_bundle(asset_ids=None, max_bytes=0):
        """Several stored assets (artwork, logos, frame samples, waveforms) in one call, base64 and
        hash-checked, so a panel opens a project in a few calls instead of two per image. Linked
        originals, assets over 12 MiB and one whose stored file is missing or damaged are skipped (one
        bad file never costs the others); whatever exceeds max_bytes comes back in ``remaining`` for
        the next call."""
        if not isinstance(asset_ids, list) or len(asset_ids) > 500:
            raise ValueError("Give a list of up to 500 asset ids.")
        budget = min(int(max_bytes or 8 * 1048576), 24 * 1048576)
        items, skipped, remaining, used = [], [], [], 0
        for raw in asset_ids:
            aid = str(raw)
            try:
                item = asset(aid)
            except ValueError:
                skipped.append(aid)
                continue
            size = int(item.get("size") or 0)
            if item.get("storage") == "linked" or size > 12 * 1048576 or not item.get("chunks"):
                skipped.append(aid)
                continue
            if max_bytes and size > budget:  # bigger than the caller can carry: it reads this one in slices
                skipped.append(aid)
                continue
            if used and used + size > budget:
                remaining.append(aid)
                continue
            try:
                blob = b"".join(chunk_read(row) for row in item["chunks"])
            except ValueError:
                skipped.append(aid)
                continue
            if len(blob) != size or hashlib.sha256(blob).hexdigest() != item.get("sha256"):
                skipped.append(aid)
                continue
            items.append({"id": aid, "mime": item.get("mime"), "size": size, "sha256": item["sha256"],
                          "b64": base64.b64encode(blob).decode("ascii")})
            used += size
        return {"ok": True, "items": items, "skipped": skipped, "remaining": remaining}

    @guard
    def imk_asset_get(asset_id="", index=None, offset=0, length=0):
        """Get a manifest, one integrity-checked chunk, or (length=) a hash-checked slice of a chunk."""
        item = asset(asset_id)
        if index is None:
            if "source_stat" in item:
                item["source_stat"] = lossless_source_stat(item["source_stat"])
            return {"ok": True, "item": item}
        index = integer(index, "Chunk index", 0, item["chunk_count"] - 1)
        row = item["chunks"][index]
        if length:
            raw = chunk_read(row)
            offset = integer(offset, "Chunk offset", 0, len(raw))
            part = raw[offset:offset + integer(length, "Slice length", 1, CHUNK_BYTES)]
            return {"ok": True, "asset_id": item["id"], "index": index, "mime": item["mime"], "offset": offset,
                    "chunk_size": len(raw), "size": len(part), "sha256": hashlib.sha256(part).hexdigest(),
                    "b64": base64.b64encode(part).decode("ascii")}
        return {"ok": True, "asset_id": item["id"], "index": index, "mime": item["mime"],
                "size": row["size"], "sha256": row["sha256"],
                "b64": base64.b64encode(chunk_read(row)).decode("ascii")}

    @guard
    def imk_asset_list(project_id=""):
        """List active manifests in the selected scope, optionally for one project."""
        pid = sid(project_id) if project_id else ""
        rows = [r for r in data.items("asset.").values() if isinstance(r, dict)
                and r.get("status") != "deleted" and (not pid or r.get("project_id") == pid)]
        rows = copy.deepcopy(rows)
        for row in rows:
            if "source_stat" in row:
                row["source_stat"] = lossless_source_stat(row["source_stat"])
        return {"ok": True, "items": rows, "count": len(rows)}

    @guard
    def imk_asset_remove(asset_id=""):
        """Remove an unreferenced asset logically; immutable bytes remain for Changes undo."""
        before = asset(asset_id, ("uploading", "ready", "deleted"))
        if before["status"] == "deleted":
            return {"ok": True, "changed": False, "retained_for_undo": True}
        if live_reference(before["id"]):
            raise ValueError("Asset still has a project, sequence, media or job reference.")
        item = {**before, "status": "deleted", "deleted": int(time.time() * 1000)}
        persist("imk_asset_remove", item["id"], before, item)
        return {"ok": True, "asset_id": item["id"], "retained_for_undo": True}

    @guard
    def imk_storage_cleanup(confirm=False):
        """Free storage: delete for good the bytes of every asset no project or job uses (removed media,
        deleted projects, old thumbnails) and media files with no asset at all. Without confirm=true it only
        counts. Their undo is gone after this; it waits for running imports and renders (one writes a file a moment
        before its asset), and only finished (ready or removed) assets go."""
        docs = data.items("")
        live = {d.get("id") for k, d in docs.items() if k.startswith("project.") and isinstance(d, dict)}

        def project_ids(value, out):
            if isinstance(value, dict):
                if isinstance(value.get("project_id"), str) and value["project_id"]:
                    out.add(value["project_id"])
                for v in value.values():
                    project_ids(v, out)
            elif isinstance(value, list):
                for v in value:
                    project_ids(v, out)
            return out

        def dead(doc):  # a record of deleted projects only (a job, its undo snapshot, an export…)
            named = project_ids(doc, set())
            return bool(named) and not named & live

        def part_of_gone(k):  # a deleted project's media row or sequence, stored as media.<project>.<id>
            return k.startswith(("media.", "sequence.")) and k.split(".")[1] not in live

        busy = [k for k, j in docs.items() if k.startswith(("ingest.", "job.")) and isinstance(j, dict) and not dead(j)
                and j.get("status") in ("queued", "running", "processing", "uploading")]
        if busy:
            raise ValueError("Media is still being imported or rendered; run the cleanup when it finishes.")
        # Used: any text, anywhere in a live project or any other doc (jobs, art, motion…), that names an
        # asset, whatever field holds it: keeps too much rather than lose a used file. Not uses: records of a
        # deleted project, and an asset's own bookkeeping (its import job, proxy, link, scene analysis),
        # which goes with it. `used` maps each text to the doc families naming it, for the report.
        used = {}

        def strings(value, family):
            if isinstance(value, str):
                used.setdefault(value, set()).add(family)
            elif isinstance(value, dict):
                for k, v in value.items():
                    used.setdefault(k, set()).add(family)
                    strings(v, family)
            elif isinstance(value, list):
                for v in value:
                    strings(v, family)

        for k, doc in docs.items():
            if k.startswith(("asset.", undo_log.PREFIX) + BOOKKEEPING) or dead(doc) or part_of_gone(k):
                continue
            family = k.split(".", 1)[0]
            if k.startswith("project.") and isinstance(doc, dict):
                hydrated = core.get_project(doc.get("id"))
                if hydrated is None:
                    raise ValueError("Reference census changed; retry the cleanup.")
                strings(hydrated, family)
            strings(doc, family)
        rows = {k: r for k, r in docs.items() if k.startswith("asset.") and isinstance(r, dict)}
        # An unfinished asset waits for its import or render, unless its project is gone (nothing runs for it).
        kept = {r.get("id") for r in rows.values() if r.get("id") in used
                or r.get("status") not in ("ready", "deleted") and not dead(r)}
        # Chunks live at media/<asset>/…, render outputs at assets/<asset>/… and a team copy's originals at original/<asset>/…
        # ponytail: one pass over every file row; fine for the tens of thousands a team holds.
        files = [f for prefix in ("media/", "assets/", "original/") for f in data.files(prefix)
                 if len(f["path"].split("/")) > 2 and f["path"].split("/")[1] not in kept]
        gone_assets = [k for k, r in rows.items() if r.get("id") not in kept]

        def stale(k, doc):  # bookkeeping or an undo record of an asset or project that goes
            if not k.startswith(BOOKKEEPING + (undo_log.PREFIX,)):
                return False
            if k.startswith("link."):
                return k.split(".", 1)[1] not in kept
            if not isinstance(doc, dict):
                return False
            named = [doc.get(f) for f in ("asset_id", "asset_ref") if doc.get(f)]
            return dead(doc) or bool(named) and all(a not in kept for a in named)

        records = [k for k, d in docs.items() if stale(k, d) or part_of_gone(k)]
        # Where the space is: every stored file by its top folder, and kept media by its asset's project.
        folders, projects = {}, {}
        names = {d.get("id"): d.get("name") or d.get("id") for k, d in docs.items() if k.startswith("project.") and isinstance(d, dict)}
        for f in data.files(""):
            parts, size = f["path"].split("/"), int(f.get("size") or 0)
            folders[parts[0]] = folders.get(parts[0], 0) + size
            row = rows.get("asset." + parts[1]) if len(parts) > 2 else None
            if row and row.get("id") in kept:
                pid = row.get("project_id") or ""
                where = names.get(pid) or ("deleted project " + pid if pid else "no project")
                if where not in names.values():  # what still names media no live project owns
                    where += " (named by " + (", ".join(sorted(used.get(row.get("id"), ()))) or "unfinished") + ")"
                projects[where] = projects.get(where, 0) + size
        out = {"ok": True, "confirm": bool(confirm), "assets": len(gone_assets), "files": len(files),
               "bytes": sum(int(f.get("size") or 0) for f in files), "records": len(records), "kept_assets": len(kept),
               "stored_by_folder": folders, "kept_by_project": projects}
        if not confirm:
            return out
        for f in files:
            data.delete_file(f["path"])
        for k in gone_assets + records:
            data.delete(k)
        return out

    @guard
    def imk_asset_undo(undo_id=""):
        """Restore a host-scoped inverse snapshot recorded by a media mutation."""
        undo_id = sid(undo_id)
        undo = data.get("assetundo." + undo_id)
        if not isinstance(undo, dict):
            raise ValueError("Asset inverse snapshot is unavailable.")
        aid = sid(undo["asset_id"])
        target = undo["before"]
        if live_reference(aid):
            # Never make an asset referenced by a project unavailable during undo.
            if target is None or target.get("status") != "ready":
                raise ValueError("Detach asset references before undoing its upload.")
        if target is None:
            current = data.get(key(aid))
            if current:
                persist("imk_asset_undo", aid, current, {**current, "status": "deleted"})
        else:
            for row in target.get("chunks", []):
                chunk_read(row)
            persist("imk_asset_undo", aid, data.get(key(aid)), copy.deepcopy(target))
        return {"ok": True, "asset_id": aid}

    def scenes_checked(rows, duration):
        if rows is None:
            return None
        if not isinstance(rows, list) or len(rows) > 10000:
            raise ValueError("Scenes must be a bounded list.")
        result = []
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("Invalid scene record.")
            start = number(row.get("start"), "Scene start", 0, duration)
            end = number(row.get("end"), "Scene end", start, duration)
            if end <= start:
                raise ValueError("Scene end must follow its start.")
            ident = integer(row.get("id"), "Scene id", 0, 1000000)
            tag = text(row.get("tag"), "scene tag", 128)
            score = number(row.get("score"), "Scene score", 0, 100)
            flag = row.get("flag")
            if flag is not None:
                flag = text(flag, "scene flag", 256)
            result.append({"id": ident, "start": start, "end": end, "tag": tag, "score": score, "flag": flag})
        return result

    def vo_checked(value):
        """A voice-over line's words, voice and source (spoken by a voice, or a microphone take)."""
        if value is None:
            return None
        if not isinstance(value, dict):
            raise ValueError("vo must be an object {text, voice, source}.")
        words, voice, source = value.get("text", ""), value.get("voice", ""), value.get("source", "tts")
        if not isinstance(words, str) or len(words) > 4000 or any(ord(c) < 32 and c not in "\n\r\t" for c in words):
            raise ValueError("Voice-over text must be at most 4000 characters.")
        if not isinstance(voice, str) or len(voice) > 200 or any(ord(c) < 32 for c in voice):
            raise ValueError("Voice-over voice must be at most 200 characters.")
        if source not in ("tts", "mic"):
            raise ValueError("Voice-over source must be tts or mic.")
        return {"text": words, "voice": voice, "source": source}

    def metadata_checked(pid, mid, fields):
        if not isinstance(fields, dict):
            raise ValueError("Supply media fields.")
        forbidden = ("blob", "url", "frames", "wave")
        if any(fields.get(k) is not None for k in forbidden):
            raise ValueError("Transport media bytes as assets, not inline blobs, URLs or data URIs.")
        aid = fields.get("asset_ref") or ""
        if not aid:
            # Scene rows and renames keep the row's own asset: look it up instead of refusing.
            current = next((m for m in project(pid).get("video", {}).get("media", []) if m.get("id") == mid), None)
            aid = (current or {}).get("asset_ref") or ""
        aid = sid(aid)
        source = asset(aid, states=("ready", "processing"))
        if source.get("storage") == "linked":
            # Autosave edits an existing linked row; background ingest owns timing,
            # identity and derived refs, including while duration/SHA are unknown.
            doc = project(pid)
            previous = next((m for m in doc.get("video", {}).get("media", [])
                if m.get("id") == mid and m.get("asset_ref") == aid), None)
            if not previous or previous.get("linked_source_id") != source.get("linked_source_id") or not same_file_identity(previous.get("source_stat"), source.get("source_stat")):
                raise ValueError("Linked media identity is unavailable.")
            row = copy.deepcopy(previous)
            # A row copied through an older panel can carry the identity rounded to binary64
            # (device 9256038997414537000 for ...536686): the asset record is authoritative.
            row["source_stat"] = lossless_source_stat(source.get("source_stat"))
            row["name"] = text(fields.get("name", previous.get("name", source["name"])), "media name")
            row["hue"] = integer(fields.get("hue", previous.get("hue", HUES[0])), "Media hue", 0, 359)
            duration = previous.get("duration")
            if fields.get("scenes") is not None and isinstance(duration, (int, float)) and math.isfinite(duration) and duration > 0:
                row["scenes"] = scenes_checked(fields["scenes"], duration)
                row["scene_origin"] = "source_or_manual_unverified"
            return row
        if source.get("status") != "ready":
            raise ValueError("Asset is not ready.")
        if fields.get("fps") is not None or fields.get("timebase") is not None:
            raise ValueError("Browser probe cannot establish FPS/timebase; leave them unknown.")
        aid = sid(fields.get("asset_ref", ""))
        source = asset(aid)
        if source["mime"] in INTERMEDIATE_MIMES:
            raise ValueError("Raw render intermediates cannot be attached to the source media bin.")
        kind = source["mime"].split("/")[0]
        if fields.get("kind", kind) != kind:
            raise ValueError("Media kind must match its asset MIME.")
        width = integer(fields.get("w", 0), "Media width", 0, 65536)
        height = integer(fields.get("h", 0), "Media height", 0, 65536)
        duration = number(fields.get("duration", 5), "Media duration", .001, 31536000)
        refs = fields.get("frame_refs", [])
        if not isinstance(refs, list) or len(refs) > (1 if kind == "image" else 8):
            raise ValueError("Source preview frame count exceeded.")
        refs = [sid(r) for r in refs]
        wave = fields.get("wave_ref")
        wave = sid(wave) if wave else None
        for ref in refs + ([wave] if wave else []):
            derived = asset(ref)
            if not derived["mime"].startswith("image/"):
                raise ValueError("Preview and waveform assets must be images.")
        hue = integer(fields.get("hue", HUES[0]), "Media hue", 0, 359)
        vo = vo_checked(fields.get("vo"))
        if vo is not None and kind != "audio":
            raise ValueError("Only audio media can be a voice-over line.")
        row = {"id": mid, "name": text(fields.get("name", source["name"]), "media name"),
                "kind": kind, "hue": hue, "scenes": scenes_checked(fields.get("scenes"), duration),
                "w": width, "h": height, "duration": duration, "asset_ref": aid,
                "mime": source["mime"], "size": source["size"], "sha256": source["sha256"],
                "frame_refs": refs, "wave_ref": wave, "fps": None, "timebase": None,
                "metadata_origin": "browser_probe_unverified", "decode_verified": False,
                "scene_origin": "source_or_manual_unverified" if fields.get("scenes") is not None else None}
        if vo is not None:
            row["vo"] = vo
        for extra in AUDIO_META:  # generated music/SFX settings (bpm, style, preset…)
            value = fields.get(extra)
            if value is None:
                continue
            if kind != "audio" or not isinstance(value, dict) or len(repr(value)) > 4000:
                raise ValueError(extra + " must be a small object on an audio row.")
            row[extra] = copy.deepcopy(value)
        return row

    def revive(aid):
        """An undone removal brings the media back: its asset bytes were kept for undo, so the asset
        record returns to ready instead of refusing the row."""
        if not isinstance(aid, str) or not aid:
            return
        try:
            aid = sid(aid)
        except Exception:
            return
        item = data.get(key(aid))
        if not isinstance(item, dict) or item.get("status") != "deleted":
            return
        if item.get("storage") == "linked" or len(item.get("chunks") or []) == item.get("chunk_count"):
            restored = {k: v for k, v in item.items() if k != "deleted"}
            restored["status"] = "ready"
            persist("imk_asset_revive", aid, item, restored)

    @guard
    def imk_media_put(project_id="", media_id="", fields=None, expected_revision=0, origin_id=""):
        """Persist validated browser-probe fields and source scene rows through the project revision lock."""
        pid, mid = sid(project_id), sid(media_id)
        if isinstance(fields, dict):
            for ref in [fields.get("asset_ref"), fields.get("wave_ref"), *(fields.get("frame_refs") or [])]:
                revive(ref)
        row = metadata_checked(pid, mid, fields)
        def change(doc):
            video = doc.setdefault("video", {})
            rows = video.get("media", [])
            previous = next((m for m in rows if m.get("id") == mid), None)
            if previous and previous.get("asset_ref") == row.get("asset_ref"):
                # source_stat is not carried over: metadata_checked set it from the asset record
                # (repairing rows whose identity was rounded by an older browser save).
                linked_keys = ("source_kind", "linked_source_id", "ingest_job_id", "ingest_status", "proxy_asset_ref")
                row.update({k: previous[k] for k in linked_keys if k in previous})
            # A put that does not mention vo (a rename, scene rows) keeps the line's words; vo=None clears them.
            if previous and previous.get("asset_ref") == row.get("asset_ref") and previous.get("vo") and "vo" not in fields:
                row["vo"] = previous["vo"]
            if previous and previous.get("asset_ref") == row.get("asset_ref"):
                row.update({k: previous[k] for k in AUDIO_META if k in previous and k not in fields})
            if previous and previous.get("asset_ref") == row.get("asset_ref") and previous.get("metadata_verified") is True and previous.get("metadata_sha256") == row.get("sha256"):
                native_keys = ("metadata_verified", "metadata_origin", "decode_verified", "metadata_sha256",
                    "fps", "nativeFPS", "timebase", "duration", "w", "h", "has_audio", "audio_channels",
                    "audio_sample_rate", "video_codec", "audio_codec", "codec", "has_alpha", "container", "probe_version", "probed_at", "frame_refs", "wave_ref", "preview_origin", "preview_sha256")
                row.update({k: previous[k] for k in native_keys if k in previous})
            video["media"] = [row if m.get("id") == mid else m for m in rows]
            if not any(m.get("id") == mid for m in rows):
                video["media"].append(row)
            return doc
        return core.mutate(pid, expected_revision, "imk_media_put", change, origin_id=origin_id)

    @guard
    def imk_media_probe(project_id="", media_id="", expected_revision=0, origin_id="", relink_original=False):
        """Persist actual managed ffprobe observations under the project revision guard."""
        from .probe import inspect_source
        if type(relink_original) is not bool:
            raise ValueError("relink_original must be a boolean.")
        pid, mid = sid(project_id), sid(media_id)
        before = project(pid)
        try:
            expected_revision = int(expected_revision)  # MCP callers send it as text
        except (TypeError, ValueError):
            pass
        if before.get("revision") != expected_revision:
            return {"ok": False, "code": "revision_conflict", "error": "Reload the project before probing.", "revision": before.get("revision")}
        row = next((m for m in before.get("video", {}).get("media", []) if m.get("id") == mid), None)
        if row is None:
            raise ValueError("Media record is unavailable.")
        source = asset(row.get("asset_ref", ""), states=("ready", "processing"))
        if source.get("storage") == "linked":
            # Linked sources are probed asynchronously with a seekable original path.
            from .linked import resolve_linked_source, verified_relink_row
            resolve_linked_source(data, source)
            if relink_original:
                repaired = verified_relink_row(data, row, source)
                def relink(doc):
                    target = next((m for m in doc.get("video", {}).get("media", []) if m.get("id") == mid), None)
                    if target != row:
                        return dict(ok=False, code="source_changed")
                    # Recheck private stat immediately before the revision-locked write.
                    resolve_linked_source(data, source)
                    target["source_stat"] = repaired["source_stat"]
                    doc["video"]["exports"] = {}
                    return doc
                return core.mutate(pid, expected_revision, "imk_media_probe", relink, origin_id=origin_id)
            job = data.get("ingest."+row.get("ingest_job_id", ""))
            if not job or job.get("status") != "completed":
                return dict(ok=False, code="ingest_pending", job=job)
            if row.get("metadata_sha256") != source.get("sha256"):
                return dict(ok=False, code="source_changed")
            return dict(ok=True, item=before, metadata=copy.deepcopy(job["result"]["metadata"]))
        if relink_original:
            raise ValueError("Relink requires a verified linked original; proxies are refused.")
        if source.get("status") != "ready":
            raise ValueError("Source asset is not ready.")
        if source["mime"].split("/")[0] not in ("video", "audio", "image"):
            return {"ok": False, "code": "source_kind_unsupported", "error": "Native probe supports video, audio and image sources."}
        token = scope_token()
        def cancelled():
            if scope_token() != token:
                return True
            current = core.get_project(pid)
            return not current or current.get("revision") != expected_revision
        observed = inspect_source(data, source, cancel=cancelled)
        if not observed.get("ok"):
            return observed
        metadata = {k: v for k, v in observed.items() if k != "ok"}
        from .previews import decode, waveform_filter
        kind = source["mime"].split("/")[0]
        # Decode complete input to EOF, so chunk integrity and process exit are checked.
        # A bounded waveform prevents an unbounded audio filter allocation.
        if metadata["duration"] > 3600 and metadata.get("has_audio"):
            return dict(ok=False, code="preview_duration_limit", error="Native waveform sources are limited to one hour.")
        decoded = []
        if kind in ("video", "image"):
            interval = max(metadata["duration"]/8, .001)
            filt = ("select='isnan(prev_selected_t)+gte(t-prev_selected_t,"+str(interval)+")',"
                    "scale=320:180:force_original_aspect_ratio=decrease") if kind == "video" else "select='eq(n,0)',scale=320:180:force_original_aspect_ratio=decrease"
            frames = decode(data, source, filt, cancel=cancelled)
            if not frames.get("ok"):
                return frames
            decoded.extend(("frame", raw) for raw in frames["images"])
        if metadata.get("has_audio"):
            wave = decode(data, source, waveform_filter(metadata["duration"]), audio=True, cancel=cancelled)
            if not wave.get("ok"):
                return wave
            if len(wave["images"]) != 1:
                return dict(ok=False, code="waveform_invalid", error="Native waveform did not yield exactly one image.")
            decoded.append(("wave", wave["images"][0]))
        if cancelled():
            return dict(ok=False, code="cancelled", error="Project or scope changed during preview decoding.")
        frame_refs, wave_ref = [], None
        for purpose, raw in decoded:
            sha = hashlib.sha256(raw).hexdigest()
            begun = imk_asset_begin(pid, purpose+".png", "image/png", len(raw), sha)
            if not begun.get("ok"):
                return begun
            aid = begun["item"]["id"]
            chunk = imk_asset_putchunk(aid, 0, base64.b64encode(raw).decode("ascii"), sha)
            if not chunk.get("ok"):
                return chunk
            committed = imk_asset_commit(aid)
            if not committed.get("ok"):
                return committed
            if purpose == "frame":
                frame_refs.append(aid)
            else:
                wave_ref = aid
        metadata.update(frame_refs=frame_refs, wave_ref=wave_ref, preview_origin="managed_ffmpeg",
                        preview_sha256=source["sha256"])

        def change(doc):
            target = next((m for m in doc.get("video", {}).get("media", []) if m.get("id") == mid), None)
            current_asset = asset(source["id"])
            if target is None or target.get("asset_ref") != source["id"] or current_asset["sha256"] != source["sha256"]:
                return {"ok": False, "code": "source_changed", "error": "Source changed during probing."}
            target.update(metadata)
            return doc
        result = core.mutate(pid, expected_revision, "imk_media_probe", change, origin_id=origin_id)
        return {**result, "metadata": metadata} if result.get("ok") else result

    @guard
    def imk_media_get(project_id="", media_id=""):
        """Read one source-shaped media record from the hydrated project."""
        doc, mid = project(project_id), sid(media_id)
        row = next((m for m in doc.get("video", {}).get("media", []) if m.get("id") == mid), None)
        if row is None:
            raise ValueError("Media record is unavailable.")
        return {"ok": True, "item": row, "revision": doc.get("revision")}

    @guard
    def imk_media_list(project_id="", query=""):
        """List (query= finds by name) a project's media: its videos, pictures and sounds."""
        doc = project(project_id)
        q = str(query or "").strip().lower()
        rows = [m for m in doc.get("video", {}).get("media", []) if not q or q in str(m.get("name", "")).lower()]
        return {"ok": True, "items": rows, "count": len(rows), "revision": doc.get("revision")}

    @guard
    def imk_media_remove(project_id="", media_id="", expected_revision=0, origin_id=""):
        """Remove media and every sequence's dependent clips before logically retiring unused assets."""
        pid, mid = sid(project_id), sid(media_id)
        before = project(pid)
        row = next((m for m in before.get("video", {}).get("media", []) if m.get("id") == mid), None)
        if row is None:
            raise ValueError("Media record is unavailable.")
        refs = asset_refs(row)
        removed = {"clips": 0}
        def strip(sequence):
            clips = sequence.get("clips", [])
            keep = [c for c in clips if c.get("mediaId") != mid]
            removed["clips"] += len(clips) - len(keep)
            sequence["clips"] = keep
            if "sel" in sequence:
                ids = {c.get("id") for c in keep}
                sequence["sel"] = [i for i in sequence["sel"] if i in ids]
            used = {c.get("track") for c in keep}
            if "lanes" in sequence:
                sequence["lanes"] = [l for l in sequence["lanes"] if l.get("main") or l.get("id") in used]
        def change(doc):
            video = doc.setdefault("video", {})
            video["media"] = [m for m in video.get("media", []) if m.get("id") != mid]
            strip(video)
            for sequence in video.get("seqs", []):
                strip(sequence)
            # Derived export readiness is invalid after changing source clips.
            video["exports"] = {}
            return doc
        result = core.mutate(pid, expected_revision, "imk_media_remove", change, origin_id=origin_id)
        if not result.get("ok"):
            return result
        retired, retained, cleanup_pending = [], [], []
        for aid in refs:
            try:
                if live_reference(aid):
                    retained.append(aid)
                else:
                    outcome = imk_asset_remove(aid)
                    (retired if outcome.get("ok") else cleanup_pending).append(aid)
            except Exception:
                cleanup_pending.append(aid)
        return {**result, "removed_clip_rows": removed["clips"], "retired_assets": retired,
                "shared_assets_retained": retained, "cleanup_pending": cleanup_pending,
                "bytes_retained_for_undo": True}

    actions = {fn.__name__: fn for fn in (
        imk_asset_begin, imk_asset_putchunk, imk_asset_commit, imk_asset_get, imk_asset_bundle,
        imk_asset_list, imk_asset_remove, imk_asset_undo, imk_storage_cleanup, imk_media_put,
        imk_media_get, imk_media_list, imk_media_remove, imk_media_probe)}
    from .linked import build as build_linked
    actions.update(build_linked(api, core))
    from .voiceover import build as build_voiceover
    actions.update(build_voiceover(api, core, actions))
    from .frames import build as build_frames
    actions.update(build_frames(api, core, actions))
    from .shots import build as build_shots
    actions.update(build_shots(api, core))
    return actions
