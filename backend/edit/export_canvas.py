"""Exact frozen Canvas text in an isolated installed Edge headless process.

One Edge run draws every title of an export, each cut to what it covers.
No UI panel, user browser profile, downloaded runtime or system font fallback.
"""
from __future__ import annotations
import base64
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time

LAYER_VERSION = 1
# Base64 PNG per Edge run; bigger DOM dumps stall Edge, the rest goes to one more run.
MAX_RUN_BYTES = 24*1024*1024

_SCRIPT = r"""
(async () => {
 const out=[];
 try {
  const payload = PAYLOAD;
  for (const face of payload.faces) {
    const f = new FontFace(face.family, 'url(data:font/woff2;base64,'+face.bytes+')',
      {weight:String(face.weight), style:'normal', unicodeRange:face.unicodeRange});
    await f.load(); document.fonts.add(f);
  }
  await document.fonts.ready;
  let size=0;
  const shot=(canvas,left,top)=>{
    const png=canvas.toDataURL('image/png').split(',')[1];
    out.push({left:left,top:top,width:canvas.width,height:canvas.height,png:png});
    size+=png.length;return size>payload.max;
  };
  const frame=(canvas,box,region)=>{
    const left=Math.max(region[0],Math.floor(box[0])), top=Math.max(region[1],Math.floor(box[1]));
    canvas.width=Math.max(1,Math.min(region[2],Math.ceil(box[2]))-left);
    canvas.height=Math.max(1,Math.min(region[3],Math.ceil(box[3]))-top);
    return [left,top];
  };
  for (const t of payload.titles) {
    const p=t.plan, canvas=document.createElement('canvas'), x=canvas.getContext('2d');
    if(t.clip) {
      // A title with its own font, gradient, shadows or moving words: ui/text.js, as in the preview.
      const how={q:t.q,family:t.family,soft:t.soft};
      const [left,top]=frame(canvas,IMKText.bounds(x,t.clip,t.width,t.height,t.zoom,how),t.region);
      x.translate(-left,-top);IMKText.paint(x,t.clip,t.width,t.height,t.zoom,how);
      if(shot(canvas,left,top))break;
      continue;
    }
    const setup=()=>{
      x.font=p.weight+' '+p.size+'px '+t.family;
      x.textAlign=p.align;x.textBaseline='middle';
      if(p.rotation_degrees) {
        x.translate(...p.rotation_center);x.rotate(p.rotation_degrees*Math.PI/180);
        x.translate(-p.rotation_center[0],-p.rotation_center[1]);
      }
    };
    setup();
    // What the title covers: ink, outline, shadow and background after rotation, inside the asked region.
    const m=x.getTransform(), box=[Infinity,Infinity,-Infinity,-Infinity];
    const cover=(l,top,r,b,pad)=>{
      for(const [px,py] of [[l,top],[r,top],[l,b],[r,b]]) {
        const q=m.transformPoint(new DOMPoint(px,py));
        box[0]=Math.min(box[0],q.x-pad);box[1]=Math.min(box[1],q.y-pad);
        box[2]=Math.max(box[2],q.x+pad);box[3]=Math.max(box[3],q.y+pad);
      }
    };
    if(p.background) {const [a,b,c,d]=p.background.rect;cover(a,b,a+c,b+d,4);}
    for(const line of p.lines) {
      const k=x.measureText(line.text);
      cover(line.x-k.actualBoundingBoxLeft,line.y-k.actualBoundingBoxAscent,
        line.x+k.actualBoundingBoxRight,line.y+k.actualBoundingBoxDescent,
        4+Math.max(p.outline_width,p.shadow_blur*2));
    }
    const [left,top]=frame(canvas,box,t.region);
    x.translate(-left,-top);setup();
    if(p.background) {
      x.fillStyle=t.background;
      x.beginPath();x.roundRect(...p.background.rect,p.background.radius);x.fill();
    }
    for(const line of p.lines) {
      if(p.outline_width) {
        x.lineJoin='round';x.lineWidth=p.outline_width;
        x.strokeStyle=t.outline;x.strokeText(line.text,line.x,line.y);
      }
      x.shadowColor=t.shadow;x.shadowBlur=p.shadow_blur;
      x.fillStyle=t.fill;x.fillText(line.text,line.x,line.y);
      x.shadowBlur=0;
    }
    if(shot(canvas,left,top))break;
  }
  document.getElementById('result').textContent=JSON.stringify({titles:out});
 } catch(e) {document.getElementById('result').textContent=JSON.stringify({error:String(e)});}
})();
"""

