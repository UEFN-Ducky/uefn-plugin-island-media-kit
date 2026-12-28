"""Shown caption tracks in an export: each look a track takes is drawn once as a see-through strip with the
kit's own fonts, and ffmpeg lays the strips over the finished picture for the frames they belong to."""
from __future__ import annotations
import hashlib
import json
import math
import os
import shutil
import tempfile
import time
from fractions import Fraction
from pathlib import Path

from ..render import hooks
from .captions import STYLE, faces, glyphs, pieces, wrap

FOLDER = [None]  # api.local_dir (build sets it)
KEEP = 3 * 86400  # seconds a drawn track stays on disk
COLORS = {"bg": [0, 0, 0, 1], "fg-inverse": [255, 255, 255, 1], "amber": [245, 179, 66, 1]}  # without a captured Appearance


def looks(rows, style):
    """``[(start, end, lines, lit)]``: lit is how the words are coloured, (first, last) lit word or None."""
    out = []
    for i, row in enumerate(rows):
        # One caption at a time in a track: a later one takes over.
        stop = min(row["end"], rows[i + 1]["start"]) if i + 1 < len(rows) else row["end"]
        if stop <= row["start"]:
            continue
        starts = [w[0] for w in row["words"]]
        edges = [row["start"]] + [max(row["start"], s) for s in starts[1:]] + [stop]
        if style["mode"] == "pop":
            out += [(edges[k], min(stop, edges[k + 1]), [w[1]], None) for k, w in enumerate(row["words"])]
            continue
        lines = wrap(row["text"], int(style["chars"]))
        if style["mode"] == "plain":
            out.append((row["start"], stop, lines, None))
        else:
            out += [(edges[k], min(stop, edges[k + 1]), lines, (k if style["mode"] == "word" else 0, k)) for k in range(len(starts))]
    return [r for r in out if r[1] > r[0]]


class Brush:
    """Draws the lines of one style on strips of one size."""

    def __init__(self, style, width, height, colors, lines):
        from ..edit.export_fonts import decode_faces
        from ..edit.export_text import _rgba
        self.style, unit = style, min(width, height) / 720
        self.faces = []
        for look in [STYLE] * (faces(style) != faces(STYLE)) + [style]:  # the last one that has a letter draws it
            row = dict(family=look["font"], weight=look["weight"], style="normal", resource_ids=[f["id"] for f in faces(look)])
            self.faces += decode_faces(dict(fonts=[row]), dict(font=look["font"], weight=look["weight"]))
        self.known, self.fonts = glyphs(style), {}
        self.size, self.outline = style["size"] * unit, style["outline"] * unit
        self.leading, self.pad = self.size * 1.16, self.size * .32
        self.width = width
        self.height = 2 * math.ceil((self.leading * lines + 2 * self.pad + 2 * self.outline) / 2)
        self.top = int(min(height - self.height, max(0, round(style["y"] * height - self.height / 2))))
        self.color, self.edge, self.hi = (_rgba(style[k], colors) for k in ("color", "outlineColor", "hi"))
        self.back = _rgba(style["bg"], colors) if style["bg"] else None

    def runs(self, text):
        from ..edit.export_fonts import line_runs, load_font
        for part, face in line_runs(text, self.faces):
            if face["id"] not in self.fonts:
                self.fonts[face["id"]] = load_font(face, self.size)
            yield part, self.fonts[face["id"]]

    def length(self, text):
        return sum(font.getlength(part) for part, font in self.runs(text)) if text else 0.

    def draw(self, lines, lit):
        from PIL import Image, ImageDraw
        if self.style["upper"]:
            lines = [line.upper() for line in lines]
        # A letter the font lacks is left out; imk_captions_check names it.
        lines = ["".join(c for c in line if c.isspace() or ord(c) in self.known) for line in lines]
        widths = [self.length(line) for line in lines]
        widest = max(widths, default=0)
        # Too wide for the picture: drawn smaller rather than cut off.
        room = self.width * .94 - 2 * self.pad
        if widest > room and self.size > 8:
            keep = self.size, self.leading, self.fonts
            self.size, self.leading, self.fonts = self.size * room / widest * .99, self.leading * room / widest, {}
            try:
                return self.draw(lines, lit)
            finally:
                self.size, self.leading, self.fonts = keep
        image = Image.new("RGBA", (self.width, self.height), (*self.edge[:3], 0))
        pen = ImageDraw.Draw(image)
        middle, top = self.width / 2, self.height / 2 - self.leading * len(lines) / 2
        if self.back and widest:
            pen.rounded_rectangle((middle - widest / 2 - self.pad, top - self.pad * .35, middle + widest / 2 + self.pad, top + self.leading * len(lines) + self.pad * .35),
                                  radius=self.size * .16, fill=self.back)
        number = 0
        for stroke in ([True, False] if self.outline else [False]):  # every outline under every letter
            number = 0
            for i, line in enumerate(lines):
                x, y = middle - widths[i] / 2, top + self.leading * (i + .5) + self.size * .35
                for k, word in enumerate(line.split()):
                    color = self.hi if lit and lit[0] <= number <= lit[1] else self.color
                    for part, font in self.runs(word):
                        if stroke:
                            pen.text((x, y), part, font=font, anchor="ls", fill=self.edge, stroke_width=max(1, round(self.outline)), stroke_fill=self.edge)
                        else:
                            pen.text((x, y), part, font=font, anchor="ls", fill=color)
                        x += font.getlength(part)
                    x += self.length(" ")
                    number += 1
        return image


