"""Motion templates: six here, fifteen in ``library``, a whole film in ``story``. Each builds a complete ``.motion.html``
scene from a few parameters.

Every template draws from ``render(t, ctx, w, h)`` only (a pure function of time) and uses the
beat clock ``b = t * bpm / 60`` for anything rhythmic.
"""
from __future__ import annotations
import base64
import io
import json
import os
import re

from . import library, story
from .scene import DEFAULT_SIZE, SceneError, parse_size, validate_scene

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
MAX_TEXT = 120
MAX_ITEMS = 8
IMAGE = re.compile(r"data:image/(?:png|jpeg|webp);base64,[A-Za-z0-9+/]+={0,2}")
MAX_IMAGE = 230_000  # characters; two pictures and the scene stay under the scene's 512 KB

PRELUDE = """
const clamp=(x,a=0,b=1)=>Math.min(b,Math.max(a,x));
const lerp=(a,b,k)=>a+(b-a)*k;
const easeOut=k=>1-Math.pow(1-clamp(k),3);
const easeInOut=k=>{k=clamp(k);return k<.5?4*k*k*k:1-Math.pow(-2*k+2,3)/2};
const back=k=>{k=clamp(k);const c=1.70158;return 1+(c+1)*Math.pow(k-1,3)+c*Math.pow(k-1,2)};
const seg=(t,a,b)=>clamp((t-a)/(b-a));
const cv=document.getElementById('stage');
function font(px,weight){return (weight||800)+' '+Math.round(px)+'px "Segoe UI",Arial,sans-serif'}
function bg(ctx,w,h,t){const g=ctx.createLinearGradient(0,0,w,h);g.addColorStop(0,P.bg);g.addColorStop(1,P.bg2);ctx.fillStyle=g;ctx.fillRect(0,0,w,h)}
"""

BODIES = {}

BODIES["title_card"] = """
function render(t,ctx,w,h){
  bg(ctx,w,h,t);
  const b=t*BPM/60, k=easeOut(seg(t,0.2,1.1)), out=1-seg(t,DUR-0.6,DUR);
  ctx.globalAlpha=out; ctx.textAlign='center'; ctx.textBaseline='middle';
  ctx.fillStyle=P.accent; ctx.fillRect(w/2-w*0.18*k,h*0.56,w*0.36*k,Math.max(3,h*0.008));
  const s=1+0.015*Math.sin(b*Math.PI*2)*k;
  ctx.save(); ctx.translate(w/2,h*0.46); ctx.scale(s,s);
  ctx.fillStyle=P.fg; ctx.font=font(h*0.13); ctx.globalAlpha=out*k; ctx.fillText(P.title,0,(1-k)*h*0.06);
  ctx.restore();
  ctx.globalAlpha=out*easeOut(seg(t,0.8,1.6)); ctx.fillStyle=P.accent; ctx.font=font(h*0.045,600);
  ctx.fillText(P.subtitle,w/2,h*0.66); ctx.globalAlpha=1;
}"""

BODIES["lower_third"] = """
function render(t,ctx,w,h){
  ctx.clearRect(0,0,w,h); ctx.fillStyle=P.bg; ctx.fillRect(0,0,w,h);
  const inK=easeInOut(seg(t,0.2,0.9)), outK=easeInOut(seg(t,DUR-0.7,DUR-0.1)), k=inK*(1-outK);
  const bw=w*0.46, bh=h*0.17, x=w*0.06-(1-k)*bw*1.2, y=h*0.72;
  ctx.fillStyle=P.accent; ctx.fillRect(x,y,bw*0.018,bh);
  ctx.fillStyle=P.bg2; ctx.fillRect(x+bw*0.018,y,bw,bh);
  ctx.textAlign='left'; ctx.textBaseline='middle';
  ctx.fillStyle=P.fg; ctx.font=font(bh*0.42); ctx.fillText(P.title,x+bw*0.05,y+bh*0.36);
  ctx.fillStyle=P.accent; ctx.font=font(bh*0.24,600); ctx.fillText(P.subtitle,x+bw*0.05,y+bh*0.74);
}"""

