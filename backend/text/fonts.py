"""Fonts of this PC for titles: found where the system keeps them, or added from a file.

A font that is used is copied into this plugin's own folder on this PC, named by its content. It is never
synced or put into a project: a project only holds the font's name and fingerprint, because most licences
allow using a font in a video but not passing the file on.
"""
from __future__ import annotations

import hashlib
import json
import os
import struct
import sys
import threading
from pathlib import Path

MAX_FONT_BYTES = 40 * 1024 * 1024
MAX_FONTS = 200
KINDS = {b"\x00\x01\x00\x00": ".ttf", b"true": ".ttf", b"OTTO": ".otf", b"wOF2": ".woff2", b"wOFF": ".woff"}
MIMES = {".ttf": "font/ttf", ".otf": "font/otf", ".woff": "font/woff", ".woff2": "font/woff2"}


class FontError(ValueError):
    pass


def _tables(raw):
    count = struct.unpack(">H", raw[4:6])[0]
    out = {}
    for i in range(count):
        tag, _, offset, length = struct.unpack(">4sIII", raw[12 + i * 16:28 + i * 16])
        out[tag] = raw[offset:offset + length]
    return out


def _names(table):
    _, count, strings = struct.unpack(">HHH", table[:6])
    found = {}
    for i in range(count):
        platform, _, language, name, length, offset = struct.unpack(">6H", table[6 + i * 12:18 + i * 12])
        raw = table[strings + offset:strings + offset + length]
        text = raw.decode("utf-16-be" if platform in (0, 3) else "latin-1", "replace").strip("\x00 ").strip()
        # English names win over every other language.
        if text and (name not in found or (platform, language) == (3, 0x409)):
            found[name] = text
    return found


def read_font(raw, fallback=""):
    """Name, style, licence text and whether the font forbids embedding. Raises FontError for anything else."""
    suffix = KINDS.get(bytes(raw[:4]))
    if raw[:4] == b"ttcf":
        raise FontError("This file holds several fonts (.ttc). Add a .ttf, .otf, .woff or .woff2 file.")
    if not suffix:
        raise FontError("This is not a font file. Add a .ttf, .otf, .woff or .woff2 file.")
    if len(raw) > MAX_FONT_BYTES:
        raise FontError("The font is larger than %d MB." % (MAX_FONT_BYTES // 1024 // 1024))
    info = dict(name=fallback or "Font", style="Regular", licence="", restricted=False, variable=False, suffix=suffix)
    if suffix in (".woff", ".woff2"):
        return info  # packed: the name comes from the file name
    try:
        tables = _tables(raw)
        names = _names(tables[b"name"])
        info.update(name=(names.get(16) or names.get(1) or info["name"])[:120], style=(names.get(17) or names.get(2) or "Regular")[:60],
                    licence=(names.get(13) or names.get(14) or "")[:600], variable=b"fvar" in tables)
        os2 = tables.get(b"OS/2") or b""
        info["restricted"] = len(os2) >= 10 and bool(struct.unpack(">H", os2[8:10])[0] & 2)
    except (struct.error, KeyError, IndexError):
        raise FontError("This font file is damaged.") from None
    return info


def system_folders():
    if sys.platform == "win32":
        return [Path(os.environ.get("WINDIR") or "C:/Windows") / "Fonts",
                Path(os.environ.get("LOCALAPPDATA") or "") / "Microsoft/Windows/Fonts"]
    if sys.platform == "darwin":
        return [Path("/Library/Fonts"), Path("/System/Library/Fonts"), Path.home() / "Library/Fonts"]
    return [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), Path.home() / ".local/share/fonts"]


class FontStore:
    """The fonts added on this PC: ``<sha256><suffix>`` files and one index beside them."""

    def __init__(self, folder, folders=system_folders):
        self.folder, self.folders = Path(folder), folders
        self._lock, self._installed = threading.Lock(), None

    def _index(self):
        try:
            rows = json.loads((self.folder / "fonts.json").read_text(encoding="utf-8"))
            return rows if isinstance(rows, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self, rows):
        part = self.folder / "fonts.json.part"
        part.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        part.replace(self.folder / "fonts.json")

    def added(self):
        return sorted(self._index().values(), key=lambda r: (r["name"].lower(), r["style"]))

    def installed(self):
        """Fonts the system has: name, style and where the file is. Read once per start."""
        if self._installed is None:
            rows = {}
            for folder in self.folders():
                if not str(folder) or not folder.is_dir():
                    continue
                for path in sorted(folder.rglob("*")):
                    if path.suffix.lower() not in (".ttf", ".otf"):
                        continue
                    try:
                        info = read_font(path.read_bytes(), path.stem)
                    except (OSError, FontError):
                        continue
                    rows.setdefault((info["name"], info["style"]), dict(name=info["name"], style=info["style"], path=str(path),
                                                                        restricted=info["restricted"]))
            self._installed = sorted(rows.values(), key=lambda r: (r["name"].lower(), r["style"]))
        return self._installed

    def add(self, raw, fallback="", licence=""):
        info = read_font(raw, fallback)
        sha = hashlib.sha256(raw).hexdigest()
        with self._lock:
            rows = self._index()
            if sha not in rows and len(rows) >= MAX_FONTS:
                raise FontError("This PC already has %d added fonts. Remove one first." % MAX_FONTS)
            self.folder.mkdir(parents=True, exist_ok=True)
            target = self.folder / (sha + info["suffix"])
            if not target.is_file() or target.stat().st_size != len(raw):
                part = target.with_suffix(".part")
                part.write_bytes(raw)
                part.replace(target)
            kept = rows.get(sha) or {}
            rows[sha] = dict(sha256=sha, size=len(raw), **dict(info, licence=str(licence).strip()[:600] or kept.get("licence") or info["licence"]))
            self._save(rows)
            return rows[sha]

    def add_file(self, path, licence=""):
        path = Path(str(path)).expanduser()
        try:
            if path.stat().st_size > MAX_FONT_BYTES:
                raise FontError("The font is larger than %d MB." % (MAX_FONT_BYTES // 1024 // 1024))
            raw = path.read_bytes()
        except OSError:
            raise FontError("That font file can't be read.") from None
        return self.add(raw, path.stem, licence)

    def remove(self, sha):
        with self._lock:
            rows = self._index()
            row = rows.pop(str(sha), None)
            if not row:
                raise FontError("That font is not in the list.")
            self._save(rows)
            (self.folder / (row["sha256"] + row["suffix"])).unlink(missing_ok=True)
            return row

    def read(self, sha):
        """The font's bytes, checked against its fingerprint."""
        row = self._index().get(str(sha))
        if row:
            try:
                raw = (self.folder / (row["sha256"] + row["suffix"])).read_bytes()
                if hashlib.sha256(raw).hexdigest() == row["sha256"]:
                    return raw, row
            except OSError:
                pass
        raise FontError("missing")
