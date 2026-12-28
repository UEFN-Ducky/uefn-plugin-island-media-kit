"""Every take on this PC with its size, state and project; pins, cleanup, recovery and the recording settings.

A take in a project is linked, not copied: its file is the original. So a cleanup only removes takes
that were added to a project and that no project uses any more, plus what finishing left behind.
"""
from __future__ import annotations
import json
import os
import re
import time
from pathlib import Path

from . import command, session as _session

GB = 1024 ** 3
DEFAULTS = dict(fps=30, max_seconds=3600, replay_seconds=30, audio="auto", countdown=0, folder="", height=0,
                encoder="auto", quality="standard", cursor=True, split_minutes=0, split_mb=0, project_id="",
                keep_days=30, keep_gb=50)
RANGES = dict(fps=(1, command.MAX_FPS), max_seconds=(0, command.MAX_SECONDS), replay_seconds=(5, 600), countdown=(0, 30),
              height=(0, 4320), split_minutes=(0, 240), split_mb=(0, 100000), keep_days=(0, 3650), keep_gb=(0, 100000))
STAMP = re.compile(r"[0-9a-f]{10}")


def encoders():
    from ..stream.engine import ENCODERS
    return ("auto",) + tuple(ENCODERS)


def settings_path():
    return Path(_session.root()) / "settings.json"


def load_settings():
    """The recording settings of this PC. A value that is missing or out of range is the default."""
    try:
        kept = json.loads(settings_path().read_text("utf-8"))
    except (OSError, ValueError):
        kept = {}
    out = dict(DEFAULTS)
    for name, value in (kept if isinstance(kept, dict) else {}).items():
        try:
            out[name] = check(name, value)
        except ValueError:
            continue
    return out


def check(name, value):
    """``value`` for a setting in its own type, or ValueError saying what is allowed."""
    if name not in DEFAULTS:
        raise ValueError("Unknown setting %s." % name)
    if name in RANGES:
        low, high = RANGES[name]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value != int(value) or not low <= value <= high:
            raise ValueError("%s is a whole number, %d through %d." % (name, low, high))
        if name == "height" and value and (value < 240 or value % 2):
            raise ValueError("height is 0 (as captured) or an even number from 240.")
        if name == "split_mb" and value and value < 20:
            raise ValueError("split_mb is 0 (off) or at least 20.")
        return int(value)
    if name == "cursor":
        if not isinstance(value, bool):
            raise ValueError("cursor is true or false.")
        return value
    value = str(value or "").strip()
    if name == "encoder" and value not in encoders():
        raise ValueError("encoder is one of " + ", ".join(encoders()) + ".")
    if name == "quality" and value not in _session.QUALITY:
        raise ValueError("quality is one of " + ", ".join(_session.QUALITY) + ".")
    if name == "folder" and value and not Path(value).is_absolute():
        raise ValueError("folder is a full path, or empty for the usual one.")
    return value or DEFAULTS[name]


def resolve(**given):
    """The settings for one capture: a value given and not at its default wins over the saved one."""
    out = load_settings()
    out.update({k: v for k, v in given.items() if v is not None and (type(v) is not type(DEFAULTS[k]) or v != DEFAULTS[k])})
    return out


def space(core):
    try:
        scope = core.data.scope()
        return str(scope.get("spaceId") or scope.get("teamId") or scope.get("kind") or "")
    except Exception:
        return ""


def _same(a, b):
    return os.path.normcase(os.path.abspath(str(a))) == os.path.normcase(os.path.abspath(str(b)))


def _link_path(core, row):
    if row.get("source_kind") != "linked" or not row.get("asset_ref"):
        return ""
    try:
        return str((core.data.get("link." + row["asset_ref"], sensitive=True) or {}).get("path") or "")
    except Exception:
        return ""


def linked_row(core, doc, path):
    """The media row of a project that already shows this file. File names carry the take's id, so the
    name is enough where the link itself is not on this PC."""
    for row in (doc.get("video") or {}).get("media") or []:
        linked = _link_path(core, row)
        if _same(linked, path) if linked else row.get("name") == Path(path).name:
            return row
    return None


