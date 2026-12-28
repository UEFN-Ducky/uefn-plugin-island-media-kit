"""The folder a place gets: video, cover, captions, text, a checklist to read and a manifest for programs.

Nothing in it names a folder of this PC, so it can be handed on as it is.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from ..render.runtime import _NO_WINDOW


def word(text):
    return re.sub(r"[^\w]+", "-", str(text or ""), flags=re.UNICODE).strip("-_")[:40]


def file_stem(project, revision, video, width, height, lang="", fps=0, bitrate=0):
    """driving_r042_shortA_es_1080x1920"""
    parts = [word(project) or "video", "r%03d" % revision, word(video), word(lang), "%dx%d" % (width, height),
             "%sfps" % fps if fps else "", "%gMbps" % (bitrate / 1e6) if bitrate else ""]
    return "_".join(p for p in parts if p)


def put(path, raw):
    """Write whole or not at all."""
    path = Path(path)
    part = path.with_name(path.name + ".part")
    try:
        part.write_bytes(raw if isinstance(raw, bytes) else raw.encode("utf-8"))
        os.replace(part, path)
    finally:
        part.unlink(missing_ok=True)
    return path


def copy(source, target):
    target = Path(target)
    part = target.with_name(target.name + ".part")
    try:
        shutil.copyfile(source, part)
        if part.stat().st_size != Path(source).stat().st_size:
            raise ValueError("The copy came out a different size; try again.")
        os.replace(part, target)
    finally:
        part.unlink(missing_ok=True)
    return target


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def frame(ffmpeg, video, target, t):
    """A cover taken from the video, for a project without artwork."""
    target = Path(target)
    run = subprocess.run([str(ffmpeg), "-nostdin", "-v", "error", "-y", "-ss", "%.3f" % t, "-i", str(video), "-frames:v", "1", "-q:v", "2", str(target)],
                         capture_output=True, timeout=120, creationflags=_NO_WINDOW)
    if run.returncode != 0 or not target.is_file():
        target.unlink(missing_ok=True)
        return None
    return target


def clock(t):
    return "%d:%02d" % (int(t) // 60, int(t) % 60)


def checklist(place, video, media, covers, captions, texts, findings, offset=0.0):
    """The page a person works through before posting."""
    def line(f):
        # The timeline can start before the exported part: here times count from the start of the file.
        return (clock(max(0, f["t"] - offset)) + "  " if f.get("t") is not None else "") + f["message"]
    out = ["%s: %s" % (place["label"], video), "",
           "Video     %s, %d×%d, %s, %g fps, %.1f MB" % (media["name"], media["width"], media["height"], clock(media["duration"]), round(media["fps"], 2), media["size"] / 1e6),
           "Cover     " + (", ".join(covers) or "none, make one in Thumbnails"),
           "Captions  " + (", ".join(captions) or "none in this video"),
           "Text      " + ("text.txt" if texts else "none yet, write a title and text"), ""]
    fix, better, look = ([f for f in findings if f["severity"] == s] for s in ("block", "suggestion", "review"))
    for title, rows, box in (("Fix before you post", fix, "[ ] "), ("Could be better", better, "- "), ("Look at these yourself", look, "[ ] ")):
        if rows:
            out += [title] + [box + line(f) for f in rows] + [""]
    if not fix:
        out += ["No rule we could measure is broken. The place still decides itself.", ""]
    open_rules = sorted({f["source"] for f in findings if f.get("source") and f.get("confirmed") is False})
    if open_rules:
        out += ["These limits were not confirmed at the source, read them before you rely on them"] + ["- " + s for s in open_rules] + [""]
    return "\n".join(out)


def manifest(path, campaign, items):
    return put(path, json.dumps(dict(version=1, campaign=campaign, deliveries=items), ensure_ascii=False, indent=1, sort_keys=True))
