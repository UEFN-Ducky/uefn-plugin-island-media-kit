"""Bounded immutable Appearance and bundled-font capture for original renders."""
from __future__ import annotations
import json
import math
from pathlib import Path

COLOR_KEYS = ("bg","fg-inverse","amber","blue","green","red","border-light")
METRIC_KEYS = ("width","actualBoundingBoxLeft","actualBoundingBoxRight",
               "actualBoundingBoxAscent","actualBoundingBoxDescent")

class RenderContextError(ValueError):
    pass

def font_bundles():
    return json.loads(Path(__file__).with_name("fonts-v1.json").read_text(encoding="utf-8"))

def _fields(value, keys):
    if not isinstance(value,dict) or set(value)!=set(keys):
        raise RenderContextError("Render context fields do not match version 1.")

def _finite(value, low, high):
    if isinstance(value,bool) or not isinstance(value,(int,float)):
        raise RenderContextError("Render context values must be numbers.")
    value=float(value)
    if not math.isfinite(value) or not low<=value<=high:
        raise RenderContextError("Render context number is outside its bounds.")
    return value

def complete(value, sequence):
    """Fill the bundled font rows and per-line text metrics when the caller sent colors only.

    The panel captures metrics from its canvas; an MCP agent cannot, so the same FreeType
    faces the renderer draws with measure each line here. Metrics follow the canvas
    convention the panel uses (centre-aligned measureText): width is the advance, the
    bounding box is relative to the alignment point.
    """
    if not isinstance(value,dict) or not isinstance(sequence,dict):
        return value
    value=dict(value)
    value.setdefault("fonts",[])
    value.setdefault("text_metrics",[])
    clips=[c for c in sequence.get("clips",[]) if isinstance(c,dict) and c.get("kind")=="text"]
    if not clips or value["fonts"] or value["text_metrics"]:
        return value
    from ..edit.export_fonts import decode_faces, line_runs, load_font
    faces=[f for bundle in font_bundles().values() for f in bundle["faces"]]
    fonts=[]; seen=set()
    for c in clips:
        identity=(c.get("font") or "Geist",int(c.get("weight") or 800),"normal")
        if identity in seen:
            continue
        ids=sorted(f["id"] for f in faces if (f["family"],int(f["weight"]),f["style"])==identity)
        if not ids:
            raise RenderContextError("A text clip uses a font weight that is not bundled.")
        seen.add(identity)
        fonts.append(dict(family=identity[0],weight=identity[1],style="normal",resource_ids=ids))
    draft=dict(value,fonts=fonts,text_metrics=[])
    metrics=[]
    for c in clips:
        decoded=decode_faces(draft,c)
        size=float(c.get("size") or 56)*float(c.get("scale") or 1)
        rows=[]
        for line in str(c.get("text") or "").split("\n"):
            if not line:
                rows.append(dict(width=0.,actualBoundingBoxLeft=0.,actualBoundingBoxRight=0.,
                                 actualBoundingBoxAscent=0.,actualBoundingBoxDescent=0.))
                continue
            x=0.; left=None; right=None; top=None; bottom=None
            for text,face in line_runs(line,decoded):
                font=load_font(face,size)
                l,t,r,b=font.getbbox(text,anchor="ls")
                left=x+l if left is None else min(left,x+l)
                right=x+r if right is None else max(right,x+r)
                top=t if top is None else min(top,t)
                bottom=b if bottom is None else max(bottom,b)
                x+=float(font.getlength(text))
            rows.append(dict(width=round(x,3),actualBoundingBoxLeft=round(x/2-left,3),actualBoundingBoxRight=round(right-x/2,3),
                             actualBoundingBoxAscent=round(-top,3),actualBoundingBoxDescent=round(bottom,3)))
        metrics.append(dict(clip_id=c["id"],lines=rows))
    return dict(value,fonts=fonts,text_metrics=metrics)