def used_files(core):
    """{file: (project id, media id)} of every linked file any project of the open workspace shows."""
    out = {}
    for doc in core.data.items("project.").values():
        doc = core.get_project(doc["id"]) if isinstance(doc, dict) and doc.get("id") else None
        for row in ((doc or {}).get("video") or {}).get("media") or []:
            path = _link_path(core, row)
            if path:
                out[os.path.normcase(os.path.abspath(path))] = (doc["id"], row.get("id"))
    return out


def _size(path):
    try:
        return Path(path).stat().st_size
    except OSError:
        return 0


def summary(take):
    files = take.get("files") or []
    state = take["state"]
    if state in _session.OPEN_STATES and not _session.in_use(take):
        state = "recoverable"
    return dict(id=take["id"], mode=take.get("mode"), label=take.get("label", ""), target=take.get("target", ""), state=state,
                project_id=take.get("project_id", ""), started=take.get("started"), ended_by=take.get("ended_by", ""),
                seconds=round(sum(f.get("seconds") or 0 for f in files), 2), files=[f["file"] for f in files],
                missing=sum(1 for f in files if not Path(f["file"]).exists()),
                width=files[0].get("width") if files else None, height=files[0].get("height") if files else None,
                media_ids=[f["media_id"] for f in files if f.get("media_id")], pinned=bool(take.get("pinned")),
                bytes=sum(_size(f["file"]) for f in files) + sum(_size(p) for p in leftovers(take)),
                markers=take.get("markers") or [], error=take.get("error", ""))


def leftovers(take):
    """What a capture left beside its finished files: ring segments and the recorder's own file."""
    folder = Path(take.get("folder") or "")
    mine = {os.path.normcase(f["file"]) for f in take.get("files") or []}
    if take.get("ended_by") == "replay_saved" or not take.get("folder") or not folder.is_dir():
        return []  # a saved replay sits in its buffer's folder; the rest there is the buffer's
    # The recorder's own file only counts once a checked copy of it exists.
    copied = set(take.get("copied") or [])
    return [p for p in folder.iterdir() if p.is_file() and os.path.normcase(str(p)) not in mine
            and (_session.RAW.fullmatch(p.name) and (p.name in copied or take["state"] == "discarded")
                 or re.fullmatch(r"seg\d+\.ts|(list|join)-\w+\.(txt|mp4)|.*\.part\.mp4", p.name))]


def adopt(core):
    """Recordings made before takes were kept get a record: imported when a project shows them, else ready."""
    known = {t["id"] for t in _session.all_takes()}
    try:
        folders = [p for p in Path(_session.root()).iterdir() if p.is_dir() and STAMP.fullmatch(p.name) and p.name not in known]
    except OSError:
        return
    found = [(p, sorted(f for f in p.glob("*.mp4") if f.stat().st_size > 0)) for p in folders]
    if not any(files for _, files in found):
        return
    used = used_files(core)
    for folder, files in found:
        # Written this minute: a capture that is starting, or one of an older version still running.
        if not files or time.time() - max(f.stat().st_mtime for f in files) < 60:
            continue
        for index, path in enumerate(files):
            pid, mid = used.get(os.path.normcase(os.path.abspath(path)), ("", ""))
            _session.save_take(dict(
                id=folder.name + ("-%d" % index if index else ""), mode="record", target="", title="", label="", project_id=pid,
                space=space(core) if pid else "", state="imported" if mid else "ready", started=path.stat().st_mtime,
                ended=path.stat().st_mtime, ended_by="replay_saved" if index else "stop", seconds=0, max_seconds=0,
                folder=str(folder), pinned=False, error="", owner={}, recorder={}, markers=[], settings={},
                files=[dict(file=str(path), bytes=path.stat().st_size, **(dict(media_id=mid) if mid else {}))]))


