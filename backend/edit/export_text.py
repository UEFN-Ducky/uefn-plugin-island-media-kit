"""Exact bundled font identities and panel drawText layout, using output-base middle metrics.

No system-font fallback. Raster consumers must retain bundled Unicode subset order.
"""
from __future__ import annotations
import base64
import hashlib
import math
from ..render.context import font_bundles


def font_resources(context, clip):
    identity=(clip.get("font") or "Geist",clip.get("weight") or 800,"normal")
    row=next((r for r in context["fonts"] if
              (r["family"],r["weight"],r["style"])==identity),None)
    if row is None:
        raise ValueError("Exact text face is absent from frozen context.")
    ids=set(row["resource_ids"]); result=[]
    for bundle in font_bundles().values():
        for face in bundle["faces"]:
            if face["id"] not in ids:
                continue
            if (face["family"],int(face["weight"]),face["style"])!=identity:
                continue
            if any(r["id"]==face["id"] for r in result):
                continue
            encoded=bundle["encoded"][face["id"]]
            if encoded.startswith("data:"):
                encoded=encoded.split(",",1)[1]
            raw=base64.b64decode(encoded,validate=True)
            if raw[:4]!=b"wOF2":
                raise ValueError("Bundled font is not WOFF2.")
            result.append(dict(**face,bytes=raw,sha256=hashlib.sha256(raw).hexdigest()))
    if {r["id"] for r in result}!=ids:
        raise ValueError("An exact bundled font resource is missing.")
    return result

def layout(clip,context,width,height,zoom=1.):
    row=next((r for r in context["text_metrics"] if r["clip_id"]==clip["id"]),None)
    lines=str(clip.get("text") or "").split("\n")
    if row is None or len(row["lines"])!=len(lines):
        raise ValueError("Frozen per-line metrics are required.")
    u=min(width,height)/720.
    size=float(clip.get("size") or 56)*u*zoom*float(clip.get("scale") or 1)
    if not math.isfinite(size) or size<=0:
        raise ValueError("Text size must be positive and finite.")
    # The panel captures line metrics on its 720-line canvas; a 1080-line delivery
    # draws the same text 1.5x larger, and glyph metrics scale linearly with size.
    scale=zoom*u
    lh=size*1.12
    align=clip.get("align") or "center"
    if align not in ("left","center","right"):
        raise ValueError("Unknown text alignment.")
    ax=width*(.07 if align=="left" else .93 if align=="right" else .5)+float(clip.get("x",0))/100*width
    cy=height*(clip.get("ty") if clip.get("ty") is not None else .5)+float(clip.get("y",0))/100*height
    top=cy-lh*(len(lines)-1)/2
    widths=[float(m["width"])*scale for m in row["lines"]]
    wm=max(widths); pad=size*.32
    bx=ax-pad if align=="left" else ax-wm-pad if align=="right" else ax-wm/2-pad
    operations=[]
    for i,(text,m) in enumerate(zip(lines,row["lines"])):
        # Captured bounding boxes are centered; shift the origin for requested align.
        dx=widths[i]/2 if align=="left" else -widths[i]/2 if align=="right" else 0.
        y=top+i*lh
        operations.append(dict(text=text,x=ax,y=y,center_x=ax+dx,
            width=widths[i],ink_rect=(ax+dx-float(m["actualBoundingBoxLeft"])*scale,
            y-float(m["actualBoundingBoxAscent"])*scale,
            (float(m["actualBoundingBoxLeft"])+float(m["actualBoundingBoxRight"]))*scale,
            (float(m["actualBoundingBoxAscent"])+float(m["actualBoundingBoxDescent"]))*scale)))
    return dict(family=clip.get("font") or "Geist",weight=clip.get("weight") or 800,
        size=size,align=align,baseline="middle",line_height=lh,lines=operations,
        rotation_degrees=float(clip.get("rot",0)),rotation_center=(ax,cy),
        background=dict(rect=(bx,top-lh/2-pad*.35,wm+pad*2,lh*len(lines)+pad*.7),
                        radius=size*.16,color=clip["bg"]) if clip.get("bg") else None,
        outline_width=float(clip.get("outline",0))*2*u,line_join="round",
        outline_color=clip.get("outlineColor") or "var(--bg)",
        fill_color=clip.get("color") or "var(--fg-inverse)",
        shadow_blur=size*(.6 if clip.get("glow") else .15),
        shadow_color=clip.get("color") if clip.get("glow") else "color-mix(in srgb, var(--bg) 45%, transparent)")

