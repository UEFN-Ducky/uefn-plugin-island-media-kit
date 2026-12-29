"""Source-compatible project persistence, revisions and shared module context."""
from __future__ import annotations

import copy
import json
import re
import threading
import time
import uuid

from ..edit import migrate

SK = ("clips", "markers", "inPt", "outPt", "vMode", "target", "ga", "lanes", "aspect")
_LOCKS = {}
_LOCKS_GUARD = threading.Lock()


def _now():
    return int(time.time() * 1000)


def _uid():
    return uuid.uuid4().hex[:16]


def _sequence(mode="trailer", n=1):
    return dict(id=_uid(), name=("Gameplay " if mode == "gameplay" else "Trailer ") + str(n),
                clips=[], markers=[], inPt=None, outPt=None, vMode=mode,
                target=30 if mode == "gameplay" else 24, ga={},
                lanes=[dict(id="V1", main=True, hide=False, mute=False, lock=False)], aspect="16:9")


def _thumbs():
    return dict(src=None, srcName="", srcW=0, srcH=0, box=dict(x=.2, y=.62, w=.6, h=.26),
                keyBg=True, threshold=60, ownLogo=None, ownArt=None, logoPos="bottom",
                logoScaleL=50, logoScaleP=80, focalL=dict(x=.5, y=.5), focalP=dict(x=.5, y=.5),
                focalLB=dict(x=.62, y=.5), lobbyLogo=False,
                adj=dict(exp=100, con=100, sat=100, warm=0, vig=0, zoomL=100, zoomP=100,
                         shadow=0, outline=0, lx=0, ly=0), out={}, crops={}, contrast={})


def _new_project(name):
    seqs = [_sequence(), _sequence("gameplay")]
    video = dict(media=[], seqs=seqs, seqCur=seqs[0]["id"], exports={})
    video.update({k: copy.deepcopy(seqs[0][k]) for k in SK})
    return dict(schema_version=migrate.CURRENT, id=_uid(), name=name, created=_now(), updated=_now(),
                revision=0, preview=None, thumbs=_thumbs(), video=video, policy={},
                variants={}, vCur="A")



THUMB_KEYS = ("src", "srcName", "srcW", "srcH", "box", "keyBg", "threshold",
              "ownLogo", "ownArt", "logoPos", "logoScaleL", "logoScaleP",
              "focalL", "focalP", "focalLB", "lobbyLogo", "adj", "out", "crops", "contrast")


def _variant_snapshot(thumbs):
    defaults = _thumbs()
    snapshot = {key: copy.deepcopy(thumbs.get(key, defaults[key])) for key in THUMB_KEYS}
    for key in ("overlays", "render_fingerprint"):
        if key in thumbs:
            snapshot[key] = copy.deepcopy(thumbs[key])
    return snapshot


def lossless_source_stat(value):
    """Canonical decimal identity strings survive JSON/browser binary64 transport."""
    if not isinstance(value, dict) or set(value) != {"size", "mtime_ns", "device", "inode"}:
        raise ValueError("Linked source stat must contain the exact identity fields.")
    result = {}
    for key, field in value.items():
        if type(field) is int:
            result[key] = str(field)
        elif isinstance(field, str) and re.fullmatch(r"(?:0|[1-9][0-9]*|-[1-9][0-9]*)", field):
            result[key] = field
        else:
            raise ValueError("Source stat fields must be exact integers or canonical decimal strings.")
    return result


