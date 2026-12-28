"""How far a font moves two neighbouring letters together or apart. The browser does this in the preview; Pillow
only does it for old fonts, unless it was built with a text shaper. Reads the pair table (GPOS) of a TrueType or
OpenType font, at the weight a variable font is set to. A font it can't read has no kerning, never an error.

The kit's fonts are packed as WOFF2, which nothing in the app can open for us, so kerning-v1.json holds the tables
needed here: {sha256 of the font: them, as a font file without letters}. After a change of render/fonts-v1.json,
with fontTools and brotli installed:  python backend/speech/kerning.py"""
from __future__ import annotations
import base64
from functools import lru_cache
import json
from pathlib import Path
import struct
import unicodedata
import zlib

FILE = Path(__file__).with_name("kerning-v1.json")
TABLES = ("GDEF", "GPOS", "cmap", "fvar", "head")

SCRIPTS = dict(CYRILLIC=b"cyrl", GREEK=b"grek", LATIN=b"latn", ARMENIAN=b"armn", GEORGIAN=b"geor", HEBREW=b"hebr", ARABIC=b"arab", THAI=b"thai")


def _bits(value):
    return bin(value & 0xFFFF).count("1")


class Kerning:
    def __init__(self, raw, weight):
        self.raw, self.weight = raw, weight
        self.tables = {}
        for i in range(self.u16(4)):
            tag, _, at, _ = struct.unpack_from(">4sLLL", raw, 12 + i * 16)
            self.tables[tag] = at
        self.unit = self.u16(self.tables[b"head"] + 18)
        self.letters = self._letters(self.tables[b"cmap"])
        self.regions, self.store = [], 0
        gdef = self.tables.get(b"GDEF")
        if gdef and self.u32(gdef) >= 0x00010003 and self.u32(gdef + 14) and b"fvar" in self.tables:
            self.store = gdef + self.u32(gdef + 14)
            self.regions = self._regions(self.store + self.u32(self.store + 2))
        self.lookups, self.read = {}, {}

    def u16(self, at):
        return struct.unpack_from(">H", self.raw, at)[0]

    def s16(self, at):
        return struct.unpack_from(">h", self.raw, at)[0]

    def u32(self, at):
        return struct.unpack_from(">L", self.raw, at)[0]

    def row(self, at, count):
        return struct.unpack_from(">%dH" % count, self.raw, at)

    def _letters(self, cmap):
        """{character: glyph}"""
        found = {}
        for i in range(self.u16(cmap + 2)):
            platform, encoding, at = struct.unpack_from(">HHL", self.raw, cmap + 4 + i * 8)
            if platform == 0 or (platform == 3 and encoding in (1, 10)):
                found[self.u16(cmap + at)] = cmap + at
        out = {}
        if 12 in found:
            at = found[12]
            for i in range(self.u32(at + 12)):
                first, last, glyph = struct.unpack_from(">LLL", self.raw, at + 16 + i * 12)
                out.update((c, glyph + c - first) for c in range(first, last + 1))
        elif 4 in found:
            at = found[4]
            n = self.u16(at + 6) // 2
            ends, starts, deltas, ranges = self.row(at + 14, n), self.row(at + 16 + 2 * n, n), self.row(at + 16 + 4 * n, n), at + 16 + 6 * n
            for i in range(n):
                offset = self.u16(ranges + 2 * i)
                for c in range(starts[i], min(ends[i], 0xFFFE) + 1):
                    glyph = self.u16(ranges + 2 * i + offset + 2 * (c - starts[i])) if offset else c
                    if glyph:
                        out[c] = (glyph + deltas[i]) & 0xFFFF
        return out

    # ---- variable fonts: how much of each stored difference counts at this weight

    def _regions(self, at):
        fvar = self.tables[b"fvar"]
        first, count, size = fvar + self.u16(fvar + 4), self.u16(fvar + 8), self.u16(fvar + 10)
        places = []
        for i in range(count):
            tag, low, default, high = struct.unpack_from(">4slll", self.raw, first + i * size)
            want = min(high, max(low, self.weight * 65536)) if tag == b"wght" else default
            places.append((want - default) / ((high - default) if want > default else (default - low) or 1) if want != default else 0.)
        axes, regions, out = self.u16(at), self.u16(at + 2), []
        for r in range(regions):
            part = 1.
            for a in range(axes):
                low, peak, high = (v / 16384 for v in struct.unpack_from(">hhh", self.raw, at + 4 + (r * axes + a) * 6))
                here = places[a]
                if peak == 0 or here == peak:
                    continue
                if not low < here < high:
                    part = 0.
                elif here < peak:
                    part *= (here - low) / (peak - low)
                else:
                    part *= (high - here) / (high - peak)
            out.append(part)
        return out

    def _varied(self, at):
        """The difference a value has at this weight; ``at`` is its variation index."""
        outer, inner, kind = self.row(at, 3)
        if kind != 0x8000 or not self.store or outer >= self.u16(self.store + 6):
            return 0.
        data = self.store + self.u32(self.store + 8 + 4 * outer)
        items, wide, count = self.row(data, 3)
        if inner >= items:
            return 0.
        many, words = bool(wide & 0x8000), wide & 0x7FFF
        big, small = ("l", "h") if many else ("h", "b")
        shape = ">" + big * words + small * (count - words)
        values = struct.unpack_from(shape, self.raw, data + 6 + 2 * count + inner * struct.calcsize(shape))
        return sum(v * self.regions[r] for v, r in zip(values, self.row(data + 6, count)))

    def _advance(self, at, form, base):
        """The change of the way to the next letter in a value record at ``at``."""
        if not form & 4:
            return 0.
        value = self.s16(at + 2 * _bits(form & 3))
        if form & 0x40:
            more = self.u16(at + 2 * _bits(form & 0x3F))
            value += self._varied(base + more) if more else 0
        return value

    # ---- the pair table

    def _covered(self, at):
        kind, count = self.row(at, 2)
        if kind == 1:
            return {g: i for i, g in enumerate(self.row(at + 4, count))}
        out = {}
        for i in range(count):
            first, last, index = self.row(at + 4 + i * 6, 3)
            out.update((g, index + g - first) for g in range(first, last + 1))
        return out

    def _classes(self, at):
        if self.u16(at) == 1:
            first, count = self.row(at + 2, 2)
            return {first + i: c for i, c in enumerate(self.row(at + 6, count))}
        out = {}
        for i in range(self.u16(at + 2)):
            first, last, kind = self.row(at + 4 + i * 6, 3)
            out.update((g, kind) for g in range(first, last + 1))
        return out

    def _pairs(self, script):
        """The pair tables a script uses: [[table, ...], ...], in the font's order."""
        gpos = self.tables[b"GPOS"]
        scripts, features, lookups = (gpos + self.u16(gpos + n) for n in (4, 6, 8))
        there = {self.raw[scripts + 2 + 6 * i:scripts + 6 + 6 * i]: scripts + self.u16(scripts + 6 + 6 * i) for i in range(self.u16(scripts))}
        at = there.get(script) or there.get(b"DFLT") or there.get(b"latn")
        if not at or not self.u16(at):
            return []
        language, chosen = at + self.u16(at), set()
        for f in self.row(language + 6, self.u16(language + 4)):
            if self.raw[features + 2 + 6 * f:features + 6 + 6 * f] == b"kern":
                feature = features + self.u16(features + 6 + 6 * f)
                chosen.update(self.row(feature + 4, self.u16(feature + 2)))
        out = []
        for n in sorted(chosen):
            lookup, tables = lookups + self.u16(lookups + 2 + 2 * n), []
            kind = self.u16(lookup)
            for offset in self.row(lookup + 6, self.u16(lookup + 4)):
                table, real = lookup + offset, kind
                if kind == 9:  # the table is somewhere further on
                    real, table = self.u16(table + 2), table + self.u32(table + 4)
                if real == 2:
                    tables.append(table)
            out.append(tables)
        return out

    def _pair(self, table, a, b):
        """The move for two glyphs, or None when this table says nothing about them."""
        if table not in self.read:
            kind = self.u16(table)
            self.read[table] = (kind, self._covered(table + self.u16(table + 2)),
                                *((self._classes(table + self.u16(table + 8)), self._classes(table + self.u16(table + 10))) if kind == 2 else ()))
        kind, covered, *classes = self.read[table]
        if a not in covered:
            return None
        one, two = self.row(table + 4, 2)
        size = 2 * (_bits(one) + _bits(two))
        if kind == 2:
            seconds = self.u16(table + 14)
            return self._advance(table + 16 + (classes[0].get(a, 0) * seconds + classes[1].get(b, 0)) * size, one, table)
        pairs = table + self.u16(table + 10 + 2 * covered[a])
        for i in range(self.u16(pairs)):
            at = pairs + 2 + i * (2 + size)
            if self.u16(at) == b:
                return self._advance(at + 2, one, pairs)
        return None

    def moves(self, text):
        """For every letter how much further (or less far) the next one is, as a share of the font size."""
        script = next((SCRIPTS[name] for name in (unicodedata.name(c, "").split(" ")[0] for c in text) if name in SCRIPTS), b"latn")
        if script not in self.lookups:
            self.lookups[script] = self._pairs(script)
        glyphs, out = [self.letters.get(ord(c), 0) for c in text], [0.] * len(text)
        for i in range(len(text) - 1):
            for tables in self.lookups[script]:
                out[i] += next((m for m in (self._pair(t, glyphs[i], glyphs[i + 1]) for t in tables) if m is not None), 0.) / self.unit
        return out


