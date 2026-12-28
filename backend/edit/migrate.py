"""Project versions: upgrading old projects without changing them, their backup, and frame rounding.

An old project is upgraded in memory when it opens; what is stored changes only at the next save, after
the stored records were kept as a backup. A step may add fields, never change or drop a stored value:
`upgrade` checks that itself. Times stay the seconds they were saved as; the frame helpers below are for
new edits, so every tool rounds the same way.
"""
from __future__ import annotations

import base64
import copy
import hashlib
import json
import math
import zlib
from fractions import Fraction

CURRENT = 2
PART_CHARS = 700000   # one stored record holds at most 1 MB
NEWER = "This project was saved by a newer Island Media Kit. Update the plugin to edit it."


class MigrationError(ValueError):
    pass


def version(doc):
    """The version a project was saved as; projects from before versions count as 1."""
    value = (doc or {}).get("schema_version")
    return value if type(value) is int and value > 0 else 1


def _to_2(doc):
    """2 marks projects that may hold the new editing fields. A field at its default is not stored,
    so an old project needs none of them."""
    return doc


STEPS = {1: _to_2}


def changed(old, new, path="project"):
    """Path of the first old value that is missing or different in new, or None. Extra fields are fine."""
    if isinstance(old, dict) and isinstance(new, dict):
        for key, value in old.items():
            where = path + "." + str(key)
            if key not in new:
                return where
            found = changed(value, new[key], where)
            if found:
                return found
        return None
    if isinstance(old, list) and isinstance(new, list) and len(old) == len(new):
        for index, value in enumerate(old):
            found = changed(value, new[index], path + "[" + str(index) + "]")
            if found:
                return found
        return None
    return None if type(old) is type(new) and old == new else path


def upgrade(doc):
    """A copy of the project at the current version. Raises MigrationError and leaves doc alone when a
    step fails or touches a stored value, or when the project is newer than this plugin."""
    start = version(doc)
    if start > CURRENT:
        raise MigrationError(NEWER)
    result = copy.deepcopy(doc)
    for step in range(start, CURRENT):
        try:
            result = STEPS[step](result)
        except Exception as exc:
            raise MigrationError("The project could not be upgraded; the saved project is unchanged.") from exc
    if start < CURRENT:
        kept = {k: v for k, v in doc.items() if k != "schema_version"}
        where = changed(kept, result)
        if where:
            raise MigrationError("The upgrade would change " + where + "; the saved project is unchanged.")
    result["schema_version"] = CURRENT
    return result


def opened(doc):
    """The project as it opens: upgraded, or exactly as stored when that is not possible."""
    try:
        return upgrade(doc)
    except MigrationError:
        return doc


# --- backup -------------------------------------------------------------------------------------

def backup_key(project_id, number, part=0):
    # Under the project's sequences, so the storage cleanup removes it with the project. Ids hold no
    # dot, so it can't be mistaken for a sequence.
    return "sequence.{}.backup.v{}.{}".format(project_id, number, part)


def backup_rows(data, project_id):
    """[(key, record)] keeping the stored project, its sequences and media as they are now. Compressed:
    small, and the asset ids inside don't keep removed media from being cleaned up."""
    root = data.get("project." + project_id)
    video = root.get("video") or {}
    keys = ["project." + project_id]
    keys += ["sequence." + project_id + "." + sid for sid in video.get("seq_refs") or []]
    keys += ["media." + project_id + "." + mid for mid in video.get("media_refs") or []]
    records = {key: data.get(key) for key in keys}
    raw = json.dumps({k: v for k, v in records.items() if v is not None}, ensure_ascii=False).encode("utf-8")
    text = base64.b64encode(zlib.compress(raw, 6)).decode("ascii")
    parts = [text[i:i + PART_CHARS] for i in range(0, len(text), PART_CHARS)]
    common = dict(project_id=project_id, schema_version=version(root), revision=root.get("revision", 0),
                  sha256=hashlib.sha256(raw).hexdigest(), parts=len(parts))
    return [(backup_key(project_id, version(root), i), dict(common, data=part)) for i, part in enumerate(parts)]


def read_backup(data, project_id, number):
    """{key: record} as stored before the upgrade, or None when there is no backup."""
    head = data.get(backup_key(project_id, number))
    if not isinstance(head, dict):
        return None
    rows = [head] + [data.get(backup_key(project_id, number, i)) for i in range(1, head["parts"])]
    if any(not isinstance(row, dict) or row.get("sha256") != head["sha256"] for row in rows):
        raise MigrationError("The backup of this project is incomplete.")
    try:
        raw = zlib.decompress(base64.b64decode("".join(row["data"] for row in rows)))
    except (ValueError, zlib.error) as exc:
        raise MigrationError("The backup of this project is damaged.") from exc
    if hashlib.sha256(raw).hexdigest() != head["sha256"]:
        raise MigrationError("The backup of this project is damaged.")
    return json.loads(raw)


def build(api, core, actions):
    def imk_project_version_restore(project_id: str = "", version: int = 1, expected_revision: int | None = None, origin_id: str = "") -> dict:
        """Put a project back to how it was saved before its upgrade to a newer version. Edits made since
        are undone; Changes can bring them back."""
        return core.restore_version(project_id, version, expected_revision, origin_id)
    # The edit package's tools come in one go: features.py lists this module.
    from . import ops
    return dict(imk_project_version_restore=imk_project_version_restore, **ops.build(api, core, actions))


# --- frames -------------------------------------------------------------------------------------
# Round once, from exact time to the nearest frame, half a frame up. Ranges are half-open: the end
# frame belongs to the next clip, so two clips that touch never share a frame.

def rate(fps):
    """Exact frame rate. 23.976, 29.97, 59.94… are the broadcast rates n*1000/1001; "60000/1001" works too."""
    if isinstance(fps, bool):
        raise ValueError("Frame rate must be a number.")
    try:
        exact = Fraction(fps) if isinstance(fps, (int, str, Fraction)) else Fraction(repr(float(fps)))
    except (ValueError, TypeError, OverflowError, ZeroDivisionError) as exc:
        raise ValueError("Frame rate must be a number.") from exc
    if exact <= 0:
        raise ValueError("Frame rate must be above zero.")
    whole = math.ceil(exact)
    broadcast = Fraction(whole * 1000, 1001)
    if exact != whole and abs(exact - broadcast) < Fraction(1, 200):
        return broadcast
    return exact


def frame_at(seconds, fps):
    """The frame nearest to a time."""
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not math.isfinite(seconds):
        raise ValueError("Time must be a finite number.")
    return math.floor(Fraction(repr(seconds)) * rate(fps) + Fraction(1, 2))


def seconds_at(frame, fps):
    return float(Fraction(int(frame)) / rate(fps))


def snap(seconds, fps):
    """The time of the nearest frame; never more than half a frame away."""
    return seconds_at(frame_at(seconds, fps), fps)


def frames_in(start, end, fps):
    """The frames a time range covers."""
    return range(frame_at(start, fps), frame_at(end, fps))


def within_frame(a, b, fps):
    """True when two times are less than one frame apart."""
    return abs(Fraction(repr(a)) - Fraction(repr(b))) * rate(fps) < 1