class Core:
    def __init__(self, api):
        self.api = api
        self.data = api.data

    @staticmethod
    def safe_id(value):
        value = str(value or "").strip().lower()
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}", value):
            raise ValueError("Give a valid id containing letters, numbers, - or _.")
        return value

    def _lock(self, project_id):
        scope = self.data.scope()
        key = (scope.get("kind"), (scope.get("spaceId") or scope.get("teamId")), project_id)
        with _LOCKS_GUARD:
            return _LOCKS.setdefault(key, threading.RLock())

    @staticmethod
    def _error(exc):
        if isinstance(exc, PermissionError):
            return dict(ok=False, code="scope_locked", error=str(exc))
        if isinstance(exc, ValueError):
            return dict(ok=False, code="invalid_input", error=str(exc))
        return dict(ok=False, code="storage_error", error="The project could not be stored. Retry after checking the plugin data scope.")

    def emit(self, event_type, payload):
        try:
            from frontend.ui_web.verse_editor.panel_events import push_agent_event
            push_agent_event(dict(type=event_type, plugin_id=self.api.plugin_id, **payload))
        except Exception:
            # Persistence does not depend on a UI event; panels resync on focus.
            pass

    def get_project(self, project_id):
        pid = self.safe_id(project_id)
        doc = self.data.get("project." + pid)
        if not isinstance(doc, dict):
            return None
        doc = copy.deepcopy(doc)
        video = doc.setdefault("video", {})
        video["seqs"] = [self.data.get("sequence." + pid + "." + sid)
                         for sid in video.pop("seq_refs", [])]
        video["seqs"] = [s for s in video["seqs"] if isinstance(s, dict)]
        video["media"] = [self.data.get("media." + pid + "." + mid)
                          for mid in video.pop("media_refs", [])]
        video["media"] = [m for m in video["media"] if isinstance(m, dict)]
        for media in video["media"]:
            if "source_stat" in media:
                media["source_stat"] = lossless_source_stat(media["source_stat"])
        return migrate.opened(doc)

    def _store(self, project_id, doc, before, command, origin_id):
        if self.data.scope().get("readOnly"):
            raise PermissionError("This plugin data scope is read-only.")
        saved = self.data.get("project." + project_id)
        if migrate.version(saved) > migrate.CURRENT:
            raise migrate.MigrationError(migrate.NEWER)
        stored = migrate.upgrade(doc)
        stored["id"] = project_id
        stored["created"] = (before or {}).get("created") or stored.get("created") or _now()
        stored["updated"] = _now()
        stored["revision"] = int((before or {}).get("revision", 0)) + 1
        thumbs = stored.setdefault("thumbs", {})
        if not isinstance(thumbs, dict):
            raise ValueError("Artwork state must be an object.")
        previous = before or {}
        previous_thumbs = previous.get("thumbs") or {}
        def artwork_alias(key, fallback):
            top = stored.get(key, fallback)
            nested = thumbs.get(key, top)
            top_changed = before is not None and top != previous.get(key, fallback)
            nested_changed = before is not None and nested != previous_thumbs.get(key, previous.get(key, fallback))
            if top_changed and nested_changed and top != nested:
                raise ValueError("Conflicting artwork state; reload before saving.")
            return top if top_changed else nested
        current = artwork_alias("vCur", "A")
        variants = artwork_alias("variants", {})
        if variants == []:
            variants = {}
        if current not in ("A", "B") or not isinstance(variants, dict) or any(k not in ("A", "B") for k in variants):
            raise ValueError("Artwork variants must contain only A and B snapshots.")
        if any(not isinstance(value, dict) for value in variants.values()):
            raise ValueError("Every artwork variant must be an object.")
        thumbs.update(vCur=current, variants=copy.deepcopy(variants))
        stored.update(vCur=current, variants=copy.deepcopy(variants))
        policy = artwork_alias("policy", {})
        stored["policy"] = copy.deepcopy(policy)
        thumbs["policy"] = copy.deepcopy(policy)
        video = stored.setdefault("video", {})
        seqs = video.pop("seqs", [])
        media = video.pop("media", [])
        if not isinstance(seqs, list) or not isinstance(media, list):
            raise ValueError("Project sequences and media must be arrays.")
        writes = []
        seq_ids, media_ids = [], []
        for prefix, rows, ids in (("sequence", seqs, seq_ids), ("media", media, media_ids)):
            for row in rows:
                if not isinstance(row, dict):
                    raise ValueError("Every sequence and media record must be an object.")
                rid = self.safe_id(row.get("id"))
                if rid in ids:
                    raise ValueError("Sequence and media ids must be unique.")
                ids.append(rid)
                clean = copy.deepcopy(row)
                if prefix == "media":
                    if "source_stat" in clean:
                        clean["source_stat"] = lossless_source_stat(clean["source_stat"])
                    clean.pop("url", None)
                    clean.pop("blob", None)
                key = prefix + "." + project_id + "." + rid
                writes.append((key, clean))
        video["seq_refs"], video["media_refs"] = seq_ids, media_ids
        # Browser URLs and embedded media are transient. Refuse rather than silently lose them.
        for _, value in writes + [("project." + project_id, stored)]:
            encoded = json.dumps(value, ensure_ascii=False, allow_nan=False)
            if len(encoded.encode("utf-8")) > 1000000:
                raise ValueError("A project entity exceeds the document limit. Store media bytes and previews as asset references.")
            if re.search(r'"(?:blob:|data:(?:image|video|audio)/)', encoded):
                raise ValueError("Store media as asset references before saving; browser URLs are temporary.")
        if isinstance(saved, dict) and migrate.version(saved) < migrate.CURRENT:
            writes = migrate.backup_rows(self.data, project_id) + writes
        self._write(writes + [("project." + project_id, stored)])
        return self._stored(project_id, stored, before, command, origin_id)

    def _write(self, writes):
        """Write records in order. Multi-entity writes have no host transaction/CAS: touched records are
        put back when one fails."""
        applied = []
        try:
            for key, value in writes:
                previous = self.data.get(key)
                if previous == value:
                    # Unchanged sequence/media: rewriting it is one more synced revision for nothing.
                    continue
                applied.append((key, previous))
                self.data.put(key, value)
        except Exception:
            for key, previous in reversed(applied):
                try:
                    self.data.delete(key) if previous is None else self.data.put(key, previous)
                except Exception:
                    pass
            raise

    def _stored(self, project_id, stored, before, command, origin_id):
        """Record the undo step of a stored project and tell the panels."""
        self.api.changeset.record(command=command, kind="project", ident=project_id, facet="record",
            before=before, inverse=[dict(command="imk_project_restore", params=dict(project_id=project_id, snapshot=before, expected_revision=stored["revision"]))],
            slot=self.api.plugin_id + "://project/" + project_id + "/record")
        self.emit("imk_project_changed", dict(project_id=project_id, revision=stored["revision"], origin_id=origin_id))
        return dict(ok=True, item=self.get_project(project_id), revision=stored["revision"])

    def restore_version(self, project_id, version, expected_revision, origin_id=""):
        """Put back the records kept before an upgrade, as one undoable edit."""
        try:
            pid = self.safe_id(project_id)
            if type(version) is not int:
                raise ValueError("Give the version as a whole number.")
            with self._lock(pid):
                before = self.get_project(pid)
                if before is None:
                    return dict(ok=False, code="not_found", error="Project not found.")
                actual = int(before.get("revision", 0))
                if expected_revision is None:
                    return _revision_missing(actual)
                if int(expected_revision) != actual:
                    return dict(ok=False, code="revision_conflict", error="The project changed. Reload before restoring.", revision=actual)
                if self.data.scope().get("readOnly"):
                    raise PermissionError("This plugin data scope is read-only.")
                records = migrate.read_backup(self.data, pid, version)
                if records is None:
                    return dict(ok=False, code="not_found", error="This project has no backup of version " + str(version) + ".")
                root = records.pop("project." + pid)
                root.update(revision=actual + 1, updated=_now())
                self._write(list(records.items()) + [("project." + pid, root)])
                return self._stored(pid, root, before, "imk_project_version_restore", origin_id)
        except Exception as exc:
            return self._error(exc)

    def save_project(self, project_id, fields, expected_revision, command, origin_id=""):
        try:
            pid = self.safe_id(project_id)
            if not isinstance(fields, dict):
                raise ValueError("Give project fields as an object.")
            with self._lock(pid):
                before = self.get_project(pid)
                actual = int((before or {}).get("revision", 0))
                if expected_revision is None:
                    return _revision_missing(actual)
                if int(expected_revision) != actual:
                    return dict(ok=False, code="revision_conflict", error="The project changed. Reload before saving.", revision=actual)
                doc = copy.deepcopy(before or {})
                doc.update(copy.deepcopy(fields))
                return self._store(pid, doc, before, command, origin_id)
        except Exception as exc:
            return self._error(exc)

    def mutate(self, project_id, expected_revision, command, fn, origin_id=""):
        try:
            pid = self.safe_id(project_id)
            with self._lock(pid):
                before = self.get_project(pid)
                if before is None:
                    return dict(ok=False, code="not_found", error="Project not found.")
                actual = int(before.get("revision", 0))
                if expected_revision is None:
                    return _revision_missing(actual)
                if int(expected_revision) != actual:
                    return dict(ok=False, code="revision_conflict", error="The project changed. Reload before editing.", revision=actual)
                doc = fn(copy.deepcopy(before))
                if isinstance(doc, dict) and doc.get("ok") is False:
                    return doc
                if not isinstance(doc, dict):
                    raise ValueError("The edit must return a project object.")
                return self._store(pid, doc, before, command, origin_id)
        except Exception as exc:
            return self._error(exc)

    def amend(self, project_id, command, fn, origin_id=""):
        """mutate for work that fits whatever the project is by now: a media row added, or filled in by
        background work. It is never refused because someone edited the project meanwhile."""
        try:
            pid = self.safe_id(project_id)
            with self._lock(pid):
                saved = self.data.get("project." + pid) or {}
                return self.mutate(pid, int(saved.get("revision", 0)), command, fn, origin_id)
        except Exception as exc:
            return self._error(exc)