def _canonicalize(value, sequence):
    if value is None:
        return None
    value=complete(value,sequence)
    _fields(value,("version","colors","fonts","text_metrics"))
    if type(value["version"]) is not int or value["version"]!=1:
        raise RenderContextError("Unsupported render context version.")
    if len(json.dumps(value,allow_nan=False,ensure_ascii=False).encode("utf-8"))>65536:
        raise RenderContextError("Render context exceeds 64 KiB.")
    _fields(value["colors"],COLOR_KEYS)
    colors={}
    for key in COLOR_KEYS:
        rgba=value["colors"][key]
        if not isinstance(rgba,list) or len(rgba)!=4:
            raise RenderContextError("Each resolved color needs four RGBA channels.")
        if any(type(n) is not int or not 0<=n<=255 for n in rgba[:3]):
            raise RenderContextError("RGB channels must be integers from 0 through 255.")
        alpha=_finite(rgba[3],0,1)
        if key in ("bg","fg-inverse") and alpha!=1:
            raise RenderContextError("Timeline background and inverse foreground must be opaque.")
        colors[key]=[*rgba[:3],alpha]
    bundles=font_bundles()
    faces=[f for bundle in bundles.values() for f in bundle["faces"]]
    font_rows=value["fonts"]
    if not isinstance(font_rows,list) or len(font_rows)>64:
        raise RenderContextError("At most 64 font faces may be captured.")
    fonts=[]; identities=set()
    for row in font_rows:
        _fields(row,("family","weight","style","resource_ids"))
        identity=(row["family"],row["weight"],row["style"])
        if type(row["weight"]) is not int or not 100<=row["weight"]<=900 or row["style"]!="normal":
            raise RenderContextError("Invalid bundled font weight or style.")
        if identity in identities:
            raise RenderContextError("Duplicate captured font face.")
        expected={f["id"] for f in faces if f["family"]==row["family"] and
            int(f["weight"])==row["weight"] and f["style"]==row["style"]}
        ids=row["resource_ids"]
        if not expected or not isinstance(ids,list) or len(ids)!=len(set(ids)) or set(ids)!=expected:
            raise RenderContextError("Font resources must exactly match the bundled face.")
        identities.add(identity)
        fonts.append(dict(family=identity[0],weight=identity[1],style=identity[2],resource_ids=sorted(ids)))
    text={c["id"]:c for c in sequence.get("clips",[]) if c.get("kind")=="text"}
    rows=value["text_metrics"]
    if not isinstance(rows,list) or len(rows)>256:
        raise RenderContextError("At most 256 text clip metrics may be captured.")
    metrics=[]; seen=set()
    for row in rows:
        _fields(row,("clip_id","lines"))
        cid=row["clip_id"]; clip=text.get(cid)
        if not clip or cid in seen:
            raise RenderContextError("Metrics must identify one frozen text clip.")
        identity=(clip.get("font") or "Geist",clip.get("weight") or 800,"normal")
        if identity not in identities:
            raise RenderContextError("A text clip's bundled face was not captured.")
        lines=row["lines"]
        expected=str(clip.get("text") or "").split("\n")
        if not isinstance(lines,list) or len(lines)!=len(expected) or len(lines)>32:
            raise RenderContextError("Text metrics must match every frozen line.")
        normalized=[]
        for line in lines:
            _fields(line,METRIC_KEYS)
            normalized.append({k:_finite(line[k],0 if k=="width" else -32768,32768) for k in METRIC_KEYS})
        seen.add(cid);metrics.append(dict(clip_id=cid,lines=normalized))
    if seen!=set(text):
        raise RenderContextError("Every frozen text clip needs captured metrics.")
    return dict(version=1,colors=colors,fonts=sorted(fonts,key=lambda f:(f["family"],f["weight"])),
        text_metrics=sorted(metrics,key=lambda m:m["clip_id"]))

def canonicalize(value, sequence):
    try:
        return _canonicalize(value, sequence)
    except RenderContextError:
        raise
    except (ValueError,TypeError,KeyError,OverflowError):
        raise RenderContextError("Render context does not match the bounded version 1 schema.") from None
