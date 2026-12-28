"""Many edits as one: tried on a copy, checked, saved once, undone once.

Every editing tool saves through ``core.mutate``. While a batch runs, this thread's reads and saves of the
project go to a copy in memory, so the same tools can be tried and stacked without storing anything."""
from copy import deepcopy
import hashlib
import json
import math
import re
import threading
import time

from ..edit import ACTIONS
from ..edit import timeline as tl
from ..edit.ops import OPS
from . import changes, review

STEPS = tuple(a for a in ACTIONS if a != "attest") + tuple(OPS)  # attest: only the person confirms
# Packages whose tools may take part. The edit package's own are the steps above: its tools keep their own undo.
EDITING = {"transform", "retime", "effects", "transitions", "text", "audio", "speech", "masks"}  # packages whose tools may take part
MAX_COMMANDS, MAX_FRAMES, KEEP, MAX_RECORD = 200, 24, 20, 900_000
ORIGIN = "imk-edit-batch"  # whose step-by-step undo the tools of a batch write to: nobody's, it is thrown away


class Staging:
    """The copy a batch works on, and a short memory of who changed what since which revision."""

    def __init__(self, core):
        self.local, self.log, self.guard = threading.local(), {}, threading.Lock()
        self.core = core
        read, mutate, store, save = core.get_project, core.mutate, core._store, core.save_project

        def get_project(project_id):
            doc = getattr(self.local, "doc", None)
            return deepcopy(doc) if doc is not None and core.safe_id(project_id) == doc["id"] else read(project_id)

        def staged_mutate(project_id, expected_revision, command, fn, origin_id=""):
            doc = getattr(self.local, "doc", None)
            if doc is None:
                return mutate(project_id, expected_revision, command, fn, origin_id)
            try:
                if core.safe_id(project_id) != doc["id"]:
                    raise ValueError("A batch edits one project.")
                if expected_revision is None or int(expected_revision) != doc["revision"]:
                    return dict(ok=False, code="revision_conflict", error="The project changed.", revision=doc["revision"])
                new = fn(deepcopy(doc))
                if isinstance(new, dict) and new.get("ok") is False:
                    return new
                if not isinstance(new, dict):
                    raise ValueError("The edit must return a project object.")
                self.local.doc = dict(new, revision=doc["revision"] + 1)
                return dict(ok=True, item=deepcopy(self.local.doc), revision=self.local.doc["revision"])
            except Exception as exc:
                return core._error(exc)

        def save_project(*args, **kwargs):
            if getattr(self.local, "doc", None) is not None:
                return dict(ok=False, code="invalid_input", error="This tool saves the whole project and can't be part of a batch.")
            return save(*args, **kwargs)

        def logged_store(project_id, doc, before, command, origin_id):
            note = self.note(doc, before, command)
            result = store(project_id, doc, before, command, origin_id)
            if note and result.get("ok"):
                with self.guard:
                    self.log[project_id] = (self.log.get(project_id, []) + [dict(note, revision=result["revision"])])[-200:]
            return result

        core.get_project, core.mutate, core._store, core.save_project = get_project, staged_mutate, logged_store, save_project

    @staticmethod
    def note(doc, before, command):
        try:
            if not before:
                return None
            old = {q["id"]: q for q in tl.sequence_list(before["video"])}
            rows = []
            for q in tl.sequence_list(doc["video"]):
                if q != old.get(q["id"]) and q["id"] in old:
                    diff = changes.between(dict(old[q["id"]], clips=old[q["id"]].get("clips") or []), dict(q, clips=q.get("clips") or []))
                    rows += [dict(r, sequence_id=q["id"]) for r in changes.describe(diff, doc["video"].get("media"))[:20]]
            return dict(by=command, changes=rows[:40])
        except Exception:
            return None  # a save never fails because of this memory

    def since(self, project_id, revision, now):
        """What was saved after ``revision``, or None when this session did not see all of it."""
        with self.guard:
            rows = [r for r in self.log.get(project_id, []) if revision < r["revision"] <= now]
        return rows if len(rows) == now - revision else None

    def run(self, doc, work):
        """work() with the project as a copy; returns (its result, the copy afterwards)."""
        self.local.doc = deepcopy(doc)
        try:
            return work(), self.local.doc
        finally:
            self.local.doc = None


def number(value, name, low=None):
    value = tl.number(value, name)
    if low is not None and value < low:
        raise ValueError(name + " is too small")
    return value