BODIES["kinetic_text"] = """
function render(t,ctx,w,h){
  bg(ctx,w,h,t);
  const words=P.title.split(/\\s+/).filter(Boolean), per=60/BPM/2, n=Math.max(1,words.length);
  const i=Math.min(n-1,Math.floor(t/per)), local=(t-i*per)/per;
  const k=back(seg(local,0,0.45)), fade=1-seg(t,DUR-0.4,DUR);
  ctx.textAlign='center'; ctx.textBaseline='middle';
  const word=words[i]||'', size=Math.min(h*0.3,w*1.5/Math.max(4,word.length));
  ctx.save(); ctx.translate(w/2,h/2); ctx.scale(k,k); ctx.rotate((i%2?1:-1)*0.04*(1-k));
  ctx.globalAlpha=fade; ctx.fillStyle=(i%2)?P.accent:P.fg; ctx.font=font(size,900); ctx.fillText(word.toUpperCase(),0,0);
  ctx.restore();
  ctx.globalAlpha=0.9*fade; ctx.fillStyle=P.accent; ctx.fillRect(0,h*0.94,w*clamp(t/DUR),h*0.012); ctx.globalAlpha=1;
}"""

BODIES["countdown"] = """
function render(t,ctx,w,h){
  bg(ctx,w,h,t);
  const from=Math.max(1,Math.round(P.from)), step=DUR/from, i=Math.min(from-1,Math.floor(t/step));
  const local=(t-i*step)/step, n=from-i;
  ctx.textAlign='center'; ctx.textBaseline='middle';
  ctx.strokeStyle=P.accent; ctx.lineWidth=Math.max(4,h*0.012);
  ctx.beginPath(); ctx.arc(w/2,h/2,h*0.3,-Math.PI/2,-Math.PI/2+Math.PI*2*(1-local)); ctx.stroke();
  const s=lerp(1.25,1,easeOut(seg(local,0,0.3)));
  ctx.save(); ctx.translate(w/2,h/2); ctx.scale(s,s);
  ctx.globalAlpha=1-seg(local,0.8,1)*0.6; ctx.fillStyle=P.fg; ctx.font=font(h*0.34,900); ctx.fillText(String(n),0,0);
  ctx.restore(); ctx.globalAlpha=1;
  ctx.fillStyle=P.accent; ctx.font=font(h*0.045,600); ctx.fillText(P.title,w/2,h*0.88);
}"""

BODIES["beat_pulse"] = """
function render(t,ctx,w,h){
  bg(ctx,w,h,t);
  const b=t*BPM/60, f=b-Math.floor(b), hit=Math.pow(1-f,3), bars=24;
  ctx.fillStyle=P.accent;
  for(let i=0;i<bars;i++){
    const phase=Math.sin(i*1.7+b*Math.PI)*0.5+0.5, bh=h*(0.08+0.32*phase*(0.4+0.6*hit));
    const bw=w/bars; ctx.globalAlpha=0.35+0.65*phase; ctx.fillRect(i*bw+bw*0.15,h-bh,bw*0.7,bh);
  }
  ctx.globalAlpha=1; ctx.beginPath(); ctx.arc(w/2,h*0.4,h*(0.12+0.06*hit),0,Math.PI*2); ctx.fillStyle=P.fg; ctx.fill();
  ctx.textAlign='center'; ctx.textBaseline='middle'; ctx.fillStyle=P.bg; ctx.font=font(h*0.06,800);
  ctx.fillText(P.title,w/2,h*0.4);
}"""

BODIES["logo_reveal"] = """
function render(t,ctx,w,h){
  bg(ctx,w,h,t);
  const k=easeOut(seg(t,0.1,1.3)), wipe=easeInOut(seg(t,0.4,1.6)), out=1-seg(t,DUR-0.5,DUR);
  const r=h*0.16*k;
  ctx.save(); ctx.globalAlpha=out; ctx.translate(w/2,h*0.42); ctx.rotate((1-k)*Math.PI);
  ctx.fillStyle=P.accent; ctx.beginPath();
  for(let i=0;i<6;i++){const a=i*Math.PI/3; ctx.lineTo(Math.cos(a)*r,Math.sin(a)*r)} ctx.closePath(); ctx.fill();
  ctx.restore();
  ctx.save(); ctx.globalAlpha=out; ctx.beginPath(); ctx.rect(0,h*0.62,w*wipe,h*0.2); ctx.clip();
  ctx.textAlign='center'; ctx.textBaseline='middle'; ctx.fillStyle=P.fg; ctx.font=font(h*0.09,800); ctx.fillText(P.title,w/2,h*0.7);
  ctx.fillStyle=P.accent; ctx.font=font(h*0.036,600); ctx.fillText(P.subtitle,w/2,h*0.79);
  ctx.restore();
}"""