_FONTS = {}


@lru_cache(maxsize=1)
def stored():
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


@lru_cache(maxsize=4096)
def _moves(key, text):
    font = _FONTS.get(key)
    try:
        return tuple(font.moves(text)) if font else (0.,) * len(text)
    except (struct.error, IndexError, KeyError):
        return (0.,) * len(text)


def moves(face, text):
    """``Kerning.moves`` for one of the kit's font faces (edit/export_fonts.py decode_faces)."""
    key = (face["sha256"], face["weight"])
    if key not in _FONTS:
        try:
            packed = stored().get(face["sha256"])
            font = Kerning(zlib.decompress(base64.b64decode(packed)) if packed else face["bytes"], face["weight"])
            _FONTS[key] = font if b"GPOS" in font.tables else None
        except (struct.error, IndexError, KeyError, ValueError, zlib.error):
            _FONTS[key] = None
    return _moves(key, text)


def write_file():
    """Take the tables out of the kit's fonts (a developer's step, see the top)."""
    import hashlib
    import io
    from fontTools.ttLib import TTFont
    out = {}
    for bundle in json.loads((Path(__file__).parents[1] / "render" / "fonts-v1.json").read_text(encoding="utf-8")).values():
        for packed in bundle["encoded"].values():
            raw = base64.b64decode(packed.split(",")[-1])
            font = TTFont(io.BytesIO(raw))
            parts = [(tag, font.getTableData(tag)) for tag in TABLES if tag in font]
            head, body, at = struct.pack(">4sHHHH", b"\0\1\0\0", len(parts), 0, 0, 0), b"", 12 + 16 * len(parts)
            for tag, data in parts:
                head += struct.pack(">4sLLL", tag.encode(), 0, at + len(body), len(data))
                body += data + b"\0" * (-len(data) % 4)
            out[hashlib.sha256(raw).hexdigest()] = base64.b64encode(zlib.compress(head + body, 9)).decode("ascii")
    FILE.write_text(json.dumps(out, indent=0, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(len(out), "fonts,", FILE.stat().st_size, "bytes")


if __name__ == "__main__":
    write_file()
