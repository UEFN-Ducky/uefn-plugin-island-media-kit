"""The text fields this feature adds to a title, and what each may hold. ui/text.js draws them, in the
preview and in the export."""
from __future__ import annotations

import re

from ..edit.fields import Field, register

MOVES = ("typewriter", "highlight", "bounce", "slide", "reveal", "counter", "tracking")
UNITS = ("letter", "word", "line")
SHA = re.compile(r"[0-9a-f]{64}")


def color(value, what="A color"):
    from ..edit.export_text import _rgba
    from ..render.context import COLOR_KEYS
    try:
        _rgba(value, {key: [0, 0, 0, 1] for key in COLOR_KEYS})
    except ValueError:
        raise ValueError(what + " must look like #FFD400, #FFD40080 or rgba(255,212,0,0.5)") from None
    return str(value)


def _number(value, lo, hi, what):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not lo <= value <= hi:
        raise ValueError("%s goes from %g to %g" % (what, lo, hi))
    return value


def _only(value, keys, what):
    if not isinstance(value, dict) or set(value) - set(keys):
        raise ValueError("%s takes %s" % (what, ", ".join(keys)))


def gradient(value):
    _only(value, ("stops", "angle"), "gradient")
    stops = value.get("stops")
    if not isinstance(stops, list) or not 2 <= len(stops) <= 8 or not all(isinstance(s, list) and len(s) == 2 for s in stops):
        raise ValueError("gradient needs 2 to 8 stops, each [position 0 to 1, color]")
    return dict(stops=sorted(([_number(at, 0, 1, "A stop"), color(c)] for at, c in stops), key=lambda s: s[0]),
                angle=_number(value.get("angle", 90), -360, 360, "The gradient angle"))


def shadows(value):
    if len(value) > 6:
        raise ValueError("A title takes up to 6 shadows")
    out = []
    for row in value:
        _only(row, ("x", "y", "blur", "color"), "A shadow")
        out.append(dict(x=_number(row.get("x", 0), -500, 500, "Shadow x"), y=_number(row.get("y", 0), -500, 500, "Shadow y"),
                        blur=_number(row.get("blur", 0), 0, 500, "Shadow blur"), color=color(row.get("color", "#000000"))))
    return out


def font_file(value):
    _only(value, ("sha256", "name", "style"), "fontFile")
    if not SHA.fullmatch(str(value.get("sha256"))):
        raise ValueError("fontFile needs the sha256 of an added font (imk_text_fonts lists them)")
    return dict(sha256=value["sha256"], name=str(value.get("name") or "Font")[:120], style=str(value.get("style") or "")[:60])


def motion(value):
    _only(value, ("kind", "by", "dur", "out", "color"), "tanim")
    if value.get("kind") not in MOVES:
        raise ValueError("tanim kind must be one of " + ", ".join(MOVES))
    out = dict(kind=value["kind"], by=value.get("by") or "word", dur=_number(value.get("dur", 1), .05, 60, "The text animation length"))
    if out["by"] not in UNITS:
        raise ValueError("tanim by must be one of " + ", ".join(UNITS))
    if value.get("out"):
        out["out"] = True
    if value.get("color"):
        out["color"] = color(value["color"])
    return out


def add_fields():
    register("text", clip=dict(
        gradient=Field(None, kind="object", check=gradient),
        tracking=Field(0, -.5, 5),       # letter spacing in letter sizes
        leading=Field(1.12, .3, 5),      # line height in letter sizes
        shadows=Field([], check=shadows),
        fontFile=Field(None, kind="object", check=font_file),
        bgPad=Field(.32, 0, 5),          # background padding and corner, in letter sizes
        bgRadius=Field(.16, 0, 5),
        outlineJoin=Field("round", choices=("round", "miter", "bevel")),
        tanim=Field(None, kind="object", check=motion)))