def plan_cleanup(core, takes, max_age_days, max_gb):
    """(rows to remove, why the others stay). A row is dict(id, files, bytes, reason)."""
    used, here, now = used_files(core), space(core), time.time()
    remove, keep, free = [], {}, []
    total = sum(_size(f["file"]) for t in takes for f in t.get("files") or [])
    for take in takes:
        files = [f["file"] for f in take.get("files") or []]
        if take.get("pinned"):
            keep[take["id"]] = "pinned"
        elif _session.in_use(take):
            keep[take["id"]] = "still recording"
        elif take["state"] == "discarded":
            free.append(take)
        elif take["state"] != "imported":
            keep[take["id"]] = "not in a project yet"
        elif take.get("space", "") != here:
            keep[take["id"]] = "in another workspace"
        elif any(os.path.normcase(os.path.abspath(f)) in used for f in files):
            keep[take["id"]] = "used in a project"
        else:
            free.append(take)
            continue
        if take["state"] == "imported" and not take.get("pinned") and not _session.in_use(take) and leftovers(take):
            rest = leftovers(take)
            remove.append(dict(id=take["id"], files=[str(p) for p in rest], bytes=sum(map(_size, rest)),
                               reason="left over from finishing", take=False))
    for take in sorted(free, key=lambda t: t.get("started") or 0):
        files = [f["file"] for f in take.get("files") or []]
        size = sum(map(_size, files))
        old = max_age_days and now - (take.get("ended") or take.get("started") or now) > max_age_days * 86400
        if take["state"] == "discarded" or old or (max_gb and total > max_gb * GB):
            rest = [str(p) for p in leftovers(take)]
            why = ("cancelled" if take["state"] == "discarded" else "older than %d days" % max_age_days if old
                   else "over %g GB in total" % max_gb)
            remove.append(dict(id=take["id"], files=files + rest, bytes=size + sum(map(_size, rest)), reason=why, take=True))
            total -= size
        else:
            keep[take["id"]] = "within the limits"
    return remove, keep


def remove_row(row):
    """Delete one row's files; its record goes only once every file is gone."""
    gone, failed = 0, []
    for path in row["files"]:
        size = _size(path)
        try:
            Path(path).unlink(missing_ok=True)
            gone += size
        except OSError:
            failed.append(path)  # open in a player; the next cleanup takes it
    if row["take"] and not failed:
        folder = Path((_session.load_take(row["id"]) or {}).get("folder") or "")
        _session.take_path(row["id"]).unlink(missing_ok=True)
        if folder.name and STAMP.fullmatch(folder.name):
            try:
                if all(p.name == "ffmpeg.log" for p in folder.iterdir()):
                    (folder / "ffmpeg.log").unlink(missing_ok=True)
                    folder.rmdir()
            except OSError:
                pass
    return gone, failed