def rate(timebase):
    if isinstance(timebase, dict):
        return number(timebase.get("fpsNum", 30), "fpsNum", 1) / number(timebase.get("fpsDen", 1), "fpsDen", 1)
    return float(number(timebase or 30, "fps", 1))


def span(scope, fps):
    """The scope in seconds: {start, end}, or {startFrame, endFrameExclusive}."""
    if not scope:
        return None
    if not isinstance(scope, dict) or set(scope) not in ({"start", "end"}, {"startFrame", "endFrameExclusive"}):
        raise ValueError("scope is {start, end} in seconds or {startFrame, endFrameExclusive}")
    a, b = (number(scope[k], k, 0) for k in (("start", "end") if "start" in scope else ("startFrame", "endFrameExclusive")))
    if b <= a:
        raise ValueError("scope ends before it starts")
    return (a, b) if "start" in scope else (a / fps, b / fps)


def guarded(protect, row, media):
    """(names, picture areas) of the protect list."""
    names, areas = [], []
    if not isinstance(protect or [], list):
        raise ValueError("protect must be a list")
    for p in protect or []:
        if isinstance(p, dict):
            rect = p.get("rect")
            if not p.get("name") or not isinstance(rect, list) or len(rect) != 4 or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1 for v in rect) \
                    or rect[0] + rect[2] > 1.0001 or rect[1] + rect[3] > 1.0001:
                raise ValueError("A protected picture area is {name, rect: [x, y, width, height]} with parts of the footage's picture from 0 to 1")
            areas.append({k: p[k] for k in ("name", "rect", "clip_id", "media_id") if p.get(k)})
        elif p in ("track.locked", "captions", "captions.manual"):
            names.append(p)
        elif isinstance(p, str) and p[:5] == "clip:" and any(c["id"] == p[5:] for c in row["clips"]):
            names.append(p)
        elif isinstance(p, str) and p[:6] == "track:" and any(l["id"] == p[6:] for l in row["lanes"]):
            names.append(p)
        else:
            raise ValueError(str(p) + " can't be protected by that name. Use track.locked, captions, captions.manual, clip:<id>, track:<id>, or for a "
                             "part of the picture {name, rect: [x, y, width, height]} with values from 0 to 1.")
    return names, areas