# What ui/text.js draws a title from. Any of the second group makes it draw the title at all.
CLIP_FIELDS = ("text","weight","size","scale","align","ty","x","y","rot","color","outline","outlineColor","bg","glow")
STYLE_FIELDS = ("gradient","tracking","leading","shadows","fontFile","bgPad","bgRadius","outlineJoin","tanim")

def styled(clip):
    return any(clip.get(k) not in (None,[]) for k in STYLE_FIELDS)

def painter():
    """The panel's own title painter: one piece of code draws preview and export."""
    source=(Path(__file__).resolve().parents[2]/"ui"/"text.js").read_text(encoding="utf-8")
    return re.sub(r"</(?=script)",r"<\\/",source,flags=re.I)

def _styled_drawing(clip, color, zoom, moment, width, height):
    from .export_text import styled_defaults
    own={k:clip[k] for k in CLIP_FIELDS+STYLE_FIELDS if clip.get(k) is not None}
    own.pop("fontFile",None)
    own.update({k:color(own.get(k) or default) for k,default in styled_defaults.items()})
    if own.get("bg"):own["bg"]=color(own["bg"])
    if own.get("gradient"):own["gradient"]=dict(own["gradient"],stops=[[at,color(c)] for at,c in own["gradient"]["stops"]])
    if own.get("shadows"):own["shadows"]=[dict(row,color=color(row.get("color") or "#000000")) for row in own["shadows"]]
    if own.get("tanim"):
        if moment is None:own.pop("tanim")  # at rest the title is the same whatever moved it there
        elif own["tanim"]["kind"]=="highlight":
            own["tanim"]=dict(own["tanim"],color=color(own["tanim"].get("color") or "var(--amber)"))
    return dict(clip=own,width=width,height=height,zoom=zoom,q=moment,
                soft=color("color-mix(in srgb, var(--bg) 45%, transparent)"))