SPECS = {
    "title_card": dict(label="Title card", about="Big title, accent rule and subtitle on a gradient.",
                       defaults=dict(title="Your Title", subtitle="Subtitle", duration=5, bpm=120)),
    "lower_third": dict(label="Lower third", about="Name bar that slides in and out over a chroma-key base.",
                        defaults=dict(title="Name Here", subtitle="Role or handle", duration=5, bpm=120, bg="#00b140", bg2="#101820")),
    "kinetic_text": dict(label="Kinetic text", about="One word per half beat, popping in on the beat.",
                         defaults=dict(title="Build faster ship louder", subtitle="", duration=6, bpm=120)),
    "countdown": dict(label="Countdown", about="Ring and number counting down to zero.",
                      defaults=dict(title="Starting soon", subtitle="", duration=5, bpm=120, **{"from": 5})),
    "beat_pulse": dict(label="Beat pulse", about="Equalizer bars and a dot that hit on every beat.",
                       defaults=dict(title="LIVE", subtitle="", duration=8, bpm=128)),
    "logo_reveal": dict(label="Logo reveal", about="Spinning shape resolves, name wipes in underneath.",
                        defaults=dict(title="Studio Name", subtitle="tagline", duration=4, bpm=120)),
}
COLORS = dict(bg="#0b1020", bg2="#1d2b64", fg="#ffffff", accent="#ffcc33")
NUMBERS = dict(duration=(0.5, 300.0), bpm=(30.0, 300.0), **{"from": (1, 60)})
TEXTS = ("title", "subtitle")
_LABELS = dict(title="Title", subtitle="Line below", bg="Background", bg2="Second background", fg="Text color", accent="Accent color",
               duration="Length in seconds", bpm="Beats per minute", **{"from": "Count from"})
for _name, _spec in {**library.SPECS, **story.SPECS}.items():
    SPECS[_name] = dict(label=_spec["label"], about=_spec["about"], overlay=_spec.get("overlay", False), fields=_spec["fields"],
                        defaults=dict({f[0]: f[3] for f in _spec["fields"]}, duration=_spec["duration"], bpm=120, **_spec.get("colors", {})))


def template_names():
    return list(SPECS)


def fields(name):
    """Every field of a template for a form: name, kind (text, list, image, choice, number, color), label, default, limits."""
    defaults, out = _all_defaults(name), []
    own = {f[0]: f for f in SPECS[name].get("fields") or ()}
    for key in [*own, *(k for k in (*TEXTS, "from", *COLORS, "duration", "bpm") if k in defaults and k not in own)]:
        kind = own[key][1] if key in own else "text" if key in TEXTS else "color" if key in COLORS else "number"
        kind = "list" if kind == "scenes" else kind  # one line per scene, filled in like every other list
        row = dict(name=key, kind=kind, label=own[key][2] if key in own else _LABELS[key], default=defaults[key])
        if kind == "number":
            row["lo"], row["hi"] = own[key][4:6] if key in own else NUMBERS[key]
        if kind == "choice":
            row["choices"] = list(own[key][4])
        out.append(row)
    return out


def describe():
    return [dict(id=k, label=v["label"], about=v["about"], params=sorted(_all_defaults(k)), overlay=bool(v.get("overlay")), fields=fields(k))
            for k, v in SPECS.items()]


def _all_defaults(name):
    merged = dict(COLORS)
    merged.update(SPECS[name]["defaults"])
    merged["size"] = "%dx%d" % DEFAULT_SIZE
    return merged


def _picture(path):
    """A picture file of this PC as the data: URI a scene can hold, made smaller until it fits."""
    from PIL import Image
    try:
        with Image.open(path) as opened:
            image = opened.convert("RGBA" if opened.mode in ("RGBA", "LA", "P") else "RGB")
    except Exception:
        raise SceneError("That picture could not be opened: %s." % os.path.basename(path))
    clear = image.mode == "RGBA" and image.getchannel("A").getextrema()[0] < 255
    if not clear:
        image = image.convert("RGB")
    for side in (1280, 960, 720, 512, 384, 256):
        small = image.copy()
        small.thumbnail((side, side))
        out = io.BytesIO()
        small.save(out, "WEBP", quality=86)
        text = "data:image/webp;base64," + base64.b64encode(out.getvalue()).decode("ascii")
        if len(text) <= MAX_IMAGE // 2:
            return text
    raise SceneError("That picture is too detailed to fit: %s." % os.path.basename(path))


