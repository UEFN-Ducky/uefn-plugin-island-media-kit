"""Order in a project's media: folders, tags, stars, colours, what is used where, files that are
there twice, and files that moved.

The order lives in one document per project (``library.<project>``), beside the media rows: a
project without one opens and saves as ever, and only what somebody set is stored. A moved file is
found by its content (size, then sha256), never by its name alone."""
from __future__ import annotations
import copy
import hashlib
import os
import threading
import time
import uuid
from pathlib import Path

from ..contracts import lossless_source_stat
from ..media.linked import CHUNK, _identity

COLORS = ("red", "amber", "yellow", "green", "blue", "purple")
KINDS = ("video", "audio", "image")
SHOWS = ("favourites", "unused", "missing", "duplicates")
SORTS = ("added", "name", "stars", "length", "size", "used")
MAX_TAGS, MAX_FOLDERS, MAX_FILES, DEPTH = 20, 200, 40000, 4


def label(value, what, longest=60):
    text = " ".join(str(value or "").split())
    if not 1 <= len(text) <= longest:
        raise ValueError("%s needs 1 to %d characters." % (what, longest))
    return text


def build(api, core):
    data, lock, jobs = api.data, threading.RLock(), {}

    def token():
        s = data.scope()
        return s.get("kind"), (s.get("spaceId") or s.get("teamId"))

    def guard(fn):
        def run(*args, **kw):
            try:
                return fn(*args, **kw)
            except ValueError as exc:
                return dict(ok=False, code="library_failed", error=str(exc))
            except Exception as exc:
                return dict(ok=False, code="library_failed", error="The media library could not do that: " + type(exc).__name__)
        run.__name__, run.__doc__, run.__wrapped__ = fn.__name__, fn.__doc__, fn
        return run

    def opened(project_id, write=False):
        if write and data.scope().get("readOnly"):
            raise ValueError("This project is read-only here.")
        project = core.get_project(core.safe_id(project_id))
        if not project:
            raise ValueError("Open a project first.")
        return project

    def order(pid):
        doc = data.get("library." + pid)
        doc = doc if isinstance(doc, dict) else {}
        return dict(folders=list(doc.get("folders") or []), items=dict(doc.get("items") or {}))

    def keep(pid, doc, before, command, inverse):
        data.put("library." + pid, doc)
        api.changeset.record(command=command, kind="library", ident=pid, facet="order", before=before, inverse=inverse,
                             slot=api.plugin_id + "://library/" + pid + "/order")

    def state_of(asset):
        """ready, processing, missing (this PC linked it and it is gone or changed), or elsewhere
        (another PC linked it and its bytes are not shared)."""
        if not isinstance(asset, dict) or asset.get("status") == "deleted":
            return "missing"
        if asset.get("storage") == "linked":
            record = data.get("link." + str(asset.get("linked_source_id")), sensitive=True)
            try:
                if record and lossless_source_stat(record["source_stat"]) == lossless_source_stat(asset["source_stat"]) \
                        and lossless_source_stat(_identity(Path(record["path"]))) == lossless_source_stat(asset["source_stat"]):
                    return "ready" if asset.get("status") == "ready" else "processing"
            except (OSError, ValueError, KeyError):
                pass
            if asset.get("team_chunks"):
                return "ready"
            # In a team the file belongs to the PC that linked it: finding it here would lose it there.
            return "missing" if record or data.scope().get("kind") != "shared" else "elsewhere"
        return "ready" if asset.get("status") == "ready" else "processing"

    def rows_of(project, doc):
        media = project["video"]["media"]
        assets = {m["id"]: data.get("asset." + str(m.get("asset_ref") or "")) for m in media}
        same, used = {}, {}
        for m in media:
            sha = m.get("sha256") or (assets[m["id"]] or {}).get("sha256")
            if sha:
                same.setdefault(sha, []).append(m["id"])
        for sequence in project["video"]["seqs"]:
            for clip in sequence.get("clips") or []:
                places = used.setdefault(clip.get("mediaId"), {})
                place = places.setdefault(sequence["id"], dict(sequence_id=sequence["id"], name=sequence.get("name") or "", clips=0))
                place["clips"] += 1
        twins = {mid: [other for other in group if other != mid] for group in same.values() for mid in group}
        rows = []
        for n, m in enumerate(media):
            mine, asset = doc["items"].get(m["id"]) or {}, assets[m["id"]]
            rows.append(dict(media_id=m["id"], name=m.get("name") or "", kind=m.get("kind"), added=n, duration=m.get("duration"),
                             size=m.get("size") or (asset or {}).get("size"), voice_over=bool(m.get("vo")),
                             folder=mine.get("folder") or "", tags=list(mine.get("tags") or []), stars=mine.get("stars") or 0,
                             color=mine.get("color") or "", favourite=bool(mine.get("favourite")), state=state_of(asset),
                             used=list(used.get(m["id"], {}).values()), duplicates=twins.get(m["id"], [])))
        return rows

    @guard
    def imk_library_list(project_id="", query="", folder="", tag="", stars=0, color="", kind="", show="", sort="added"):
        """A project's media with folder, tags, stars, colour, where it is used, duplicates (same
        content) and missing files. Narrow it: query (name or tag), folder (name or id), tag, stars
        (at least), color, kind (video, audio, image), show (favourites, unused, missing,
        duplicates); sort by added, name, stars, length, size or used."""
        project = opened(project_id)
        doc = order(project["id"])
        for value, allowed, what in ((color, COLORS, "Colours"), (kind, KINDS, "Kinds"), (show, SHOWS, "Show"), (sort, SORTS, "Sort")):
            if value and value not in allowed:
                raise ValueError("%s: %s." % (what, ", ".join(allowed)))
        rows = everything = rows_of(project, doc)
        if folder:
            wanted = {f["id"] for f in doc["folders"] if str(folder).casefold() in (f["id"], f["name"].casefold())}
            if not wanted:
                raise ValueError("There is no folder with that name.")
            rows = [r for r in rows if r["folder"] in wanted]
        words = str(query or "").casefold().split()
        rows = [r for r in rows
                if all(any(w in text.casefold() for text in [r["name"], *r["tags"]]) for w in words)
                and (not tag or str(tag).casefold() in [t.casefold() for t in r["tags"]])
                and r["stars"] >= int(stars or 0) and color in ("", r["color"]) and kind in ("", r["kind"])
                and (show != "favourites" or r["favourite"]) and (show != "unused" or not r["used"])
                and (show != "missing" or r["state"] == "missing") and (show != "duplicates" or r["duplicates"])]
        keys = dict(name=lambda r: r["name"].casefold(), stars=lambda r: -r["stars"], length=lambda r: -(r["duration"] or 0),
                    size=lambda r: -(r["size"] or 0), used=lambda r: -sum(u["clips"] for u in r["used"]))
        if sort in keys:
            rows = sorted(rows, key=keys[sort])
        tags = sorted({t for r in everything for t in r["tags"]}, key=str.casefold)
        return dict(ok=True, items=rows, total=len(everything), folders=doc["folders"], tags=tags,
                    missing=sum(r["state"] == "missing" for r in everything))

    @guard
    def imk_library_set(project_id="", media_ids=None, fields=None):
        """Sort media: fields holds any of folder (id, name, or "" for none), tags (a list),
        add_tags, remove_tags, stars 0..5, color (red, amber, yellow, green, blue, purple or ""),
        favourite. media_ids is one id or a list."""
        project = opened(project_id, write=True)
        ids = [media_ids] if isinstance(media_ids, str) else list(media_ids or [])
        known = {m["id"] for m in project["video"]["media"]}
        if not ids or any(i not in known for i in ids):
            raise ValueError("Choose media of this project.")
        allowed = ("folder", "tags", "add_tags", "remove_tags", "stars", "color", "favourite")
        if not isinstance(fields, dict) or not fields or any(k not in allowed for k in fields):
            raise ValueError("Fields are " + ", ".join(allowed) + ".")

        def tag_list(value):
            seen = {}
            for tag in [value] if isinstance(value, str) else value or []:
                text = label(tag, "A tag", 40)
                seen.setdefault(text.casefold(), text)
            return seen
        with lock:
            before = order(project["id"])
            doc = copy.deepcopy(before)
            change = {}
            if "folder" in fields:
                wanted = str(fields["folder"] or "")
                hit = next((f["id"] for f in doc["folders"] if wanted and wanted.casefold() in (f["id"], f["name"].casefold())), "")
                if wanted and not hit:
                    raise ValueError("There is no folder with that name.")
                change["folder"] = hit
            if "stars" in fields:
                if isinstance(fields["stars"], bool) or fields["stars"] not in range(6):
                    raise ValueError("Stars are 0 to 5.")
                change["stars"] = int(fields["stars"])
            if "color" in fields:
                if fields["color"] and fields["color"] not in COLORS:
                    raise ValueError("Colours: " + ", ".join(COLORS) + ".")
                change["color"] = fields["color"] or ""
            if "favourite" in fields:
                change["favourite"] = bool(fields["favourite"])
            inverse = []
            for mid in ids:
                old = before["items"].get(mid) or {}
                row = dict(old, **change)
                tags = tag_list(fields["tags"] if "tags" in fields else old.get("tags"))
                tags.update({k: v for k, v in tag_list(fields.get("add_tags")).items() if k not in tags})
                for gone in tag_list(fields.get("remove_tags")):
                    tags.pop(gone, None)
                if len(tags) > MAX_TAGS:
                    raise ValueError("At most %d tags each." % MAX_TAGS)
                row["tags"] = list(tags.values())
                row = {k: v for k, v in row.items() if v}      # a default is not stored
                doc["items"][mid] = row
                if not row:
                    doc["items"].pop(mid)
                inverse.append(dict(command="imk_library_set", params=dict(project_id=project["id"], media_ids=[mid], fields=dict(
                    folder=old.get("folder") or "", tags=old.get("tags") or [], stars=old.get("stars") or 0,
                    color=old.get("color") or "", favourite=bool(old.get("favourite"))))))
            # Media removed from the project takes its order along with the next change.
            doc["items"] = {k: v for k, v in doc["items"].items() if k in known}
            if doc != before:
                keep(project["id"], doc, before, "imk_library_set", inverse)
        return dict(ok=True, items=[r for r in rows_of(project, doc) if r["media_id"] in ids])

    @guard
    def imk_library_folder(project_id="", name="", folder_id="", remove=False):
        """Make a folder (name), rename one (folder_id and name), or remove one (folder_id and
        remove=true): its media stays in the project, outside of folders."""
        project = opened(project_id, write=True)
        pid = project["id"]
        with lock:
            before = order(pid)
            doc = copy.deepcopy(before)
            old = next((f for f in doc["folders"] if f["id"] == folder_id), None)
            if remove:
                if not old:
                    raise ValueError("There is no such folder.")
                inside = [mid for mid, row in doc["items"].items() if row.get("folder") == folder_id]
                doc["folders"].remove(old)
                for mid in inside:
                    doc["items"][mid].pop("folder")
                doc["items"] = {k: v for k, v in doc["items"].items() if v}
                here = [m["id"] for m in project["video"]["media"] if m["id"] in inside]
                inverse = [dict(command="imk_library_folder", params=dict(project_id=pid, folder_id=folder_id, name=old["name"]))]
                if here:
                    inverse.append(dict(command="imk_library_set", params=dict(project_id=pid, media_ids=here, fields=dict(folder=folder_id))))
                keep(pid, doc, before, "imk_library_folder", inverse)
                return dict(ok=True, folders=doc["folders"], freed=len(inside))
            name = label(name, "A folder name")
            if any(f["name"].casefold() == name.casefold() and f is not old for f in doc["folders"]):
                raise ValueError("A folder with that name is already there.")
            if old:
                inverse = [dict(command="imk_library_folder", params=dict(project_id=pid, folder_id=folder_id, name=old["name"]))]
                old["name"] = name
                item = old
            else:
                if len(doc["folders"]) >= MAX_FOLDERS:
                    raise ValueError("At most %d folders." % MAX_FOLDERS)
                item = dict(id=core.safe_id(folder_id) if folder_id else uuid.uuid4().hex[:12], name=name)
                doc["folders"].append(item)
                inverse = [dict(command="imk_library_folder", params=dict(project_id=pid, folder_id=item["id"], remove=True))]
            keep(pid, doc, before, "imk_library_folder", inverse)
            return dict(ok=True, item=item, folders=doc["folders"])

    # ---- files that moved ----
    def walk(folders, sizes):
        """{size: [paths]} of files with a wanted size; bounded, nearest folders first."""
        found, seen, budget = {}, set(), [MAX_FILES]

        def look(folder, depth):
            try:
                folder = Path(folder)
                key = os.path.normcase(str(folder.resolve()))
                if key in seen or budget[0] <= 0:
                    return
                seen.add(key)
                entries = sorted(os.scandir(folder), key=lambda e: e.name)
            except OSError:
                return
            inner = []
            for entry in entries:
                budget[0] -= 1
                if budget[0] <= 0:
                    return
                try:
                    if entry.is_dir(follow_symlinks=False):
                        inner.append(entry.path)
                    elif entry.is_file() and entry.stat().st_size in sizes:
                        found.setdefault(entry.stat().st_size, []).append(Path(entry.path))
                except OSError:
                    continue
            if depth:
                for path in inner:
                    if not os.path.basename(path).startswith((".", "$")):
                        look(path, depth - 1)
        for folder in folders:
            look(folder, DEPTH)
        return found

    def nearby(records):
        """Where a file of this project may have gone: its old folder, or the one above when that
        was renamed. Never a whole drive or the home folder."""
        folders = []
        for record in records:
            parent = Path(record["path"]).parent
            if not parent.is_dir():
                parent = parent.parent
            if parent.is_dir() and parent != Path(parent.anchor) and parent != Path.home() and parent not in folders:
                folders.append(parent)
        return folders

    def content(path, asset, first, check):
        """The file's identity and chunk list when its content is the asset's, else None."""
        before, whole, chunks = _identity(path), hashlib.sha256(), []
        if before["size"] != int(asset.get("size") or -1):
            return None
        with path.open("rb") as source:
            while True:
                check()
                raw = source.read(CHUNK)
                if not raw:
                    break
                digest = hashlib.sha256(raw).hexdigest()
                if not chunks and first and digest != first:
                    return None       # another file of the same size: no need to read the rest
                whole.update(raw)
                chunks.append(dict(index=len(chunks), path="linked/" + str(len(chunks)), size=len(raw), sha256=digest))
        if whole.hexdigest() != asset["sha256"] or _identity(path) != before:
            return None
        return before, chunks

    def connect(asset, path, identity, chunks):
        """Point the asset and every project that shows it at the found file, or change nothing."""
        aid, key = asset["id"], "link." + asset["linked_source_id"]
        old_link, old_asset = data.get(key, sensitive=True), data.get("asset." + asset["id"])
        stat, changed = lossless_source_stat(identity), []
        shown = [k.split(".")[1] for k, m in data.items("media.").items() if isinstance(m, dict) and m.get("asset_ref") == aid]

        def point(pid, value):
            def change(project):
                for row in project["video"]["media"]:
                    if row.get("asset_ref") == aid:
                        row["source_stat"] = value
                return project
            for _ in range(5):
                project = core.get_project(pid)
                if not project:
                    return
                out = core.mutate(pid, project["revision"], "imk_library_relink", change)
                if out.get("ok"):
                    return
                if out.get("code") != "revision_conflict":
                    break
            raise ValueError("The project could not be changed. Try again.")
        try:
            data.put(key, dict(old_link or {}, path=str(path), source_stat=identity, chunks=chunks, sha256=asset["sha256"]), sensitive=True)
            data.put("asset." + aid, dict(old_asset, source_stat=identity))
            for pid in dict.fromkeys(shown):
                changed.append(pid)
                point(pid, stat)
        except Exception:
            if old_link is None:
                data.delete(key)
            else:
                data.put(key, old_link, sensitive=True)
            data.put("asset." + aid, old_asset)
            for pid in changed:
                try:
                    point(pid, lossless_source_stat(old_asset["source_stat"]))
                except Exception:
                    pass
            raise

    def search(job, todo, folders, picked, scope):
        def check():
            if token() != scope or data.scope().get("readOnly") or not getattr(api, "is_enabled", lambda: True)():
                raise ValueError("The project's storage is not available.")
        try:
            links = {row["id"]: data.get("link." + asset["linked_source_id"], sensitive=True) or {} for row, asset in todo}
            files = walk(folders, {int(asset.get("size") or -1) for _, asset in todo})
            for row, asset in todo:
                job["name"] = row.get("name") or ""
                record, hit = links[row["id"]], None
                first = ((record.get("chunks") or [{}])[0]).get("sha256") if record.get("sha256") == asset["sha256"] else None
                # The old place first: a copied-back or touched file is still the same one.
                places = [Path(record["path"])] if record.get("path") else []
                rest = picked + sorted(files.get(int(asset.get("size") or -1), []), key=lambda p: p.name != asset.get("name"))
                for path in dict.fromkeys(places + rest):
                    try:
                        hit = content(path, asset, first, check)
                    except OSError:
                        continue
                    except ValueError:
                        check()
                        continue
                    if hit:
                        check()
                        connect(asset, path, *hit)
                        break
                job["found" if hit else "not_found"].append(dict(media_id=row["id"], name=row.get("name") or "", **(dict(file=path.name) if hit else {})))
            job["status"] = "completed"
        except Exception as exc:
            job.update(status="failed", error=str(exc) if isinstance(exc, ValueError) else type(exc).__name__)

    @guard
    def imk_library_relink(project_id="", media_id="", path=""):
        """Find files that moved or were renamed, by content. Without path it looks in the folders
        this project's files came from; path is a file or folder to look at instead. media_id: only
        that one. Poll imk_library_relink_status while the answer says running."""
        project, todo, records, never = opened(project_id, write=True), [], [], []
        with lock:
            running = next((j for j in jobs.values() if j["_scope"] == token() and j["project_id"] == project["id"] and j["status"] == "running"), None)
            if running:
                return dict(ok=True, item={k: v for k, v in running.items() if k[0] != "_"}, already_running=True)
        for row in project["video"]["media"]:
            asset = data.get("asset." + str(row.get("asset_ref") or ""))
            if row.get("source_kind") != "linked" or not asset:
                continue
            record = data.get("link." + str(asset.get("linked_source_id")), sensitive=True)
            if record and record.get("path"):
                records.append(record)
            if media_id and row["id"] != media_id:
                continue
            state = state_of(asset)
            if state == "elsewhere" and media_id:
                raise ValueError("Another PC of your team linked this file. Find it there.")
            if state == "missing":
                (todo if asset.get("sha256") else never).append((row, asset))
        if media_id and never:
            raise ValueError("This file was never read to the end, so it can't be recognized. Import it again.")
        folders, picked = [], []
        if path:
            place = Path(str(path))
            if not place.is_absolute() or not place.exists():
                raise ValueError("There is no file or folder at that place.")
            if place.is_file():
                picked = [place]
            folders = [place if place.is_dir() else place.parent]
        elif todo:
            gone = [data.get("link." + a["linked_source_id"], sensitive=True) for _, a in todo]
            folders = nearby([r for r in gone if r and r.get("path")] + records)
        job = dict(id=uuid.uuid4().hex, project_id=project["id"], status="running" if todo else "completed", name="", found=[],
                   not_found=[dict(media_id=r["id"], name=r.get("name") or "") for r, _ in never], created=int(time.time() * 1000), _scope=token())
        with lock:
            for key in [k for k, j in jobs.items() if j["status"] != "running"][:-20]:
                jobs.pop(key)
            jobs[job["id"]] = job
        if todo:
            worker = threading.Thread(target=search, args=(job, todo, folders, picked, token()), daemon=True)
            worker.start()
            worker.join(1.5)       # small files are done in one call
        return dict(ok=True, item={k: copy.deepcopy(v) for k, v in job.items() if k[0] != "_"})

    @guard
    def imk_library_relink_status(job_id=""):
        """How a running imk_library_relink goes: found and not_found by media."""
        job = jobs.get(str(job_id))
        if not job or job["_scope"] != token():
            raise ValueError("That search is gone. Start it again.")
        return dict(ok=True, item={k: copy.deepcopy(v) for k, v in job.items() if k[0] != "_"})

    return {f.__name__: f for f in (imk_library_list, imk_library_set, imk_library_folder,
                                    imk_library_relink, imk_library_relink_status)}
