"""What one post is: its states, the fingerprint an approval is tied to, times and outcomes.

A post is one file for one account on one service. Approving it signs exactly that account,
file and text; changing any of them takes the approval away.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

# state: what the person reads
STATES = {
    "draft": "Waiting for your OK",
    "approved": "Ready to send",
    "scheduled": "Scheduled",
    "sending": "Sending",
    "processing": "Uploaded, still processing",
    "published": "Posted",
    "needs_user": "Needs you",
    "failed": "Not posted",
    "unknown": "Not sure it posted",
    "cancelled": "Cancelled",
}
# A post in one of these may already be out there, or is on its way.
LIVE = ("approved", "scheduled", "sending", "processing", "published", "unknown")
MODES = {
    "now": "Send when you press Send",
    "native": "The service publishes it at the time, also with this PC off",
    "ducky": "Ducky sends it at the time; this PC must be on with Ducky open",
    "reminder": "Ducky reminds you at the time; you post it yourself",
}
PRIVACY = ("public", "unlisted", "private")
FILE_TYPES = {".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm", ".mkv": "video/x-matroska",
              ".gif": "image/gif", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
EDITABLE = ("account", "file", "text", "options", "privacy", "mode", "at", "zone", "route", "surface")


class Refused(Exception):
    """The service said no and nothing was posted; the person has to change something."""

    def __init__(self, message, code="refused", needs_user=True):
        super().__init__(message)
        self.code, self.needs_user = code, needs_user


class Transient(Exception):
    """Nothing was posted and the same request may work later."""

    def __init__(self, message, retry_after=None):
        super().__init__(message)
        self.retry_after = retry_after


class Lost(Exception):
    """The request that posts was sent and its answer never came: it may have posted."""


class Unsupported(Exception):
    """This service has no such operation."""


def sha256_file(path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def file_record(path) -> dict:
    p = Path(str(path or ""))
    if not p.is_file():
        raise ValueError("The file to post is not on this PC.")
    if p.suffix.lower() not in FILE_TYPES:
        raise ValueError("Only finished videos and pictures can be posted (" + ", ".join(FILE_TYPES) + ").")
    return dict(path=str(p), name=p.name, bytes=p.stat().st_size, mime=FILE_TYPES[p.suffix.lower()], sha256=sha256_file(p))


def _digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def fingerprint(row) -> str:
    """The exact post an approval covers. The file counts by its contents, never by its name."""
    return _digest(dict(id=row["id"], service=row["service"], surface=row.get("surface") or "", route=row["route"],
                        account=(row.get("account") or {}).get("id") or "", file=row["file"]["sha256"],
                        text=row.get("text") or {}, options=row.get("options") or {}, privacy=row.get("privacy") or "",
                        mode=row["mode"], at=row.get("at") or ""))


def content_key(row) -> str:
    """The same post again: same account, same file, same words."""
    return _digest([row["service"], row.get("surface") or "", (row.get("account") or {}).get("id") or "",
                    row["file"]["sha256"], row.get("text") or {}])


def iso(seconds) -> str:
    return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def seconds(text) -> float:
    return datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp()


def parse_when(at, zone="") -> str:
    """A wall time in a named zone (or a time with its offset) as UTC. A time the clock change
    skips or repeats is refused, so nobody has to guess which one was meant."""
    try:
        when = datetime.fromisoformat(str(at or "").strip().replace("Z", "+00:00"))
    except ValueError:
        raise ValueError("Give the time like 2027-03-28T18:00.") from None
    if when.tzinfo is None:
        if not zone:
            raise ValueError("Say which time zone the time is in, for example Europe/Berlin.")
        try:
            from zoneinfo import ZoneInfo
            tz = ZoneInfo(zone)
        except Exception:
            raise ValueError("That time zone is not known here; give the time with its offset, like 2027-03-28T18:00+02:00.") from None
        first, second = when.replace(tzinfo=tz, fold=0), when.replace(tzinfo=tz, fold=1)
        if first.utcoffset() != second.utcoffset():
            offsets = " or ".join(sorted({w.isoformat()[-6:] for w in (first, second)}))
            raise ValueError(f"The clocks change at that time in {zone}. Give it with its offset ({offsets}) or pick another time.")
        when = first
    return iso(when.timestamp())


def local_time(at, zone) -> str:
    """'2027-03-28 18:00 Europe/Berlin' for a UTC time, or UTC when the zone is not known here."""
    when = datetime.fromtimestamp(seconds(at), timezone.utc)
    try:
        from zoneinfo import ZoneInfo
        return when.astimezone(ZoneInfo(zone)).strftime("%Y-%m-%d %H:%M ") + zone
    except Exception:
        return when.strftime("%Y-%m-%d %H:%M UTC")


_SECRETISH = re.compile(r"(?i)((?:access_token|refresh_token|upload_id|client_secret|key)=)[^&\s\"']+|(bearer )\S+")


def scrub(text, keys=()) -> str:
    out = str(text or "")
    for key in keys:
        if key and len(key) >= 4:
            out = out.replace(key, "[key]")
    return _SECRETISH.sub(lambda m: (m.group(1) or m.group(2)) + "[key]", out)[:400]


def view(row) -> dict:
    """A post as the panel and tools see it."""
    out = {k: row.get(k) for k in ("id", "batch", "project_id", "service", "surface", "route", "account", "text",
                                   "options", "privacy", "mode", "at", "zone", "state", "problem", "next_try",
                                   "progress", "receipt", "handoff", "repost_of", "created", "updated")}
    out["file"] = {k: row["file"].get(k) for k in ("name", "bytes", "mime", "sha256")}
    out["label"] = STATES[row["state"]]
    if row["state"] == "published" and (row.get("receipt") or {}).get("visibility") == "private":
        out["label"] = "Posted, only you can see it"
    out["mode_note"] = MODES[row["mode"]]
    out["when"] = dict(utc=row["at"], local=local_time(row["at"], row.get("zone") or "")) if row.get("at") else None
    out["fingerprint"] = fingerprint(row)
    out["approved"] = (row.get("approval") or {}).get("fingerprint") == out["fingerprint"]
    out["attempts"] = [{k: a.get(k) for k in ("n", "started", "ended", "outcome", "message")} for a in row.get("attempts") or []]
    return out
