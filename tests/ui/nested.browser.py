"""Nested videos, adjustment clips and detached sound in the real panel's preview (hidden Edge), with the real
saving and the real backend/edit/ops/resolve.py behind it. Needs FFmpeg for its footage.

Run: py -3 tests/ui/nested.browser.py [folder for pictures]
"""
import copy
import importlib
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
SITE = "http://kit.test"
pkg = types.ModuleType("nested_panel")
pkg.__path__ = [str(ROOT / "backend")]
sys.modules["nested_panel"] = pkg
contracts, ops, context = (importlib.import_module("nested_panel." + n) for n in ("contracts", "edit.ops", "render.context"))
CLIP = dict(speed=1, volume=1, muted=False, fadeIn=0, fadeOut=0, opacity=1, scale=1, x=0, y=0, rot=0, flip=False, fit="contain", exp=1, con=1, sat=1,
            temp=0, blend="source-over", effect="none", trans="none", transDur=.5, transOut="none", transOutDur=.5)


def clip(ident, track, start, a, b, **more):
    return {**CLIP, "id": ident, "mediaId": None, "track": track, "start": start, "in": a, "out": b, **more}


def lane(ident, **more):
    return dict(id=ident, hide=False, mute=False, lock=False, **more)


def video(ident, name, lanes, clips):
    return dict(id=ident, name=name, clips=clips, lanes=lanes, markers=[], inPt=None, outPt=None, vMode="trailer", target=24, ga={}, aspect="16:9")


INTRO = video("intro", "Intro", [lane("T"), lane("V1", main=True)], [
    clip("shot", "V1", 0, 0, 4, mediaId="rb"),
    clip("title", "T", 0, 0, 4, kind="text", text="SKY RUSH\nSeason 2", font="Bungee", weight=400, size=60, color="var(--green)", align="center", ty=.5)])
# 0-1 blue footage, 1-5 the intro (red, then blue), darkened from 4 to 4.8, sound without a picture from 5.5.
MAIN = video("s1", "Trailer", [lane("A"), lane("V1", main=True), lane("S")], [
    clip("plain", "V1", 0, 2.2, 3.2, mediaId="rb"), clip("nest", "V1", 1, 0, 4, kind="seq", seqId="intro", volume=.5),
    clip("dark", "A", 4, 0, .8, kind="adjust", fx=[dict(id="letterbox", params=dict(size=50))]),
    clip("sound", "S", 5.5, 0, 1.5, kind="audio", mediaId="rb", volume=.8)])


class Data:
    def __init__(self): self.docs = {}
    def scope(self): return dict(kind="local", readOnly=False)
    def get(self, key, **kw): return copy.deepcopy(self.docs.get(key))
    def put(self, key, value, **kw): self.docs[key] = copy.deepcopy(value)
    def items(self, prefix=""): return {k: copy.deepcopy(v) for k, v in self.docs.items() if k.startswith(prefix)}
    def delete(self, key): self.docs.pop(key, None)