def _revision_missing(actual):
    """An edit that named no revision: it must, so two people (or a person and an AI) never
    overwrite each other. Said as what to send, with the revision to send, never as "the
    project changed" (nothing did; that sent agents reloading in circles)."""
    return dict(ok=False, code="revision_conflict", needs="expected_revision", revision=actual,
                error=f"Pass expected_revision: the project is at revision {actual} (imk_project_get shows it).")


def build(api, core):
    def imk_project_list(query=""):
        """List (query= finds by name) the island media projects in the current scope (Local or a team)."""
        try:
            q = str(query or "").strip().lower()
            rows = [r for r in core.data.items("project.").values() if not q or q in str((r or {}).get("name", "")).lower()]
            def summary(r):
                # What the project menu shows for a row, without loading sequences or media.
                thumbs, video = r.get("thumbs") or {}, r.get("video") or {}
                return dict(art=bool(thumbs.get("src") or thumbs.get("ownArt")), previews=sum(1 for k in ("landLogo", "landArt", "portLogo", "portArt", "logo", "lobby") if (thumbs.get("out") or {}).get(k)),
                            media=len(video.get("media_refs") or []), videos=len(video.get("seq_refs") or []))
            return dict(ok=True, items=[dict(id=r["id"], name=r.get("name", ""), created=r.get("created"),
                updated=r.get("updated"), revision=r.get("revision"), preview=r.get("preview"), summary=summary(r)) for r in rows if isinstance(r, dict)])
        except Exception as exc:
            return core._error(exc)

    def imk_project_get(project_id=""):
        """Open a source-compatible project with its separate sequences and media records."""
        try:
            doc = core.get_project(project_id)
            return dict(ok=True, item=doc) if doc else dict(ok=False, code="not_found", error="Project not found.")
        except Exception as exc:
            return core._error(exc)

    def imk_project_create(name="", fields=None):
        """Create a media project; optional source-shaped initial fields must reference persisted assets."""
        try:
            name = str(name or "").strip()
            if not name:
                return dict(ok=False, error="Give the new project a name.")
            doc = _new_project(name)
            if fields is not None:
                if not isinstance(fields, dict):
                    raise ValueError("Initial project fields must be an object.")
                doc.update(copy.deepcopy(fields))
            doc["name"] = name
            return core.save_project(doc["id"], doc, 0, "imk_project_create")
        except Exception as exc:
            return core._error(exc)

    def imk_project_save(project_id="", fields=None, expected_revision=None, origin_id=""):
        """Save a project at its current revision. Persist binary media first using asset tools."""
        return core.save_project(project_id, fields, expected_revision, "imk_project_save", origin_id)

    def imk_project_rename(project_id="", name="", expected_revision=None, origin_id=""):
        """Rename one project without changing its artwork or sequences."""
        if not str(name or "").strip():
            return dict(ok=False, error="Give the project a name.")
        return core.mutate(project_id, expected_revision, "imk_project_rename",
                           lambda d: dict(d, name=str(name).strip()), origin_id)

    def imk_project_duplicate(project_id="", name=""):
        """Duplicate a project's independent editing state; immutable asset data remains referenced."""
        try:
            doc = core.get_project(project_id)
            if doc is None:
                return dict(ok=False, error="Project not found.")
            doc.update(id=_uid(), name=str(name or "").strip() or doc.get("name", "") + " copy",
                       created=_now(), updated=_now(), revision=0)
            return core.save_project(doc["id"], doc, 0, "imk_project_duplicate")
        except Exception as exc:
            return core._error(exc)

    def imk_project_delete(project_id="", expected_revision=None):
        """Delete the named project record. Retain referenced asset bytes so changeset restore can recover it."""
        try:
            pid = core.safe_id(project_id)
            with core._lock(pid):
                before = core.get_project(pid)
                if before is None:
                    return dict(ok=False, error="Project not found.")
                if expected_revision is None or int(expected_revision) != before.get("revision"):
                    return dict(ok=False, code="revision_conflict", error="Reload the project before deleting.")
                core.data.delete("project." + pid)
                api.changeset.record(command="imk_project_delete", kind="project", ident=pid, facet="record",
                    before=before, inverse=[dict(command="imk_project_restore", params=dict(project_id=pid, snapshot=before, expected_revision=0))],
                    slot=api.plugin_id + "://project/" + pid + "/record")
                core.emit("imk_project_changed", dict(project_id=pid, deleted=True))
                return dict(ok=True, id=pid)
        except Exception as exc:
            return core._error(exc)

    def imk_project_restore(project_id="", snapshot=None, expected_revision=None):
        """Restore a complete changeset snapshot, or remove a creation. Reject overwriting a newer revision."""
        try:
            pid = core.safe_id(project_id)
            with core._lock(pid):
                current = core.get_project(pid)
                actual = int((current or {}).get("revision", 0))
                if current and (expected_revision is None or int(expected_revision) != actual):
                    return dict(ok=False, code="revision_conflict", error="Give the current revision before restoring.")
                if snapshot is None:
                    core.data.delete("project." + pid)
                    core.emit("imk_project_changed", dict(project_id=pid, deleted=True))
                    return dict(ok=True, id=pid)
                if not isinstance(snapshot, dict):
                    raise ValueError("Give a complete project snapshot.")
                return core._store(pid, snapshot, current, "imk_project_restore", "")
        except Exception as exc:
            return core._error(exc)

    def imk_variant_get(project_id=""):
        """Read active artwork and the other independent A/B snapshot without loading file bytes."""
        try:
            doc = core.get_project(project_id)
            if doc is None:
                return dict(ok=False, code="not_found", error="Project not found.")
            thumbs = doc.get("thumbs") or {}
            current = thumbs.get("vCur", doc.get("vCur", "A"))
            saved = thumbs.get("variants", doc.get("variants", {})) or {}
            return dict(ok=True, project_id=doc["id"], revision=doc["revision"],
                        current=current, active=_variant_snapshot(thumbs), saved=copy.deepcopy(saved),
                        has_b=current == "B" or "B" in saved)
        except Exception as exc:
            return core._error(exc)

    def imk_variant_switch(project_id="", variant="", expected_revision=None, origin_id=""):
        """Switch A/B artwork, keeping the outgoing snapshot and independently copying a new B."""
        if variant not in ("A", "B"):
            return dict(ok=False, code="invalid_input", error="Choose artwork variant A or B.")
        def change(doc):
            thumbs = doc.setdefault("thumbs", _thumbs())
            current = thumbs.get("vCur", doc.get("vCur", "A"))
            saved = copy.deepcopy(thumbs.get("variants", doc.get("variants", {})) or {})
            if current not in ("A", "B") or not isinstance(saved, dict):
                raise ValueError("The saved artwork variants are invalid.")
            if current != variant:
                snapshot = _variant_snapshot(thumbs)
                saved[current] = snapshot
                target = copy.deepcopy(saved.pop(variant, snapshot))
                for key in ("overlays", "render_fingerprint"):
                    if key not in target:
                        thumbs.pop(key, None)
                thumbs.update(target)
            thumbs.update(vCur=variant, variants=saved)
            doc.update(vCur=variant, variants=copy.deepcopy(saved))
            return doc
        return core.mutate(project_id, expected_revision, "imk_variant_switch", change, origin_id)

    def imk_variant_remove_b(project_id="", expected_revision=None, origin_id=""):
        """Remove variant B and restore A when B is active; retain artwork bytes for undo."""
        def change(doc):
            thumbs = doc.setdefault("thumbs", _thumbs())
            current = thumbs.get("vCur", doc.get("vCur", "A"))
            saved = thumbs.get("variants", doc.get("variants", {})) or {}
            if not isinstance(saved, dict):
                raise ValueError("The saved artwork variants are invalid.")
            if current == "B":
                target = saved.get("A")
                if not isinstance(target, dict):
                    raise ValueError("Variant A is missing; reload the project before removing B.")
                for key in ("overlays", "render_fingerprint"):
                    if key not in target:
                        thumbs.pop(key, None)
                thumbs.update(copy.deepcopy(target))
            thumbs.update(vCur="A", variants={})
            doc.update(vCur="A", variants={})
            return doc
        return core.mutate(project_id, expected_revision, "imk_variant_remove_b", change, origin_id)

    return {fn.__name__: fn for fn in (imk_project_list, imk_project_get, imk_project_create, imk_project_save,
        imk_project_rename, imk_project_duplicate, imk_project_delete, imk_project_restore,
        imk_variant_get, imk_variant_switch, imk_variant_remove_b)}