def _own(key, kind, value, limits):
    """One checked value of a ``library`` field."""
    if kind == "scenes":
        return story.check(value)
    if kind == "list":
        rows = value.split("\n") if isinstance(value, str) else value
        if not isinstance(rows, (list, tuple)):
            raise SceneError("%s must be a list of texts." % key)
        rows = [str(r).strip() for r in rows if str(r).strip()]
        if not 1 <= len(rows) <= MAX_ITEMS or any(len(r) > MAX_TEXT for r in rows):
            raise SceneError("%s takes 1 to %d lines of up to %d characters." % (key, MAX_ITEMS, MAX_TEXT))
        return rows
    if kind == "image":
        value = str(value or "")
        if value and not value.startswith("data:") and os.path.isabs(value):
            value = _picture(value)
        if value and (len(value) > MAX_IMAGE or not IMAGE.fullmatch(value)):
            raise SceneError("%s must be the full path of a picture, or a png, jpeg or webp as a data: URI of up to %d KB." % (key, MAX_IMAGE // 1000))
        return value
    if kind == "choice":
        if value not in limits[0]:
            raise SceneError("%s must be one of %s." % (key, ", ".join(limits[0])))
        return value
    if kind == "number":
        try:
            value = int(round(float(value)))
        except (TypeError, ValueError, OverflowError):
            raise SceneError("%s must be a number." % key)
        if not limits[0] <= value <= limits[1]:
            raise SceneError("%s must be between %g and %g." % (key, limits[0], limits[1]))
        return value
    value = " ".join(str(value).split())
    if len(value) > MAX_TEXT:
        raise SceneError("%s is longer than %d characters." % (key, MAX_TEXT))
    return value


def resolve_params(name, params=None):
    """Defaults for ``name`` overlaid with checked ``params``. Raises SceneError."""
    if name not in SPECS:
        raise SceneError("Unknown template %r. Choose one of: %s." % (name, ", ".join(SPECS)))
    out = _all_defaults(name)
    own = {f[0]: f for f in SPECS[name].get("fields") or ()}
    for key, value in (params or {}).items():
        if key not in out:
            raise SceneError("Template %s has no parameter %r." % (name, key))
        if key in own:
            value = _own(key, own[key][1], value, own[key][4:])
        elif key in TEXTS:
            value = str(value).replace("\r", " ").replace("\n", " ").strip()
            if len(value) > MAX_TEXT:
                raise SceneError("%s is longer than %d characters." % (key, MAX_TEXT))
        elif key in COLORS:
            if not HEX.match(str(value)):
                raise SceneError("%s must be a #rrggbb color." % key)
            value = str(value).lower()
        elif key == "size":
            value = "%dx%d" % parse_size(value)
        else:
            lo, hi = NUMBERS[key]
            try:
                value = float(value)
            except (TypeError, ValueError):
                raise SceneError("%s must be a number." % key)
            if not lo <= value <= hi:
                raise SceneError("%s must be between %g and %g." % (key, lo, hi))
        out[key] = value
    return out


def cues(name, params):
    """The seconds a template's own sounds belong to (only the story film has them)."""
    return story.cues(params["scenes"], params["duration"]) if name in story.SPECS and params else []


def _js(value):
    return json.dumps(value).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def build_scene(name, params=None):
    """A validated ``.motion.html`` document for template ``name``. Raises SceneError."""
    p = resolve_params(name, params)
    w, h = parse_size(p["size"])
    pictures = [f[0] for f in SPECS[name].get("fields") or () if f[1] == "image"]
    shown = {k: (int(v) if k == "from" else v) for k, v in p.items() if k not in ("duration", "bpm", "size", *pictures)}
    more, film = name in library.BODIES, name in story.SPECS
    if film:
        shown["scenes"] = story.timeline(p["scenes"], p["duration"])
    # Pictures are elements of the page: they are decoded before the first frame is drawn.
    images = "".join('<img id="%s" alt="" style="display:none" src="%s">\n' % (k, p[k]) for k in pictures if p[k])
    fmt = lambda v: ("%g" % v)
    html = (
        '<!doctype html>\n<html><head><meta charset="utf-8">\n'
        '<meta name="motion:duration" content="%s">\n<meta name="motion:bpm" content="%s">\n'
        '<meta name="motion:size" content="%dx%d">\n<meta name="motion:template" content="%s">\n'
        '<style>html,body{margin:0;background:#000}canvas{display:block}</style></head>\n'
        '<body><canvas id="stage" width="%d" height="%d"></canvas>\n%s<script>\n'
        'const P=%s;\nconst DUR=%s, BPM=%s;\n%s%s\n</script></body></html>\n'
        % (fmt(p["duration"]), fmt(p["bpm"]), w, h, name, w, h, images, _js(shown), fmt(p["duration"]), fmt(p["bpm"]),
           "" if film else PRELUDE + (library.PRELUDE if more else ""), story.BODY if film else library.BODIES[name] if more else BODIES[name])
    )
    checked = validate_scene(html)
    if not checked["ok"]:
        raise SceneError("; ".join(checked["errors"]))
    return html
