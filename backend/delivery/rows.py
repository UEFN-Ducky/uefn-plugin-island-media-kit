"""What a project's delivery list may hold."""
from __future__ import annotations

from ..render.spec import RESOLUTIONS
from . import platforms

KINDS = ("mp4", "prores", "webm")
MOST = 60


def _text(value, most=80):
    if not isinstance(value, str) or not value or len(value) > most:
        raise ValueError("A delivery holds a short text where something else was given.")
    return value


def clean(rows, jobs=None):
    """Validated copy of the list; unknown fields are dropped, wrong values are refused."""
    if not isinstance(rows, list) or len(rows) > MOST:
        raise ValueError("rows is a list of at most %d deliveries." % MOST)
    out = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Every delivery must be an object.")
        platforms.get(row.get("place"))
        if row.get("kind") not in KINDS or row.get("resolution") not in RESOLUTIONS:
            raise ValueError("A delivery needs a kind (mp4, prores, webm) and a resolution of 480 to 2160 lines.")
        out.append(dict(place=row["place"], sequence_id=_text(row.get("sequence_id")), kind=row["kind"],
                        resolution=row["resolution"]))
    if len({r["place"] for r in out}) != len(out):
        raise ValueError("Each place can be in the list once.")
    kept = {}
    for key, job in list((jobs or {}).items())[-MOST:]:
        if isinstance(job, dict) and job.get("id"):
            size = job.get("size")
            kept[_text(key, 200)] = dict(id=_text(job["id"]), sig=_text(job.get("sig")),
                size=size if isinstance(size, int) and not isinstance(size, bool) and size > 0 else 0)
    return dict(rows=out, jobs=kept)