def title_spec(clip, context, width, height, zoom=1., smallest=None, fonts=None, moment=None):
    """Everything one title drawing depends on, with ``key`` naming exactly that content.

    ``smallest`` is the lowest zoom this drawing is scaled down to: the region then reaches
    past the frame far enough to fill it. ``fonts`` is a dict shared by the titles of one
    export, so each face is unpacked once. ``moment`` is where moving words are (0 to 1), None at rest.
    """
    from .export_text import font_resources, layout, _rgba
    from .export_fonts import _coverage, local_faces
    plan=layout(clip,context,width,height,zoom)
    fonts={} if fonts is None else fonts
    identity=(plan["family"],plan["weight"])
    if identity not in fonts:
        rows=font_resources(context,clip)
        fonts[identity]=(rows,set().union(*(_coverage(r["unicodeRange"]) for r in rows)))
    resources,coverage=fonts[identity]
    if clip.get("fontFile"):
        mine=("local",clip["fontFile"]["sha256"])
        if mine not in fonts:fonts[mine]=local_faces(clip)
        # Letters the font does not have come from the bundled one, as in the preview.
        groups=[fonts[mine],resources]
    else:
        if any(ord(c) not in coverage for c in str(clip.get("text") or "") if c not in "\r\n\t"):
            raise ValueError("Text contains a glyph absent from the exact bundled face.")
        groups=[resources]
    def color(value):
        r,g,b,a=_rgba(value,context["colors"])
        return "rgba("+",".join(map(str,(r,g,b,a/255)))+")"
    reach=zoom/(smallest or zoom)
    cx,cy=plan["rotation_center"]
    # Two spare pixels where the region was widened, so scaling never samples past its edge.
    spare=2 if reach>1 else 0
    region=[math.floor(cx-cx*reach)-spare,math.floor(cy-cy*reach)-spare,
            math.ceil(cx+(width-cx)*reach)+spare,math.ceil(cy+(height-cy)*reach)+spare] if reach>1 else [0,0,width,height]
    if styled(clip):
        drawing=dict(_styled_drawing(clip,color,zoom,moment,width,height),region=region)
    else:
        drawing=dict(plan=dict(plan,lines=[dict(text=row["text"],x=row["x"],y=row["y"]) for row in plan["lines"]]),
            region=region,fill=color(plan["fill_color"]),outline=color(plan["outline_color"]),
            shadow=color(plan["shadow_color"] or plan["fill_color"]),
            background=color(plan["background"]["color"]) if plan["background"] else None)
    faces=[(r["sha256"],r["weight"],r["unicodeRange"]) for group in groups for r in group]
    key=hashlib.sha256(json.dumps(dict(drawing=drawing,faces=faces,version=LAYER_VERSION),
        sort_keys=True,ensure_ascii=False,allow_nan=False).encode("utf-8")).hexdigest()
    return dict(key=key,drawing=drawing,groups=groups,plan=plan,zoom=zoom,
                center=(cx,cy),font_sha256=sorted({r["sha256"] for group in groups for r in group}))