def _rgba(value, colors):
    """Resolve captured Appearance tokens and explicit content colors only."""
    import re
    from PIL import ImageColor
    token = re.fullmatch(r"var\(--([a-z-]+)\)", str(value))
    if token:
        if token.group(1) not in colors:
            raise ValueError("Text color is absent from frozen Appearance.")
        row = colors[token.group(1)]
        return (*row[:3], round(row[3]*255))
    # Any Appearance token faded toward transparent, as the panel's swatches write it
    # ("Lower third" uses var(--bg) at 75%, the text shadow var(--bg) at 45%).
    mix = re.fullmatch(r"color-mix\(in srgb, var\(--([a-z-]+)\) ([0-9]+(?:\.[0-9]+)?)%, transparent\)", str(value))
    if mix:
        if mix.group(1) not in colors:
            raise ValueError("Text color is absent from frozen Appearance.")
        row = colors[mix.group(1)]
        share = min(100., float(mix.group(2))) / 100
        return (*row[:3], round(row[3]*share*255))
    try:
        return ImageColor.getcolor(str(value), "RGBA")
    except (ValueError, TypeError):
        raise ValueError("Unsupported explicit text content color.") from None


def _line_face(text, faces):
    # CSS last matching subset wins. Never substitute a system font.
    required = {ord(c) for c in text if c not in "\r\n"}
    for face in reversed(faces):
        if required <= face["codepoints"]:
            return face
    from .export_fonts import merge_line_faces
    return merge_line_faces(text, faces)


def raster_text(clip, context, width, height, zoom=1., cancel=None):
    from .export_canvas import raster_canvas
    return raster_canvas(clip, context, width, height, zoom, cancel)