class Host:
    def __init__(self, folder):
        self.calls = []
        installed = Path(os.environ.get("LOCALAPPDATA") or "") / "Programs/UEFN Ducky/_internal/tools/ffmpeg/ffmpeg.exe"
        file, tool = folder / "rb.webm", str(installed) if installed.is_file() else shutil.which("ffmpeg")
        assert tool, "FFmpeg is not on this PC"
        subprocess.run([tool, "-v", "error", "-y", "-f", "lavfi", "-i", "color=red:s=320x180:r=30:d=2", "-f", "lavfi", "-i", "color=blue:s=320x180:r=30:d=2", "-f", "lavfi", "-i", "sine=440:d=4",
                        "-filter_complex", "[0][1]concat=n=2:v=1[v]", "-map", "[v]", "-map", "2:a", "-c:v", "libvpx-vp9", "-deadline", "realtime", "-cpu-used", "8", "-g", "10", "-c:a", "libopus", str(file)],
                       check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.bytes = file.read_bytes()
        api = types.SimpleNamespace(data=Data(), plugin_id="fixture", is_enabled=lambda: True, changeset=types.SimpleNamespace(record=lambda **kw: None))
        self.core = contracts.Core(api)
        self.core.emit = lambda *a, **kw: None
        self.base = contracts.build(api, self.core)
        self.resolve = ops.build(api, self.core, {})["imk_edit_resolved"]
        self.pid = self.base["imk_project_create"]("Test island")["item"]["id"]
        api.data.put("asset.rb", dict(id="rb", status="ready", sha256="1" * 64, size=len(self.bytes), name="rb.webm", mime="video/webm"))

        def fill(project):
            project["video"].update(media=[dict(id="rb", name="Red and blue", kind="video", asset_ref="rb", mime="video/webm", w=320, h=180, fps=30, duration=4, hue=48)],
                                    seqs=[copy.deepcopy(MAIN), copy.deepcopy(INTRO)], seqCur="s1", **{k: copy.deepcopy(MAIN[k]) for k in ("clips", "lanes", "aspect")})
            return project
        out = self.core.mutate(self.pid, self.core.get_project(self.pid)["revision"], "fixture", fill)
        assert out["ok"], out

    def call(self, method, params):
        self.calls.append(method)
        project = self.core.get_project(self.pid)
        if method == "imk_edit_resolved":
            return self.resolve(**params)
        if method == "imk_project_list":
            return dict(ok=True, items=[dict(id=self.pid, name=project["name"], updated=1, revision=project["revision"], summary={})])
        if method == "imk_project_open":
            return dict(ok=True, item=project, missing=[], later=[], ingest={}, links=dict(rb=dict(url=SITE + "/media/rb.webm", mime="video/webm", size=len(self.bytes))))
        if method in self.base:
            return self.base[method](**params)
        return dict(ok=True, items=[], item=project, revision=project["revision"])

    def message(self, name, params):
        if name == "plugin.call":
            return self.call(params["method"], {k: v for k, v in (params.get("params") or {}).items() if v is not None})
        return dict(vars={}) if name == "theme.get" else dict(ok=True)


PARENT = """<iframe id=p sandbox="allow-scripts" style="width:1500px;height:950px;border:0" src="/plugin-ui/island-media-kit/ui/index.html"></iframe><script>
addEventListener('message',async e=>{const m=e.data;if(!m?.method)return;const result=JSON.parse(await hostCall(m.method,JSON.stringify(m.params||{})));e.source.postMessage({channel:'uefn-plugin-ui',id:m.id,ok:true,result},'*')});</script>"""
FIND = """() => { const r=document.getElementById('imk-root'),k=Object.keys(r).find(k=>k.startsWith('__reactContainer$'));
 let f=r[k].stateNode.current; while(f&&!(f.stateNode&&f.stateNode.renderVals))f=f.child; window.c=f.stateNode;
 window.toasts=[];const say=c.toast.bind(c);c.toast=m=>{toasts.push(m);say(m)};
 window.pixel=()=>{const v=c.canvasRef.current,d=v.getContext('2d').getImageData(v.width/8,v.height/8,1,1).data;return d[0]>150&&d[2]<90?'red':d[2]>150&&d[0]<90?'blue':d[0]+d[1]+d[2]<90?'dark':[...d].join()} }"""
THEME = ":root{--bg:#0b0d10;--bg-panel:#101317;--card:#14171c;--bg-elevated:#1b1f26;--bg-hover:#22272f;--btn-bg:#22272f;--input-bg:#0f1216;--border:#2b313a;--border-light:#3a424d;--border-subtle:#20252c;--fg:#eceff3;--fg-dim:#b9c0ca;--fg-inverse:#0b0d10;--muted:#858e9a;--accent:#f2b84b;--amber:#f2b84b;--green:#4cc38a;--red:#ec5d5e;--blue:#5b9df5;--purple:#a78bfa;--purple-dim:#2a2440;--blue-dim:#1a2a40;--font-mono:monospace}body{background:var(--bg);color:var(--fg);font-family:system-ui}"


def serve(host):
    def answer(route):
        path, cors = route.request.url[len(SITE):].split("?")[0], {"Access-Control-Allow-Origin": "*"}
        if path == "/":
            return route.fulfill(body=PARENT, content_type="text/html")
        if path.startswith("/media/"):
            span = re.match(r"bytes=(\d+)-(\d*)", route.request.headers.get("range", ""))
            a, z = (int(span[1]), int(span[2] or len(host.bytes) - 1)) if span else (0, len(host.bytes) - 1)
            return route.fulfill(status=206 if span else 200, body=host.bytes[a:z + 1], content_type="video/webm",
                                 headers={**cors, "Accept-Ranges": "bytes", "Content-Range": "bytes %d-%d/%d" % (a, z, len(host.bytes))})
        file = ROOT / path.split("/plugin-ui/island-media-kit/")[-1]
        if "/plugin-ui/island-media-kit/" in path and file.is_file():
            body = file.read_bytes()
            return route.fulfill(body=THEME.encode() + body if file.name == "style.css" else body, content_type=mimetypes.guess_type(file.name)[0] or "text/javascript", headers=cors)
        route.fulfill(status=200, body="", content_type="text/javascript")
    return answer


errors, shots = [], Path(sys.argv[1]) if len(sys.argv) > 1 else None
with tempfile.TemporaryDirectory(prefix="imk-nested-panel-") as tmp, sync_playwright() as p:
    host = Host(Path(tmp))
    browser = p.chromium.launch(headless=True, channel="msedge", args=["--disable-features=IsolateSandboxedIframes", "--disable-site-isolation-trials", "--autoplay-policy=no-user-gesture-required"])
    page = browser.new_page(viewport=dict(width=1500, height=950))
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.expose_function("hostCall", lambda name, params: json.dumps(host.message(name, json.loads(params))))
    page.route("**/*", serve(host))
    page.goto(SITE + "/")
    frame = page.frames[1]
    frame.wait_for_function("document.body.innerText.includes('Test island')")
    frame.evaluate(FIND)
    frame.evaluate("()=>{c.openProject(c.state.projects[0])}")
    frame.wait_for_function("c.state.pid&&!c.state.projectLoading&&c.state.media.length")
    frame.evaluate("()=>new Promise(r=>c.setState({tab:'video'},r))")
    asked = lambda: host.calls.count("imk_edit_resolved")

    def until(js, what):
        try:
            frame.wait_for_function(js, timeout=9000)
        except Exception:
            raise AssertionError("%s: %s, asked %d" % (what, frame.evaluate("({t:c.tNow,pixel:pixel(),save:c.state.saveState,error:c.state.nsError,busy:c.nsBusy,pool:Object.keys(c.pool)})"), asked()))

    def shows(t, colour):
        frame.evaluate("t=>c.seek(t)", t)
        until("c.tNow===%r&&pixel()==='%s'" % (t, colour), "%s s is %s" % (t, colour))

    def saved():
        page.wait_for_timeout(900)
        until("c.persistSig()===c.savedSig&&!c.inflight&&!c.nsBusy", "saved and answered")

    # The nested video's red and blue, the adjustment's own seconds, and sound that brings no picture.
    for t, colour in ((.5, "blue"), (1.5, "red"), (3.5, "blue"), (4.4, "dark"), (4.9, "blue"), (3.9, "blue"), (5.2, "dark"), (6, "dark")):
        shows(t, colour)
    until("c.pool.sound&&c.pool.sound._active", "the detached sound has a player")
    assert frame.evaluate("c.pool.sound.volume") == .8 and not frame.evaluate("c.pool.sound.muted")
    shows(1.5, "red")
    if shots:
        page.screenshot(path=str(shots / "nested.png"))
    assert abs(frame.evaluate("c.pool['nest.shot'].volume") - .5) < 1e-6
    frame.evaluate("()=>c.play()")
    until("c.tNow>2.2&&!c.pool['nest.shot'].paused&&c.pool['nest.shot'].currentTime>1", "the nested footage plays")
    frame.evaluate("()=>c.pause()")
    assert asked() == 1, asked()

    # The submission checks look at what is exported: the title inside the nested video, not the sound's hidden picture.
    checks = lambda: {q["label"]: (q["mark"] != "!", q["detail"]) for q in frame.evaluate("c.renderVals().autoChecks")}
    assert checks()["No text, logos or pictures"] == (False, "1 to remove for Discover") and checks()["16:9 sources"] == (True, "1 source"), checks()

    # The timeline and the selection have the outer clip; a click on its picture picks it.
    assert frame.evaluate("[...document.querySelectorAll('[data-clip]')].map(e=>e.dataset.clip).filter(Boolean).sort().join()") == "dark,nest,plain,sound"
    assert "Intro" in frame.locator("[data-clip=nest]").inner_text() and "Adjustment" in frame.locator("[data-clip=dark]").inner_text()
    frame.evaluate("""()=>{const v=c.canvasRef.current,b=v.getBoundingClientRect();v.dispatchEvent(new PointerEvent('pointerdown',{button:0,bubbles:true,clientX:b.left+b.width/2,clientY:b.top+b.height/2}));dispatchEvent(new PointerEvent('pointerup'))}""")
    until("c.state.sel.join()==='nest'", "a click picks the nested clip")

    # An edit counts at once, and is asked about once when it is saved.
    frame.evaluate("()=>{c.seek(1.5);c.setClip('nest',{volume:.25})}")
    until("Math.abs(c.pool['nest.shot'].volume-.25)<1e-6", "the outer volume")
    assert asked() == 1
    saved()
    assert asked() == 2, asked()
    frame.evaluate("()=>c.setClip('nest',{start:2})")
    shows(3.5, "red")
    saved()
    shows(3.5, "red")
    frame.evaluate("()=>c.setClip('nest',{start:1})")
    saved()
    shows(3.5, "blue")
    count = asked()
    frame.evaluate("()=>c.setClip('plain',{exp:.9})")
    saved()
    assert asked() == count, "a new look of a plain clip changes nothing in the answer"

    # Its titles are captured with their own font, as the export checks them.
    sequence = lambda: host.core.get_project(host.pid)["video"]
    made = frame.evaluate("q=>IMKRenderContext.capture(q)", next(q for q in sequence()["seqs"] if q["id"] == "s1"))
    assert [(r["clip_id"], len(r["lines"])) for r in made["text_metrics"]] == [("nest.title", 2)] and made["fonts"][0]["family"] == "Bungee", made
    context.canonicalize(made, ops.resolved(sequence(), "s1"))

    # A video without such clips asks nothing, and coming back finds the answer still there.
    count = asked()
    frame.evaluate("()=>c.switchSeq('intro')")
    shows(.5, "red")
    frame.evaluate("()=>c.switchSeq('s1')")
    shows(1.5, "red")
    saved()
    assert asked() == count, asked() - count

    # A nested video that changed is played as it is now; one of another shape says so on its clip, once.
    frame.evaluate("()=>new Promise(r=>c.setState(s=>({seqs:s.seqs.map(q=>q.id==='intro'?{...q,clips:q.clips.map(x=>x.id==='shot'?{...x,in:2.2,out:3.8}:x)}:q)}),r))")
    shows(1.5, "blue")
    frame.evaluate("()=>{toasts.length=0;c.setState(s=>({seqs:s.seqs.map(q=>q.id==='intro'?{...q,aspect:'1:1'}:q)}))}")
    frame.locator("[data-clip=nest] [data-nested-error]").wait_for(timeout=9000)
    assert "another shape" in frame.locator("[data-nested-error]").inner_text() and frame.locator("[data-nested-error]").count() == 1
    assert not [t for t in frame.evaluate("toasts") if "shape" in t]
    if shots:
        page.screenshot(path=str(shots / "nested-error.png"))
    shows(.5, "blue")
    frame.evaluate("()=>{c.setState(s=>({seqs:s.seqs.map(q=>q.id==='intro'?{...q,aspect:'16:9'}:q)}))}")
    frame.locator("[data-nested-error]").wait_for(state="detached", timeout=9000)
    shows(1.5, "blue")

    # Footage is red, then blue. Reversed it ends on red: that is what waits after it and shows under a transition.
    back = clip("back", "V1", 0, 0, 4, mediaId="rb", rev=True)
    put = lambda *clips: frame.evaluate("clips=>new Promise(r=>c.setState({clips,sel:[]},r))", list(clips))
    put(back, clip("empty", "V1", 4, 0, 3, kind="text", text="", trans="push", transDur=1))
    shows(.5, "blue")
    frame.evaluate("()=>c.seek(4.05)")
    until("c.pool.back&&!c.pool.back.seeking&&Math.abs(c.pool.back.currentTime-.04)<.11&&pixel()==='red'", "a reversed clip leaves on the first picture of its footage")
    put({**back, "start": 1})
    frame.evaluate("()=>c.seek(.2)")
    until("!c.pool.back.seeking&&Math.abs(c.pool.back.currentTime-4)<.11", "and waits for its start on the last one")
    # One take whose sound was detached is still an unedited take; a reversed one is not.
    frame.evaluate("()=>new Promise(r=>c.setState({vMode:'gameplay'},r))")
    put(clip("take", "V1", 0, 0, 4, mediaId="rb"), clip("own", "S", 0, 0, 4, mediaId="rb", kind="audio"))
    saved()
    assert checks()["Single unedited take"] == (True, "1 clip") and checks()["No text overlays"][0], checks()
    put(back)
    assert checks()["Single unedited take"][0] is False and "edited" in checks()["Single unedited take"][1], checks()
    frame.evaluate("()=>new Promise(r=>c.setState({vMode:'trailer'},r))")
    # A plain clip waits where it always did, also a fast one; a ramp that ends in a freeze waits on that picture.
    for more, at in ((dict(), 3.96), (dict(speed=4), 3.96), (dict(hold=[dict(t=4, d=1)]), 4), (dict(rev=True, ramp=[dict(t=0, v=2), dict(t=4, v=.5)]), .04)):
        put({**clip("back", "V1", 0, 0, 4, mediaId="rb"), **more})
        frame.evaluate("()=>c.seek(.5)")
        until("c.pool.back&&c.pool.back._active&&!c.pool.back.seeking", more)
        frame.evaluate("()=>c.seek(IMKExt.length(c.state.clips[0])+.3)")
        until("!c.pool.back._active&&!c.pool.back.seeking&&Math.abs(c.pool.back.currentTime-%r)<.11" % at, "%s waits at %s" % (more, at))
    browser.close()
assert not errors, errors
print("PASS nested: colours of a nested video, an adjustment clip on its own seconds, detached sound without a picture, live volume and moves, one question per saved change and none for plain videos, titles captured, submission checks of what is exported, an error on its clip, reversed and ramped clips wait on their own first and last picture")
