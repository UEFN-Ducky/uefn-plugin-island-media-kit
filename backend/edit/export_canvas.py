"""Exact frozen Canvas text in an isolated installed Edge headless process.

No UI panel, user browser profile, downloaded runtime or system font fallback.
"""
from __future__ import annotations
import base64
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

_SCRIPT = r"""
(async () => {
 try {
  const payload = PAYLOAD;
  for (const face of payload.faces) {
    const f = new FontFace('IMKFrozen', 'url(data:font/woff2;base64,'+face.bytes+')',
      {weight:String(face.weight), style:'normal', unicodeRange:face.unicodeRange});
    await f.load(); document.fonts.add(f);
  }
  await document.fonts.ready;
  const p=payload.plan, canvas=document.createElement('canvas');
  canvas.width=payload.width;canvas.height=payload.height;
  const x=canvas.getContext('2d');
  x.font=p.weight+' '+p.size+'px IMKFrozen';
  x.textAlign=p.align;x.textBaseline='middle';
  if(p.rotation_degrees) {
    x.translate(...p.rotation_center);x.rotate(p.rotation_degrees*Math.PI/180);
    x.translate(-p.rotation_center[0],-p.rotation_center[1]);
  }
  if(p.background) {
    x.fillStyle=payload.background;
    x.beginPath();x.roundRect(...p.background.rect,p.background.radius);x.fill();
  }
  for(const line of p.lines) {
    if(p.outline_width) {
      x.lineJoin='round';x.lineWidth=p.outline_width;
      x.strokeStyle=payload.outline;x.strokeText(line.text,line.x,line.y);
    }
    x.shadowColor=payload.shadow;x.shadowBlur=p.shadow_blur;
    x.fillStyle=payload.fill;x.fillText(line.text,line.x,line.y);
    x.shadowBlur=0;
  }
  document.getElementById('result').textContent=JSON.stringify({png:canvas.toDataURL('image/png').split(',')[1]});
 } catch(e) {document.getElementById('result').textContent=JSON.stringify({error:String(e)});}
})();
"""

def _payload(clip, context, width, height, zoom):
    from .export_text import font_resources, layout, _rgba
    from .export_fonts import _coverage
    plan=layout(clip,context,width,height,zoom)
    resources=font_resources(context,clip)
    coverage=set().union(*(_coverage(r["unicodeRange"]) for r in resources))
    if any(ord(c) not in coverage for c in str(clip.get("text") or "") if c not in "\r\n\t"):
        raise ValueError("Text contains a glyph absent from the exact bundled face.")
    def color(value):
        r,g,b,a=_rgba(value,context["colors"])
        return "rgba("+",".join(map(str,(r,g,b,a/255)))+")"
    return dict(plan=plan,width=width,height=height,
        faces=[dict(bytes=base64.b64encode(r["bytes"]).decode("ascii"),
                    weight=r["weight"],unicodeRange=r["unicodeRange"]) for r in resources],
        fill=color(plan["fill_color"]),outline=color(plan["outline_color"]),
        shadow=color(plan["shadow_color"] or plan["fill_color"]),
        background=color(plan["background"]["color"]) if plan["background"] else None), plan, sorted({r["sha256"] for r in resources})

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
        for t in threads:t.join(3)
        _last_stderr[:]=[bytes(buffers[1][-600:])]
        if fault.is_set() or proc.returncode or any(t.is_alive() for t in threads):
            raise ValueError("Canvas text runtime did not complete (exit "+str(proc.returncode)+").")
        return bytes(buffers[0])
    finally:
        if proc.poll() is None:proc.kill()
        proc.wait(timeout=3)
        for t in threads:t.join(3)

def raster_canvas(clip, context, width, height, zoom=1., cancel=None):
    from PIL import Image
    import html
    import re
    if cancel and cancel():raise InterruptedError("Text preparation cancelled.")
    payload,plan,identities=_payload(clip,context,width,height,zoom)
    runtime=edge_runtime()
    # Disposable profile and document are OS scratch, never user project/data.
    with tempfile.TemporaryDirectory(prefix="imk-canvas-") as folder:
        root=Path(folder)
        script=_SCRIPT.replace("PAYLOAD",json.dumps(payload,ensure_ascii=True).replace("<","\\u003c"))
        page=root/"text.html"
        page.write_text('<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'unsafe-inline\'; font-src data:"><pre id="result"></pre><script>'+script+'</script>',encoding="utf-8")
        raw=_run([str(runtime),"--headless=new","--disable-gpu","--no-first-run",
            "--no-default-browser-check","--disable-background-networking",
            "--disable-component-update","--disable-extensions",
            "--user-data-dir="+str(root/"profile"),"--virtual-time-budget=5000",
            "--dump-dom",page.as_uri()],cancel)
        match=re.search(rb'<pre id="result">(.*?)</pre>',raw,re.S)
        if not match:
            tail=(_last_stderr[0] or b"").decode("utf-8","replace").strip().splitlines()[-2:]
            raise ValueError("Canvas text result is missing (Edge wrote "+str(len(raw))+" bytes; "+" / ".join(tail)[:160]+").")
        result=json.loads(html.unescape(match[1].decode("utf-8")))
        if "error" in result:raise ValueError("Bundled Canvas text preparation failed.")
        png=base64.b64decode(result["png"],validate=True)
        if len(png)>128*1024*1024:raise ValueError("Canvas text PNG exceeded its byte budget.")
        image=Image.open(io.BytesIO(png)).convert("RGBA")
        if image.size!=(width,height):raise ValueError("Canvas text dimensions differ.")
        return image,plan,identities