def _folder(key):
    root = Path(FOLDER[0]("captions") if callable(FOLDER[0]) else Path(tempfile.gettempdir()) / "imk-captions")
    root.mkdir(parents=True, exist_ok=True)
    for old in root.iterdir():
        try:
            if old.is_dir() and old.name != key and time.time() - old.stat().st_mtime > KEEP:
                shutil.rmtree(old, ignore_errors=True)
        except OSError:
            pass
    return root / key


def strips(seq, track, width, height, fps, origin, extent, colors):
    """Draw the track for ``origin..origin+extent``. Returns (ffconcat file, top) or None when it shows nothing."""
    style, rate = {**STYLE, **track["style"]}, Fraction(str(fps))
    frames = max(1, math.ceil(extent * rate))
    rows = [r for r in pieces(seq, track) if r["end"] > origin and r["start"] < origin + extent]
    timeline, at = [], 0
    for start, end, lines, lit in looks(rows, style):
        first, last = (min(frames, max(0, math.ceil((t - origin) * float(rate) - 1e-6))) for t in (start, end))
        first = max(first, at)
        if last <= first:
            continue
        if first > at:
            timeline.append((first - at, None, None))
        timeline.append((last - first, lines, lit))
        at = last
    if not at:
        return None
    if frames > at:
        timeline.append((frames - at, None, None))
    palette = {**COLORS, **(colors or {})}
    count = max(len(lines) for _, lines, _ in timeline if lines)
    key = hashlib.sha256(json.dumps([3, timeline, style, width, height, str(rate), palette], sort_keys=True).encode("utf-8")).hexdigest()[:32]
    folder, brush = _folder(key), Brush(style, width, height, palette, count)
    ready = folder / "list.ffconcat"
    if ready.is_file():
        os.utime(folder)
        return ready, brush.top
    folder.mkdir(parents=True, exist_ok=True)
    names, listing = {}, ["ffconcat version 1.0"]
    for length, lines, lit in timeline:
        look = json.dumps([lines, lit])
        if look not in names:
            names[look] = "%06d.png" % len(names)
            image = brush.draw(lines or [], lit)
            image.save(folder / names[look], compress_level=1)
        listing += ["file " + names[look], "duration %.9f" % float(length / rate)]
    listing.append("file " + names[look])  # the last length only counts when another file follows
    part = folder / "list.part"
    part.write_text("\n".join(listing) + "\n", encoding="utf-8")
    os.replace(part, ready)
    return ready, brush.top


def overlay(request, ctx):
    seq = request["sequence"]
    out = []
    for track in (seq.get("captions") or {}).get("tracks") or []:
        if track.get("show") is not True:
            continue
        made = strips(seq, track, ctx.w, ctx.h, ctx.fps, ctx.origin, ctx.extent, ctx.colors)
        if made is None:
            continue
        path, top = made
        source, label = ctx.input(path, "-f", "concat", "-safe", "0"), ctx.label()

        def wire(graph, src, dst, source=source, label=label, top=top):
            graph.append("%sformat=rgba,setpts=PTS-STARTPTS,fps=%s[%s]" % (source, ctx.fps, label))
            graph.append("[%s][%s]overlay=x=0:y=%d:format=auto:eof_action=repeat[%s]" % (src, label, top, dst))
        out.append(wire)
    return out


hooks.overlay(overlay)
