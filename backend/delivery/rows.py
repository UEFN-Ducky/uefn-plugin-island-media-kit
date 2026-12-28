"""What a project's delivery list may hold."""
from __future__ import annotations

from ..render.spec import RESOLUTIONS
from . import platforms
from .fit import check_choice

KINDS = ("mp4", "prores", "webm")
MOST = 60
TEXTS = dict(title=200, description=5000, tags=500)


def clean(rows):
    """Validated copy of the list; unknown fields are dropped, wrong values are refused."""
    if not isinstance(rows, list) or len(rows) > MOST:
        raise ValueError("rows is a list of at most %d deliveries." % MOST)
    out = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Every delivery must be an object.")
        platforms.get(row.get("place"))
        if row.get("kind") not in KINDS or row.get("resolution") not in RESOLUTIONS:
            raise ValueError("A delivery needs a kind (mp4, prores, webm) and a resolution of 480, 720, 1080, 1440 or 2160 lines.")
        sequence = row.get("sequence_id")
        if not isinstance(sequence, str) or not 0 < len(sequence) <= 80:
            raise ValueError("A delivery needs the sequence_id of its video.")
        fps, bitrate = check_choice(row.get("fps", 0), row.get("video_bitrate", 0))
        if (fps or bitrate) and row["kind"] != "mp4":
            raise ValueError("Only an MP4 can have its own frame rate or bitrate.")
        out.append(dict(place=row["place"], sequence_id=sequence, kind=row["kind"], resolution=row["resolution"],
                        **({"fps": fps} if fps else {}), **({"video_bitrate": bitrate} if bitrate else {})))
    if len({r["place"] for r in out}) != len(out):
        raise ValueError("Each place can be in the list once.")
    return out


def clean_texts(texts):
    """The words that go with every post: title, description, tags."""
    if not isinstance(texts, dict) or set(texts) - set(TEXTS):
        raise ValueError("texts holds title, description and tags.")
    out = {}
    for key, value in texts.items():
        if not isinstance(value, str) or len(value) > TEXTS[key]:
            raise ValueError("%s is a text of at most %d characters." % (key, TEXTS[key]))
        if value.strip():
            out[key] = value.strip()
    return out
