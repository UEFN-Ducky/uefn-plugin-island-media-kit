"""Load the panel's exact embedded WOFF2 faces through Pillow/FreeType."""
from __future__ import annotations
import io
import re
import unicodedata
from .export_text import font_resources

local_font=None  # backend/text sets it: sha256 -> (bytes, row) of a font added on this PC

def local_faces(clip):
    """The face of a title set in a font of this PC, in the shape of a bundled one."""
    wanted=clip["fontFile"]
    try:
        raw,row=local_font(wanted["sha256"])
    except (TypeError,ValueError):
        raise ValueError('The font "'+str(wanted.get("name") or "Font")+'" is not on this PC. Add it again in the title\'s settings, or pick another font.') from None
    # Any weight fits: a font with one weight is drawn as it is, never made bold by the browser.
    return [dict(bytes=raw,sha256=row["sha256"],weight="1 1000",unicodeRange="U+0-10FFFF")]

def runtime_capabilities():
    from PIL import features
    return dict(raqm=features.check_feature("raqm"), woff2=True, synthetic_weight=False)

def _coverage(value):
    result=set()
    for part in value.split(","):
        match=re.fullmatch(r"\s*U\+([0-9A-Fa-f]+)(?:-([0-9A-Fa-f]+))?\s*",part)
        if not match:
            raise ValueError("Invalid bundled Unicode range.")
        start=int(match[1],16); end=int(match[2] or match[1],16)
        result.update(range(start,end+1))
    return frozenset(result)

def load_font(face, size):
    from PIL import ImageFont
    font=ImageFont.truetype(io.BytesIO(face["bytes"]),max(1,round(size)))
    try:
        axes=font.get_variation_axes()
    except OSError:
        axes=[]
    if axes:
        values=[axis["default"] for axis in axes]
        for index,axis in enumerate(axes):
            if axis["name"] == b"Weight":
                weight=face["weight"]
                if not axis["minimum"]<=weight<=axis["maximum"]:
                    raise ValueError("Requested weight exceeds bundled variable font.")
                values[index]=weight
        font.set_variation_by_axes(values)
    return font

def decode_faces(context, clip, cancel=None):
    result=[]
    for resource in font_resources(context,clip):
        if cancel and cancel():
            raise InterruptedError("Text preparation cancelled.")
        face=dict(id=resource["id"],sha256=resource["sha256"],bytes=resource["bytes"],
                  weight=int(clip.get("weight") or 800),
                  codepoints=_coverage(resource["unicodeRange"]),
                  unicode_range=resource["unicodeRange"])
        load_font(face,16)  # Fail before preparing frames if runtime cannot decode it.
        result.append(face)
    return result

def require_supported_text(text,faces):
    coverage=set().union(*(face["codepoints"] for face in faces))
    for char in text:
        if char not in "\n\r\t" and ord(char) not in coverage:
            raise ValueError("Text contains a glyph absent from the exact bundled face.")
    if not runtime_capabilities()["raqm"] and any(unicodedata.combining(c) or
            unicodedata.bidirectional(c) in ("R","AL","AN") for c in text):
        raise ValueError("Text requires shaping unavailable in this runtime.")
    return True

def line_runs(text,faces):
    """Keep subset order and use exact faces; never silently substitute glyphs."""
    runs=[]
    for char in text:
        face=next((f for f in reversed(faces) if ord(char) in f["codepoints"]),None)
        if face is None:
            raise ValueError("Text contains a glyph absent from the exact bundled face.")
        if runs and runs[-1][1] is face:
            runs[-1]=(runs[-1][0]+char,face)
        else:
            runs.append((char,face))
    if len(runs)>1 and any(unicodedata.combining(c) or
            unicodedata.bidirectional(c) in ("R","AL","AN") for c in text):
        raise ValueError("Cross-subset complex shaping is unavailable.")
    return runs

def merge_line_faces(text,faces):
    raise ValueError("Text requires multiple exact subset runs.")