def prepare_text_resources(request, cache_dir, cancel=None):
    """Prepare local rebuildable RGBA PNG inputs, keyed by immutable text clip IDs.

    The graph owns clip fades, opacity, blends and transitions.
    Animated zoom supplies an output-clock PNG sequence and per-frame identities.
    This candidate must pass panel golden comparisons before readiness is claimed.
    """
    import json
    import os
    import tempfile
    from pathlib import Path
    from ..render.context import canonicalize
    clips = [c for c in request["sequence"]["clips"] if c.get("kind")=="text"]
    if not clips:
        return dict(resources={},observations=[])
    context = canonicalize(request.get("render_context"),request["sequence"])
    if context is None:
        raise ValueError("Text rasterization requires frozen font and line metrics.")
    width,height = int(request["output"]["width"]),int(request["output"]["height"])
    if not 1<=width<=4096 or not 1<=height<=4096:
        raise ValueError("Text output size is outside supported bounds.")
    root = Path(cache_dir)
    root.mkdir(parents=True,exist_ok=True)
    resources = {}
    for clip in clips:
        if cancel and cancel():
            raise InterruptedError("Text preparation cancelled.")
        if clip.get("effect","none") in ("crash","slow"):
            from .export_timing import clip_window
            from fractions import Fraction
            rate = Fraction(str(request["output"]["fps"]))
            if rate <= 0:
                raise ValueError("Text frame rate must be positive.")
            selected = request.get("range") or {}
            origin = float(selected.get("start", 0))
            extent = float(selected.get("duration", max(float(c.get("start",0))+
                (float(c.get("out",0))-float(c.get("in",0)))/float(c.get("speed",1))
                for c in request["sequence"]["clips"])-origin))
            window = clip_window(clip, origin, extent)
            if window is None:
                continue
            duration = window["b"]-window["a"]
            count = max(1, math.ceil(duration*float(rate)))
            frames = []
            key = hashlib.sha256(json.dumps(dict(clip=clip,context=context,width=width,
                height=height,fps=str(rate),local=window["local"],version=2),
                sort_keys=True,ensure_ascii=False,allow_nan=False).encode("utf-8")).hexdigest()
            pattern = root / ("text-"+key+"-%06d.png")
            for index in range(count):
                local = window["local"]+index/float(rate)
                zoom = text_zoom(clip, local)
                image,plan,fonts = raster_text(clip,context,width,height,zoom,cancel)
                path = root / ("text-"+key+"-%06d.png" % index)
                fd,tmp = tempfile.mkstemp(prefix="text-",suffix=".png",dir=root)
                try:
                    os.close(fd)
                    image.save(tmp,format="PNG")
                    if cancel and cancel():
                        raise InterruptedError("Text preparation cancelled.")
                    os.replace(tmp,path)
                finally:
                    if os.path.exists(tmp):
                        os.unlink(tmp)
                frames.append(dict(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                                   local=local,zoom=zoom))
            resources[clip["id"]] = dict(path=frames[0]["path"],sha256=frames[0]["sha256"],
                width=width,height=height,layout=plan,font_sha256=fonts,zoom=1.,
                candidate=True,metrics_basis="output-base",
                animation=dict(pattern=str(pattern),fps=str(rate),frames=frames,
                               local_start=window["local"],duration=duration))
            continue
        image,plan,fonts = raster_text(clip,context,width,height,cancel=cancel)
        key = hashlib.sha256(json.dumps(
            dict(clip=clip,context=context,width=width,height=height,version=1),
            sort_keys=True,ensure_ascii=False,allow_nan=False).encode("utf-8")).hexdigest()
        path = root / ("text-"+key+".png")
        fd,tmp = tempfile.mkstemp(prefix="text-",suffix=".png",dir=root)
        try:
            os.close(fd)
            image.save(tmp,format="PNG")
            if cancel and cancel():
                raise InterruptedError("Text preparation cancelled.")
            os.replace(tmp,path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        resources[clip["id"]] = dict(path=str(path),width=width,height=height,
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),layout=plan,
            font_sha256=fonts,zoom=1.,candidate=True,metrics_basis="output-base")
    return dict(resources=resources,observations=[dict(clip_id=cid,candidate=True,
        metrics_basis="output-base",static_zoom="animation" not in resources[cid]) for cid in resources])

def compile_text(graph, clip, resource, input_index, output, fps, extent, origin=0):
    """Consume one looped PNG input as a globally timed full-output RGBA stream.

    Caller supplies -loop 1 -framerate FPS -i resource.path and a unique label.
    Static scale, x/y and rotation are baked; graph applies effects and clip alpha.
    """
    import re
    from fractions import Fraction
    from .export_timing import clip_window
    if clip.get("kind") != "text":
        raise ValueError("Text compiler requires a frozen text clip.")
    if type(input_index) is not int or input_index < 0:
        raise ValueError("Text input index must be nonnegative.")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*",str(output)):
        raise ValueError("Text output label must be a safe unique graph identifier.")
    if resource.get("metrics_basis") != "output-base" or resource.get("zoom") != 1.:
        raise ValueError("Text input must use frozen static output-base metrics.")
    if not resource.get("path") or not re.fullmatch(r"[0-9a-f]{64}",str(resource.get("sha256"))):
        raise ValueError("Text resource identity is missing.")

    rate = Fraction(str(fps))
    if rate <= 0:
        raise ValueError("Text frame rate must be positive.")
    window = clip_window(clip,float(origin),float(extent))
    if window is None or window["b"] <= window["a"]:
        return None
    def n(value):
        return format(float(value),".12g")
    graph.append("["+str(input_index)+":v:0]format=rgba,fps="+str(rate)+
        ",trim=duration="+n(window["b"]-window["a"])+
        ",setpts=PTS-STARTPTS+"+n(window["a"]-float(origin))+"/TB["+output+"]")
    return output


def text_zoom(clip, local):
    """Panel renderClip zoom uses local output time, independent of source speed."""
    if not math.isfinite(local) or local < 0:
        raise ValueError("Text local time must be nonnegative and finite.")
    effect = clip.get("effect", "none")
    if effect == "crash":
        return 1+.3*(1-(1-min(1,local/.25))**3)
    if effect == "slow":
        return 1+.035*local
    return 1.
