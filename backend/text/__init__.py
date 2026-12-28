"""Titles in any font, color, gradient and shadow, and words that move.

The clip fields are in ``style``, the fonts of this PC in ``fonts``; ui/text.js draws both the preview and,
loaded into the export's Edge page, the export.
"""
from __future__ import annotations

import base64
from pathlib import Path

from ..edit import export_fonts
from ..motion import templates
from ..motion.scene import SceneError
from . import style
from .fonts import MAX_FONT_BYTES, FontError, FontStore

PART = 384 * 1024
MAX_PALETTES = 50

style.add_fields()


def _shown(row):
    return {k: row[k] for k in ("sha256", "name", "style", "licence", "restricted", "variable")}


def _note(row):
    if row["restricted"]:
        return "This font says it may not be embedded. Check its licence before you publish the video."
    return "Check that the licence of this font allows videos."


def build(api, core, actions):
    data, store = api.data, FontStore(Path(api.local_dir("text-fonts")))
    export_fonts.local_font = store.read
    waiting = {}

    def failed(exc):
        return dict(ok=False, code="text_font_failed", error=str(exc))

    def imk_text_fonts(query: str = "", installed: bool = True) -> dict:
        """Fonts for titles: the added ones (use their sha256 in a title's fontFile field) and, with installed,
        the ones this PC has (add one with imk_text_font_add and its path). query filters by name."""
        wanted = str(query or "").strip().lower()
        hit = lambda row: wanted in (row["name"] + " " + row["style"]).lower()
        found = [r for r in store.installed() if hit(r)] if installed else []
        return dict(ok=True, added=[_shown(r) for r in store.added() if hit(r)], installed=found[:400], more=max(0, len(found) - 400))

    def imk_text_font_add(path: str = "", licence: str = "") -> dict:
        """Add a font file (.ttf, .otf, .woff, .woff2) of this PC for titles. licence is a note kept with it.
        The file stays on this PC: a team gets the font's name, not the font."""
        try:
            if not str(path or "").strip():
                raise FontError("Give the path of a font file.")
            row = store.add_file(path, licence)
            return dict(ok=True, font=_shown(row), note=_note(row), set=dict(fontFile=dict(sha256=row["sha256"], name=row["name"], style=row["style"])))
        except FontError as exc:
            return failed(exc)

    def imk_text_font_remove(sha256: str = "") -> dict:
        """Take an added font off this PC's list. Titles that use it need another font or the file again."""
        try:
            return dict(ok=True, font=_shown(store.remove(sha256)))
        except FontError as exc:
            return failed(exc)

    def imk_text_font_upload(name: str = "", part: int = 0, parts: int = 1, b64: str = "", licence: str = "", upload_id: str = "") -> dict:
        """A font file picked in the panel, in parts."""
        try:
            part, parts = int(part), int(parts)
            if not 0 <= part < parts <= MAX_FONT_BYTES // PART + 1 or not upload_id:
                raise FontError("The font did not arrive whole. Pick it again.")
            if part == 0:
                waiting.clear()  # one font at a time; a stopped upload leaves nothing behind
                waiting[upload_id] = []
            got = waiting.get(upload_id)
            if got is None or len(got) != part:
                raise FontError("The font did not arrive whole. Pick it again.")
            got.append(base64.b64decode(str(b64), validate=True))
            if part + 1 < parts:
                return dict(ok=True, waiting=True)
            row = store.add(b"".join(waiting.pop(upload_id)), Path(str(name)).stem, licence)
            return dict(ok=True, font=_shown(row), note=_note(row))
        except FontError as exc:
            return failed(exc)
        except ValueError:
            return failed("The font did not arrive whole. Pick it again.")

    def imk_text_font_data(sha256: str = "", part: int = 0) -> dict:
        """The bytes of an added font for the preview, in parts."""
        try:
            raw, row = store.read(sha256)
        except FontError:
            return dict(ok=False, code="text_font_missing", error="This font is not on this PC.")
        parts, part = max(1, -(-len(raw) // PART)), max(0, int(part))
        return dict(ok=True, part=part, parts=parts, variable=row["variable"], b64=base64.b64encode(raw[part * PART:(part + 1) * PART]).decode("ascii"))

    def imk_text_palettes(name: str = "", colors: list = None, remove: bool = False) -> dict:
        """Saved color palettes for titles. With name and colors a palette is saved, with name and remove it goes;
        without a name they are listed."""
        saved = data.get("text.palettes")
        saved = dict(saved) if isinstance(saved, dict) else {}
        name = str(name or "").strip()[:60]
        try:
            if name and remove:
                saved.pop(name, None)
            elif name:
                if not isinstance(colors, list) or not 1 <= len(colors) <= 24:
                    raise ValueError("A palette takes 1 to 24 colors.")
                if name not in saved and len(saved) >= MAX_PALETTES:
                    raise ValueError("There are already %d palettes. Remove one first." % MAX_PALETTES)
                saved[name] = [style.color(c) for c in colors]
        except ValueError as exc:
            return dict(ok=False, code="palette_refused", error=str(exc))
        if name:
            data.put("text.palettes", saved)
        return dict(ok=True, palettes=[dict(name=n, colors=c) for n, c in sorted(saved.items())])

    def imk_text_template(template: str = "", params: dict = None) -> dict:
        """The scene of one template with these values, for the preview; without a template every template with its
        fields and a scene for its picture."""
        try:
            if template:
                return dict(ok=True, html=templates.build_scene(template, params))
            rows = templates.describe()
            for row in rows:
                row.update(html=templates.build_scene(row["id"]), at=round(.55 * templates.resolve_params(row["id"])["duration"], 2))
            return dict(ok=True, templates=rows)
        except SceneError as exc:
            return dict(ok=False, code="template_refused", error=str(exc))

    imk_text_font_upload.panel_only = imk_text_font_data.panel_only = imk_text_template.panel_only = True
    return {f.__name__: f for f in (imk_text_fonts, imk_text_font_add, imk_text_font_remove, imk_text_font_upload,
                                    imk_text_font_data, imk_text_palettes, imk_text_template)}