def build(api, core, actions) -> dict:
    def fail(code, text):
        return dict(ok=False, code=code, error=text)

    def imk_record_library(action="list", record_ids=None, project_id="", max_age_days=None, max_gb=None,
                           confirm=False, limit=200):
        """Every recording and saved replay on this PC, also from earlier runs: size, length, state, project.
        action: list; pin or unpin record_ids; import record_ids into project_id (a retry never adds one
        twice); cleanup shows what it would remove and why the rest stays, and removes it with confirm=true.
        A cleanup never removes a take that is pinned, not in a project yet, or used by a project."""
        try:
            ids = [record_ids] if isinstance(record_ids, str) else list(record_ids or [])
            if action not in ("list", "pin", "unpin", "import", "cleanup"):
                return fail("invalid_arguments", "action is list, pin, unpin, import or cleanup.")
            if action in ("pin", "unpin", "import") and not ids:
                return fail("invalid_arguments", "Give record_ids.")
            adopt(core)
            if action in ("pin", "unpin"):
                lost = [i for i in ids if _session.update_take(i, pinned=action == "pin") is None]
                if lost:
                    return fail("not_found", "No recording with the id " + ", ".join(map(str, lost)) + ".")
            if action == "import":
                if core.recordings["project"](project_id) is None:
                    return fail("not_found", "Open a project first.")
                rows = [core.recordings["recover"](record_id=i, project_id=project_id) for i in ids]
                takes = [t for row in rows for t in row]
                bad = next((t for t in takes if t["state"] != "imported"), None)
                if bad or len(takes) < len(ids):
                    return dict(fail("import_failed", (bad or {}).get("error") or "It is still being recorded."),
                                takes=[summary(t) for t in takes])
                return dict(ok=True, takes=[summary(t) for t in takes])
            takes = _session.all_takes()
            if action == "cleanup":
                kept = load_settings()
                days = check("keep_days", kept["keep_days"] if max_age_days is None else max_age_days)
                size = check("keep_gb", kept["keep_gb"] if max_gb is None else max_gb)
                remove, keep = plan_cleanup(core, takes, days, size)
                out = dict(ok=True, remove=remove, keep=keep, bytes=sum(r["bytes"] for r in remove), max_age_days=days,
                           max_gb=size, removed=False)
                if confirm is True and remove:
                    results = [remove_row(row) for row in remove]
                    out.update(removed=True, bytes=sum(gone for gone, _ in results),
                               failed=[p for _, bad in results for p in bad])
                return out
            takes = [t for t in takes if t["state"] != "discarded" and (not project_id or t.get("project_id") == project_id)]
            rows = [summary(t) for t in takes]
            total = sum(r["bytes"] for r in rows)
            free = None
            try:
                import shutil
                free = shutil.disk_usage(_session.root()).free
            except OSError:
                pass
            return dict(ok=True, takes=rows[:max(1, int(limit))], count=len(rows), bytes=total, gb=round(total / GB, 1),
                        recoverable=sum(1 for r in rows if r["state"] == "recoverable"),
                        unimported=sum(1 for r in rows if r["state"] == "ready"), disk_free=free, folder=str(_session.root()))
        except ValueError as exc:
            return fail("invalid_arguments", str(exc))
        except Exception:
            return fail("storage_error", "The recordings could not be read.")

    def imk_record_recover(record_id="", project_id=""):
        """Finish recordings a crash or restart left behind and add them to their project, each once.
        Without record_id all of them; project_id is used for takes that have no project yet."""
        try:
            if project_id and core.recordings["project"](project_id) is None:
                return fail("not_found", "That project is not in the open workspace.")
            done = core.recordings["recover"](record_id=str(record_id or ""), project_id=str(project_id or ""))
            return dict(ok=True, takes=[summary(t) for t in done], recovered=sum(1 for t in done if t.get("files")),
                        imported=sum(1 for t in done if t["state"] == "imported"))
        except ValueError as exc:
            return fail("not_found", str(exc))
        except Exception:
            return fail("record_failed", "The recordings could not be recovered.")

    def imk_record_settings(fps=None, max_seconds=None, replay_seconds=None, audio=None, countdown=None, folder=None,
                            height=None, encoder=None, quality=None, cursor=None, split_minutes=None, split_mb=None,
                            project_id=None, keep_days=None, keep_gb=None, reset=False):
        """Read or change how this PC records; give only what changes. max_seconds=0 records until stopped,
        height=0 keeps the captured size, split_minutes and split_mb start a new file by time or size (0 = off),
        project_id is where takes go when a start names none, keep_days and keep_gb are the cleanup limits."""
        try:
            given = dict(fps=fps, max_seconds=max_seconds, replay_seconds=replay_seconds, audio=audio, countdown=countdown,
                         folder=folder, height=height, encoder=encoder, quality=quality, cursor=cursor,
                         split_minutes=split_minutes, split_mb=split_mb, project_id=project_id, keep_days=keep_days, keep_gb=keep_gb)
            now = dict(DEFAULTS) if reset is True else load_settings()
            changed = {k: check(k, v) for k, v in given.items() if v is not None}
            if changed.get("folder"):
                try:
                    Path(changed["folder"]).mkdir(parents=True, exist_ok=True)
                except OSError:
                    return fail("invalid_arguments", "That folder can't be used.")
            now.update(changed)
            if changed or reset is True:
                path = settings_path()
                path.parent.mkdir(parents=True, exist_ok=True)
                part = path.with_name("settings.%d.part" % os.getpid())
                part.write_text(json.dumps({k: v for k, v in now.items() if v != DEFAULTS[k]}, indent=1), "utf-8")
                os.replace(part, path)
            return dict(ok=True, settings=now, defaults=DEFAULTS, ranges={k: list(v) for k, v in RANGES.items()},
                        choices=dict(encoder=list(encoders()), quality=list(_session.QUALITY)))
        except ValueError as exc:
            return fail("invalid_arguments", str(exc))
        except Exception:
            return fail("storage_error", "The recording settings could not be saved.")

    return dict(imk_record_library=imk_record_library, imk_record_recover=imk_record_recover,
                imk_record_settings=imk_record_settings)
