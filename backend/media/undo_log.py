"""Asset undo records (``assetundo.<id>``): what a media change replaced, for its Undo.

They are each PC's own (the manifest's ``data_local``): an Undo is run on the PC that made the
change, and as team docs they were most of what a team stored (5,674 of 8,658 on one team).
Only the newest :data:`KEEP` are kept: before, nothing ever removed one.
"""
from __future__ import annotations

import threading
import time
import uuid

PREFIX = "assetundo."
KEEP = 100
# Records removed by one write at most, so the write after an update (thousands of old ones)
# stays quick; the next writes take the rest.
TRIM_STEP = 500


_LAST = [0]
_LOCK = threading.Lock()


def new_id() -> str:
    """An id that sorts by when it was made: ``u``, the time in milliseconds (12 hex digits,
    never the same twice in this process), then random. Ids from before (plain uuid hex) sort
    ahead of every one of these, so they are the first to go."""
    with _LOCK:
        _LAST[0] = ms = max(int(time.time() * 1000), _LAST[0] + 1)
    return "u%012x%s" % (ms, uuid.uuid4().hex[:19])


def put(data, asset_id, before) -> str:
    """Keep ``before`` as the undo of a change to ``asset_id``; the oldest records past
    :data:`KEEP` go. Returns the record's id (what ``imk_asset_undo`` takes)."""
    undo_id = new_id()
    data.put(PREFIX + undo_id, {"asset_id": asset_id, "before": before})
    trim(data)
    return undo_id


def trim(data, keep: int = KEEP) -> int:
    """Delete the oldest records so at most ``keep`` remain (:data:`TRIM_STEP` a call). Returns
    how many went. Housekeeping: a store that can't list or delete right now loses nothing."""
    try:
        keys = sorted(k for k in data.keys(PREFIX) if isinstance(k, str))
        gone = keys[:max(0, len(keys) - keep)][:TRIM_STEP]
        for key in gone:
            data.delete(key)
        return len(gone)
    except Exception:  # noqa: BLE001 - the change itself is already saved
        return 0