def edge_runtime():
    """Locate only an already installed Microsoft Edge runtime, never PATH."""
    candidates=[]
    try:
        import winreg
        for root in (winreg.HKEY_LOCAL_MACHINE,winreg.HKEY_CURRENT_USER):
            for view in (winreg.KEY_WOW64_64KEY,winreg.KEY_WOW64_32KEY):
                try:
                    with winreg.OpenKey(root,r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe",0,winreg.KEY_READ|view) as key:
                        candidates.append(Path(winreg.QueryValue(key,None)))
                except OSError:pass
    except ImportError:pass
    for name in ("ProgramFiles(x86)","ProgramFiles","LOCALAPPDATA"):
        folder=os.environ.get(name)
        if folder:candidates.append(Path(folder)/"Microsoft/Edge/Application/msedge.exe")
    if sys.platform.startswith("linux"):
        # Same headless --dump-dom on Linux: Edge, then Chrome or Chromium at their package paths (never PATH).
        candidates+=[Path(p) for p in ("/opt/microsoft/msedge/msedge","/opt/google/chrome/chrome",
                     "/usr/lib/chromium/chromium","/usr/lib/chromium-browser/chromium-browser","/usr/bin/chromium")]
    if sys.platform=="darwin":
        # Same headless --dump-dom from the app bundles: Edge, then Chrome or Chromium.
        for apps in (Path("/Applications"),Path.home()/"Applications"):
            candidates+=[apps/b for b in ("Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                         "Google Chrome.app/Contents/MacOS/Google Chrome","Chromium.app/Contents/MacOS/Chromium")]
    for path in candidates:
        if path.is_file():return path
    raise ValueError("Installed Microsoft Edge Canvas runtime is unavailable.")

_last_stderr=[b""]

def _run(argv,cancel,timeout=45):
    """Bound both pipes and terminate the isolated process on cancellation."""
    # Windows can run the host app under a compatibility shim (__COMPAT_LAYER=DetectorsAppHealth);
    # inherited by Edge it makes --dump-dom write nothing, so the child starts without it.
    env={k:v for k,v in os.environ.items() if k.upper()!="__COMPAT_LAYER"}
    proc=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,env=env,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    buffers=[bytearray(),bytearray()]
    fault=threading.Event()
    def drain(stream,target,limit):
        try:
            while True:
                raw=stream.read(65536)
                if not raw:break
                if len(target)+len(raw)>limit:
                    fault.set();proc.kill();break
                target.extend(raw)
        except (OSError,ValueError):fault.set()
        finally:stream.close()
    threads=[threading.Thread(target=drain,args=(stream,target,limit),daemon=True)
        for stream,target,limit in zip((proc.stdout,proc.stderr),buffers,(192*1024*1024,1024*1024))]
    for t in threads:t.start()
    deadline=time.monotonic()+timeout
    try:
        while proc.poll() is None:
            if (cancel and cancel()) or time.monotonic()>deadline:
                raise InterruptedError("Canvas text preparation cancelled or timed out.")
            if fault.is_set():raise ValueError("Canvas text runtime exceeded its output budget.")
            time.sleep(.025)
        # Edge's helper processes hold the pipes a while longer, on a busy PC for several seconds.
        for t in threads:t.join(20)
        _last_stderr[:]=[bytes(buffers[1][-600:])]
        if fault.is_set() or proc.returncode or any(t.is_alive() for t in threads):
            raise ValueError("Canvas text runtime did not complete (exit "+str(proc.returncode)+").")
        return bytes(buffers[0])
    finally:
        if proc.poll() is None:proc.kill()
        try:proc.wait(timeout=20)
        except subprocess.TimeoutExpired:pass  # already told to end; what went wrong before counts
        for t in threads:t.join(3)

class Layer:
    """One finished title picture: PNG bytes and where its top left corner sits in the frame."""
    __slots__=("left","top","png")

    def __init__(self,left,top,png):
        self.left,self.top,self.png=int(left),int(top),png

    def image(self):
        from PIL import Image
        return Image.open(io.BytesIO(self.png)).convert("RGBA")

def write_file(path, raw):
    """Replace ``path`` in one step, so a cancelled export never leaves half a file."""
    fd,tmp=tempfile.mkstemp(prefix="text-",suffix=".tmp",dir=Path(path).parent)
    try:
        with os.fdopen(fd,"wb") as out:out.write(raw)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def _stored(path):
    """A drawing kept from an earlier export, or None when it is absent or damaged."""
    try:
        head,_,png=path.read_bytes().partition(b"\n")
        row=json.loads(head)
        if hashlib.sha256(png).hexdigest()==row["sha256"]:
            return Layer(row["left"],row["top"],png)
    except (OSError,ValueError,KeyError,TypeError):pass
    return None

def _draw(specs, cancel):
    """One Edge run: the first drawings of ``specs``, all of them unless they get very big."""
    import html
    families={}; faces=[]; titles=[]
    for spec in specs:
        used=[]
        for group in spec["groups"]:
            identity=tuple((r["sha256"],r["weight"],r["unicodeRange"]) for r in group)
            if identity not in families:
                families[identity]="IMKFrozen"+str(len(families))
                faces+=[dict(family=families[identity],bytes=base64.b64encode(r["bytes"]).decode("ascii"),
                             weight=r["weight"],unicodeRange=r["unicodeRange"]) for r in group]
            used.append(families[identity])
        titles.append(dict(spec["drawing"],family=", ".join(used)))
    # The function: a font's own text or a title could hold the placeholder, or a backslash.
    painted="<script>"+painter()+"</script>" if any(t.get("clip") for t in titles) else ""
    runtime=edge_runtime()
    # Disposable profile and document are OS scratch, never user project/data.
    # A helper of Edge may hold a profile file a moment longer: that never fails the export.
    with tempfile.TemporaryDirectory(prefix="imk-canvas-",ignore_cleanup_errors=True) as folder:
        root=Path(folder)
        payload=json.dumps(dict(faces=faces,titles=titles,max=MAX_RUN_BYTES),ensure_ascii=True)
        script=_SCRIPT.replace("PAYLOAD",payload.replace("<","\\u003c"))
        page=root/"text.html"
        page.write_text('<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'unsafe-inline\'; font-src data:"><pre id="result"></pre>'+painted+'<script>'+script+'</script>',encoding="utf-8")
        raw=_run([str(runtime),"--headless=new","--disable-gpu","--no-first-run",
            "--no-default-browser-check","--disable-background-networking",
            "--disable-component-update","--disable-extensions",
            "--user-data-dir="+str(root/"profile"),"--virtual-time-budget=5000",
            "--dump-dom",page.as_uri()],cancel,timeout=150+2*len(specs))
    match=re.search(rb'<pre id="result">(.*?)</pre>',raw,re.S)
    if not match or not match[1]:
        tail=(_last_stderr[0] or b"").decode("utf-8","replace").strip().splitlines()[-2:]
        raise ValueError("Canvas text result is missing (Edge wrote "+str(len(raw))+" bytes; "+" / ".join(tail)[:160]+").")
    result=json.loads(html.unescape(match[1].decode("utf-8")))
    if "error" in result:raise ValueError("Bundled Canvas text preparation failed.")
    rows=result["titles"]
    if not 0<len(rows)<=len(specs):raise ValueError("Canvas text result is incomplete.")
    layers=[]
    for row in rows:
        layer=Layer(row["left"],row["top"],base64.b64decode(row["png"],validate=True))
        if layer.image().size!=(row["width"],row["height"]):raise ValueError("Canvas text dimensions differ.")
        layers.append(layer)
    return layers

def draw_titles(specs, cancel=None, cache_dir=None):
    """``{key: Layer}`` for every spec. Equal content is drawn once and Edge starts once for all
    of it; drawings already in ``cache_dir`` need no Edge at all."""
    layers={}; missing={}
    for spec in specs:
        key=spec["key"]
        if key in layers or key in missing:continue
        found=_stored(Path(cache_dir)/("title-"+key+".layer")) if cache_dir else None
        if found:layers[key]=found
        else:missing[key]=spec
    waiting=list(missing.values())
    while waiting:
        if cancel and cancel():raise InterruptedError("Text preparation cancelled.")
        drawn=_draw(waiting,cancel)
        for spec,layer in zip(waiting,drawn):
            layers[spec["key"]]=layer
            if cache_dir:
                head=json.dumps(dict(left=layer.left,top=layer.top,sha256=hashlib.sha256(layer.png).hexdigest()))
                write_file(Path(cache_dir)/("title-"+spec["key"]+".layer"),head.encode("ascii")+b"\n"+layer.png)
        waiting=waiting[len(drawn):]
    return layers

def place(image, layer, spec, zoom, width, height):
    """The full transparent frame with a finished title picture on it, scaled from the zoom it was
    drawn at to ``zoom`` around the title's own anchor."""
    from PIL import Image
    frame=Image.new("RGBA",(width,height))
    ratio=zoom/spec["zoom"]
    if ratio==1:
        frame.paste(image,(layer.left,layer.top))
        return frame
    (cx,cy),(w,h)=spec["center"],image.size
    left,top=cx+(layer.left-cx)*ratio,cy+(layer.top-cy)*ratio
    x0,y0=max(0,math.ceil(left)),max(0,math.ceil(top))
    x1,y1=min(width,math.floor(left+w*ratio)),min(height,math.floor(top+h*ratio))
    if x1>x0 and y1>y0:
        box=((x0-left)/ratio,(y0-top)/ratio,min(w,(x1-left)/ratio),min(h,(y1-top)/ratio))
        frame.paste(image.resize((x1-x0,y1-y0),Image.Resampling.BICUBIC,box=box),(x0,y0))
    return frame

def raster_canvas(clip, context, width, height, zoom=1., cancel=None):
    if cancel and cancel():raise InterruptedError("Text preparation cancelled.")
    spec=title_spec(clip,context,width,height,zoom)
    layer=draw_titles([spec],cancel)[spec["key"]]
    return place(layer.image(),layer,spec,zoom,width,height),spec["plan"],spec["font_sha256"]