def build(api, core, actions):
    if not hasattr(core, "staging"):
        core.staging = Staging(core)
    staging = core.staging
    tried, mutex = {}, threading.RLock()

    def fail(exc, code="invalid_edit"):
        return dict(ok=False, code="scope_locked" if isinstance(exc, PermissionError) else code, error=str(exc) or type(exc).__name__)

    def tool_of(op):
        name = op if op.startswith("imk_") else "imk_" + op.replace(".", "_")
        fn = actions.get(name)
        parts = str(getattr(fn, "__module__", "")).split(".")
        code = getattr(fn, "__code__", None)
        takes = code.co_varnames[:code.co_argcount + code.co_kwonlyargcount] if code else ()
        # Only tools that save a project (they take expected_revision or origin_id): anything else could render, pay or
        # start a job. A translation also remembers its lines outside the project, and tracking saves when it is done.
        if fn is None or not EDITING & set(parts) or "project_id" not in takes or not {"expected_revision", "origin_id"} & set(takes) \
                or re.search(r"undo|redo|history|trailer_build|translate|track_start", name):
            return None, ()
        return fn, takes

    def filled(value, names):
        if isinstance(value, str) and value.startswith("$") and value[1:] in names:
            return names[value[1:]]
        if isinstance(value, list):
            return [filled(v, names) for v in value]
        return {k: filled(v, names) for k, v in value.items()} if isinstance(value, dict) else value

    def perform(pid, sid, commands, fps):
        """Run the commands on the copy. Raises ValueError naming the command that failed."""
        names, done = {}, []
        for index, command in enumerate(commands):
            command = command if isinstance(command, dict) else {}
            op = str(command.get("op") or "")
            values = filled({k: v for k, v in command.items() if k not in ("op", "as")}, names)
            before = staging.local.doc
            here = {c["id"] for c in changes.sequence(before, sid)["clips"]}
            action = re.sub(r"^(imk_)?timeline[._]", "", op).replace(".", "_")
            told = {}
            try:
                if action in STEPS:
                    payload = values.get("payload", {k: v for k, v in values.items() if k != "context"})
                    row = changes.sequence(before, sid)
                    reduced = tl.reduce(changes.state_of(row, before["video"]["media"]), action, payload, dict(dict(snap=False, fps=fps), **(values.get("context") or {})))
                    result, told = reduced["state"], {k: v for k, v in reduced["uiEffects"].items() if k in ("applied", "limited", "speed")}
                    diff = changes.between(row, {k: result[k] for k in row})
                    diff["media"] = changes._pairs(changes._by_id(before["video"]["media"]), changes._by_id(result["media"]))
                    staging.local.doc = changes.put(before, sid, diff)[0]
                else:
                    fn, takes = tool_of(op)
                    if fn is None:
                        raise ValueError("Unknown or not allowed in a batch. Use a timeline action (" + ", ".join(STEPS) + ") or an editing tool that takes expected_revision or origin_id.")
                    given = dict(values, project_id=pid)
                    if "expected_revision" in takes:
                        given["expected_revision"] = before["revision"]
                    if "sequence_id" in takes:
                        given["sequence_id"] = sid
                    if "origin_id" in takes:
                        given["origin_id"] = ORIGIN
                    result = fn(**given)
                    if not (isinstance(result, dict) and result.get("ok")):
                        raise ValueError(str((result or {}).get("error") or "The tool refused."))
            except (ValueError, KeyError, TypeError, ZeroDivisionError, PermissionError, AttributeError) as exc:
                text = ("%s is missing" % exc) if isinstance(exc, KeyError) else str(exc)
                raise ValueError("Command %d (%s): %s" % (index + 1, op or "no op", text)) from exc
            made = [c["id"] for c in changes.sequence(staging.local.doc, sid)["clips"] if c["id"] not in here]
            if command.get("as") and made:
                names[str(command["as"])] = made[0]
            done.append(dict(told, op=op, new_clips=made))
        return done

    def record_key(pid, operation_id):
        return "edit_batch." + pid + "." + operation_id

    def prune(pid):
        rows = sorted(core.data.items("edit_batch." + pid + ".").items(), key=lambda kv: (kv[1] or {}).get("at", 0))
        for key, _ in rows[:-KEEP]:
            core.data.delete(key)

    def stale(pid, doc, sid, base, attempt):
        """The answer to a base revision that is no longer the current one: refused, with what changed."""
        now, rows = int(doc.get("revision", 0)), None
        if attempt and attempt["revision"] == base:
            diff = changes.between(attempt["row"], changes.sequence(doc, sid))
            rows = [dict(changes=changes.describe(diff, doc["video"].get("media")))]
        elif base < now:
            rows = staging.since(pid, base, now)
        return dict(ok=False, code="revision_conflict", revision=now, base_revision=base, changed_since=rows,
                    error="The project changed from revision %s to %s, nothing was edited. " % (base, now) +
                    ("changed_since lists what is different. " if rows is not None else "What changed is not known here: read the video again. ") +
                    "Try again with base_revision=%s." % now)

    def imk_edit_batch(project_id="", sequence_id="", base_revision=0, operation_id="", mode="dry_run", commands=None, scope=None,
                       protect=None, review_frames=None, fps=30, origin_id=""):
        """Make many edits to one video as one step: try them first, then save them together; imk_edit_batch_undo takes
        them all back. mode="dry_run" changes nothing and returns the list of changes, the time range they touch, new
        problems and what is on screen at review_frames. mode="commit" with the same operation_id saves exactly what was
        tried (commands can be left out then). commands = [{op, ...}] in order: op is a timeline action with its
        imk_timeline_apply payload fields ({"op": "clip_patch", "clip_id": "c1", "patch": {...}}) or an editing tool's
        name with its arguments. "as": "b" names the clip a command makes; later commands use "$b". Times are seconds.
        scope {start, end} in seconds or {startFrame, endFrameExclusive} refuses changes outside it. protect: captions,
        captions.manual, clip:<id>, track:<id>, or {name, rect: [x, y, w, h]} for a part of the footage's picture (0 to 1)
        that must stay visible, like a timer. Locked tracks are always protected. review_frames are frame numbers at fps.
        An operation_id is used for one set of commands: the same again returns the first result."""
        try:
            pid, operation_id = core.safe_id(project_id), core.safe_id(operation_id)
            if mode not in ("dry_run", "commit"):
                raise ValueError("mode is dry_run or commit")
            if api.data.scope().get("readOnly"):
                raise PermissionError("This project can only be read")
            where = api.data.scope()
            slot = (where.get("kind"), where.get("spaceId") or where.get("teamId"), pid, operation_id)
            with mutex:
                attempt = tried.get(slot)
                saved = core.data.get(record_key(pid, operation_id))
                doc = core.get_project(pid)
                if doc is None:
                    return dict(ok=False, code="not_found", error="Project not found.")
                if not (doc.get("video") or {}).get("seqs"):
                    raise ValueError("This project has no video yet")
                if commands is None:
                    if saved and mode == "commit":
                        return dict(saved["result"], repeated=True, undone=bool(saved.get("undone")))
                    if not attempt:
                        raise ValueError("Give the commands: this operation_id was not tried in this session")
                    request = attempt["request"]
                else:
                    if not isinstance(commands, list) or not 1 <= len(commands) <= MAX_COMMANDS:
                        raise ValueError("commands is a list of 1 to %d edits" % MAX_COMMANDS)
                    request = dict(sequence_id=sequence_id or (saved or {}).get("sequence_id") or (attempt or {}).get("request", {}).get("sequence_id") or doc["video"]["seqCur"],
                                   commands=commands, scope=scope or None, protect=protect or [], review_frames=review_frames or [], fps=rate(fps))
                mark = hashlib.sha256(json.dumps(request, sort_keys=True, allow_nan=False).encode()).hexdigest()
                for known in (saved, attempt):
                    if known and known["mark"] != mark:
                        return dict(ok=False, code="operation_changed", error="The operation_id " + operation_id + " belongs to other commands. Use a new one.")
                if saved and (saved["state"] == "saved" or changes.put(doc, saved["sequence_id"], saved["diff"], False)[1] == []):
                    return dict(saved["result"], repeated=True, undone=bool(saved.get("undone")))
                base, sid = int(number(base_revision, "base_revision")), request["sequence_id"]
                row = changes.sequence(doc, sid)
                if base != int(doc.get("revision", 0)):
                    return stale(pid, doc, sid, base, attempt)
                if not (attempt and attempt["revision"] == base):
                    result = attempt_edit(pid, sid, doc, row, request, operation_id)
                    if not result.get("ok"):
                        return result
                    diff = result.pop("diff")
                    attempt = dict(mark=mark, request=deepcopy(request), revision=base, diff=diff, result=result, row=row)
                    tried[slot] = attempt
                    while len(tried) > 30:
                        tried.pop(next(iter(tried)))
                if mode == "dry_run" or changes.empty(attempt["diff"]):
                    return dict(deepcopy(attempt["result"]), mode=mode)
                return commit(pid, sid, base, operation_id, attempt, slot, origin_id)
        except (ValueError, KeyError, TypeError, PermissionError, OverflowError) as exc:
            return fail(exc)

    def attempt_edit(pid, sid, doc, row, request, operation_id):
        rate_, media = request["fps"], doc["video"].get("media") or []
        names, areas = guarded(request["protect"], row, media)
        limits = span(request["scope"], rate_)
        frames = request["review_frames"]
        if not isinstance(frames, list) or len(frames) > MAX_FRAMES or any(type(f) is not int or f < 0 for f in frames):
            raise ValueError("review_frames is a list of up to %d frame numbers" % MAX_FRAMES)
        try:
            steps, after = staging.run(doc, lambda: perform(pid, sid, request["commands"], rate_))
        finally:
            forget(pid, ORIGIN)
        diff = changes.difference(doc, after, sid)
        old, new = changes.state_of(row, media), changes.state_of(changes.sequence(after, sid), after["video"].get("media") or [])
        touched = changes.time_range(old, new, diff, rate_)
        result = dict(ok=True, operation_id=operation_id, sequence_id=sid, base_revision=doc["revision"], changed=not changes.empty(diff), commands=steps,
                      changes=changes.describe(diff, new["media"]), time_range=dict(start=round(touched[0], 3), end=round(touched[1], 3)) if touched else None,
                      duration=dict(before=round(tl.duration(old), 3), after=round(tl.duration(new), 3)))
        problems = changes.broken(old, diff, names)
        for area in areas:
            problems += changes.hidden(old, new, diff, area, rate_)
        if limits and touched and (touched[0] < limits[0] - touched[2] * 1.01 or touched[1] > limits[1] + touched[2] * 1.01):
            need = dict(start=min(limits[0], result["time_range"]["start"]), end=max(limits[1], result["time_range"]["end"]))
            problems.append(dict(protect="scope", start=result["time_range"]["start"], end=result["time_range"]["end"], needs_scope=need,
                                 text="The edit changes %s to %s, outside its scope. Make it smaller or ask for the scope in needs_scope." % (review.stamp(touched[0]), review.stamp(touched[1]))))
        known = {p["id"] for p in review.find(old)}
        result["warnings"] = [dict(code=p["code"], clip_id=p["clip_id"], time=p["time"], text=p["text"]) for p in review.find(new) if p["id"] not in known]
        if touched and not frames:
            first, last = math.ceil(touched[0] * rate_), max(0, math.ceil(touched[1] * rate_) - 1)
            frames = sorted({first, (first + last) // 2, last})
        result["review"] = [changes.at_frame(new, f, rate_) for f in frames]
        if problems:
            outside = all(p["protect"] == "scope" for p in problems)
            return dict(result, ok=False, code="outside_scope" if outside else "protected", problems=problems, error=problems[0]["text"] + " Nothing was edited.")
        return dict(result, diff=diff)

    def commit(pid, sid, base, operation_id, attempt, slot, origin_id):
        key = record_key(pid, operation_id)
        result = dict(deepcopy(attempt["result"]), mode="commit", revision=base + 1, undo="imk_edit_batch_undo(project_id, operation_id=\"" + operation_id + "\")")
        record = dict(id=operation_id, at=time.time(), sequence_id=sid, mark=attempt["mark"], diff=attempt["diff"], result=result, state="saving")
        if len(json.dumps(record)) > MAX_RECORD:
            raise ValueError("This is too much for one step. Split it into smaller ones.")

        def change(doc):
            new, clash = changes.put(doc, sid, attempt["diff"])
            if clash:
                raise ValueError("The video changed while saving")
            return new
        # The record comes first: after a crash a repeat can still tell whether the edit was saved.
        core.data.put(key, record)
        response = core.mutate(pid, base, "imk_edit_batch", change, origin_id=origin_id)
        if not response.get("ok"):
            core.data.delete(key)
            if response.get("code") == "revision_conflict":
                return stale(pid, core.get_project(pid), sid, base, attempt)
            return response
        core.data.put(key, dict(record, state="saved"))
        tried.pop(slot, None)
        prune(pid)
        forget(pid, origin_id)
        return result

    def forget(pid, origin_id):
        """The step-by-step undo holds whole older versions of the video: using one would wipe this step."""
        clear = actions.get("imk_timeline_history_clear")
        if clear:
            clear(project_id=pid, origin_id=origin_id)

    def imk_edit_batch_undo(project_id="", operation_id="", origin_id=""):
        """Take back everything one imk_edit_batch saved, in one step; without operation_id the latest one. Later edits
        to other clips stay. If something it changed was changed again since, nothing happens and changed_since says what."""
        try:
            pid = core.safe_id(project_id)
            with mutex:
                if operation_id:
                    record = core.data.get(record_key(pid, core.safe_id(operation_id)))
                else:
                    rows = [r for r in core.data.items("edit_batch." + pid + ".").values() if r and r["state"] == "saved" and not r.get("undone")]
                    record = max(rows, key=lambda r: r["at"], default=None)
                if not record:
                    return dict(ok=False, code="not_found", error="There is no saved batch to undo.")
                if record.get("undone"):
                    return dict(ok=True, operation_id=record["id"], repeated=True, undone=True)
                found = {}

                def change(doc):
                    new, clash = changes.put(doc, record["sequence_id"], record["diff"], False)
                    if clash:
                        return dict(ok=False, code="changed_since", changed_since=clash, error="Something this step changed was edited again. Nothing was undone.")
                    found["changes"] = changes.describe(changes.between(changes.sequence(doc, record["sequence_id"]), changes.sequence(new, record["sequence_id"])), new["video"].get("media"))
                    return new
                for _ in range(3):
                    doc = core.get_project(pid)
                    if doc is None:
                        return dict(ok=False, code="not_found", error="Project not found.")
                    response = core.mutate(pid, doc["revision"], "imk_edit_batch_undo", change, origin_id=origin_id)
                    if response.get("code") != "revision_conflict":
                        break
                if not response.get("ok"):
                    return response
                core.data.put(record_key(pid, record["id"]), dict(record, undone=True))
                forget(pid, origin_id)
                return dict(ok=True, operation_id=record["id"], undone=True, revision=response["revision"], changes=found["changes"])
        except (ValueError, KeyError, TypeError, PermissionError) as exc:
            return fail(exc)

    return dict(imk_edit_batch=imk_edit_batch, imk_edit_batch_undo=imk_edit_batch_undo)
