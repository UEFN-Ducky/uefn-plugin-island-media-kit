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
from .kerning import moves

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
    """Draws the lines of one style on strips of one size, where the preview draws them (cpPaint in ui/captions.js).

    Letters are drawn several times larger and then made small, and measured at a thousand pixels: at the size of a
    caption the font library only knows whole pixels, for the size of the letters and for the way to the next one."""

    def __init__(self, style, width, height, colors, lines):
        from ..edit.export_fonts import decode_faces
        from ..edit.export_text import _rgba
        self.style, unit = style, min(width, height) / 720
        self.faces = []
        for look in [STYLE] * (faces(style) != faces(STYLE)) + [style]:  # the last one that has a letter draws it
            row = dict(family=look["font"], weight=look["weight"], style="normal", resource_ids=[f["id"] for f in faces(look)])
            self.faces += decode_faces(dict(fonts=[row]), dict(font=look["font"], weight=look["weight"]))
        self.known, self.fonts, self.widths = glyphs(style), {}, {}
        self.size, self.outline = style["size"] * unit, style["outline"] * unit
        self.fine = min(8, max(1, math.ceil(160 / self.size)))
        self.width = width
        # As tall as the style's own number of lines, a caption never leaves the picture.
        box = self.size * (1.16 * style["lines"] + .64) + 2 * self.outline
        middle = min(height - box / 2, max(box / 2, style["y"] * height))
        reach = self.size * (1.16 * lines + .64) / 2 + self.outline + 2
        self.top = math.floor(middle - reach)
        self.middle = middle - self.top
        self.height = 2 * math.ceil((self.middle + reach) / 2)
        self.color, self.edge, self.hi = (_rgba(style[k], colors) for k in ("color", "outlineColor", "hi"))
        self.back = _rgba(style["bg"], colors) if style["bg"] else None

    def font(self, face, size):
        from ..edit.export_fonts import load_font
        key = face["id"], max(1, round(size))
        if key not in self.fonts:
            self.fonts[key] = load_font(face, size)
        return self.fonts[key]

    def letters(self, text, size):
        """[(letter, its font face, how far on the next one is)]"""
        from ..edit.export_fonts import line_runs
        for part, face in line_runs(text, self.faces):
            for letter, move in zip(part, moves(face, part)):
                if (letter, face["id"]) not in self.widths:
                    self.widths[letter, face["id"]] = self.font(face, 1000).getlength(letter) / 1000
                yield letter, face, (self.widths[letter, face["id"]] + move) * size

    def length(self, text, size):
        return sum(length for _, _, length in self.letters(text, size))

    def draw(self, lines, lit):
        from PIL import Image, ImageDraw
        if self.style["upper"]:
            lines = [line.upper() for line in lines]
        # A letter the font lacks is left out; imk_captions_check names it.
        lines = ["".join(c for c in line if c.isspace() or ord(c) in self.known) for line in lines]
        size = self.size
        widths = [self.length(line, size) for line in lines]
        widest = max(widths, default=0)
        # Too wide for the picture: drawn smaller rather than cut off.
        room = self.width * .94 - size * .64
        if widest > room:
            size *= room / widest * .99
            widths = [self.length(line, size) for line in lines]
            widest = max(widths)
        strip = Image.new("RGBA", (self.width, self.height), (0, 0, 0, 0))
        if not widest:
            return strip
        leading, pad, fine = size * 1.16, size * .32, self.fine
        # Only the part with letters is drawn large.
        left = max(0, math.floor(self.width / 2 - widest / 2 - pad - self.outline - 2))
        image = Image.new("RGBA", ((self.width - 2 * left) * fine, self.height * fine), (*self.edge[:3], 0))
        pen = ImageDraw.Draw(image)
        middle, top = self.width / 2 - left, self.middle - leading * len(lines) / 2
        if self.back:
            a, b, c, d = (v * fine for v in (middle - widest / 2 - pad, top - pad * .35, middle + widest / 2 + pad, top + leading * len(lines) + pad * .35))
            pen.rounded_rectangle((a, b, c - 1, d - 1), radius=size * .16 * fine, fill=self.back)
        number = 0
        for stroke in ([True, False] if self.outline else [False]):  # every outline under every letter
            number = 0
            for i, line in enumerate(lines):
                # A browser puts the line letters stand on at a whole pixel.
                x, y = middle - widths[i] / 2, math.floor(top + leading * (i + .5) + size * .35 + .5)
                for k, word in enumerate(line.split()):
                    color = self.hi if lit and lit[0] <= number <= lit[1] else self.color
                    for letter, face, length in self.letters(word, size):
                        font = self.font(face, size * fine)
                        if stroke:
                            pen.text((x * fine, y * fine), letter, font=font, anchor="ls", fill=self.edge, stroke_width=max(1, round(self.outline * fine)), stroke_fill=self.edge)
                        else:
                            pen.text((x * fine, y * fine), letter, font=font, anchor="ls", fill=color)
                        x += length
                    x += self.length(" ", size)
                    number += 1
        strip.paste(image.reduce(fine), (left, 0))
        return strip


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
    key = hashlib.sha256(json.dumps([4, timeline, style, width, height, str(rate), palette], sort_keys=True).encode("utf-8")).hexdigest()[:32]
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
