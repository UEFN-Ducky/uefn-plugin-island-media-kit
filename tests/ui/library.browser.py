"""The media library in the real panel (hidden Edge) with the real backend/library behind it: folders,
stars, tags, filter, where used, a moved file found again, and a found moment that plays its range.

Run: py -3 tests/ui/library.browser.py [folder for pictures]
"""
import base64
import copy
import hashlib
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
pkg = types.ModuleType("library_panel")
pkg.__path__ = [str(ROOT / "backend")]
sys.modules["library_panel"] = pkg
contracts, library, linked = (importlib.import_module("library_panel." + n) for n in ("contracts", "library", "media.linked"))
PIXEL = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPj/HwAEhQKBv8GTNwAAAABJRU5ErkJggg==")


class Data:
    def __init__(self): self.docs = {}
    def scope(self): return dict(kind="local", readOnly=False)
    def get(self, key, **kw): return copy.deepcopy(self.docs.get(key))
    def put(self, key, value, **kw): self.docs[key] = copy.deepcopy(value)
    def items(self, prefix=""): return {k: copy.deepcopy(v) for k, v in self.docs.items() if k.startswith(prefix)}
    def delete(self, key): self.docs.pop(key, None)


def ffmpeg():
    installed = Path(os.environ.get("LOCALAPPDATA") or "") / "Programs/UEFN Ducky/_internal/tools/ffmpeg/ffmpeg.exe"
    return str(installed) if installed.is_file() else shutil.which("ffmpeg")


class Host:
    """What the panel talks to: the library is the real one, projects and links are small stand-ins."""
    def __init__(self, folder):
        self.data, self.calls, self.refuse = Data(), [], False
        api = types.SimpleNamespace(data=self.data, plugin_id="fixture", is_enabled=lambda: True, changeset=types.SimpleNamespace(record=lambda **kw: None))
        self.core = contracts.Core(api)
        self.core.emit = lambda *a, **kw: None
        self.base, self.library = contracts.build(api, self.core), library.build(api, self.core, {})
        self.pid = self.base["imk_project_create"]("Test island")["item"]["id"]
        self.file = folder / "takes" / "run.webm"
        self.file.parent.mkdir()
        made = subprocess.run([ffmpeg(), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=30:d=8", "-c:v", "libvpx-vp9", "-deadline", "realtime",
                               "-cpu-used", "8", "-g", "15", str(self.file)], capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) if ffmpeg() else None
        self.video = bool(made and made.returncode == 0)
        if not self.video:
            self.file.write_bytes(b"no codec here" * 999)
        self.bytes = self.file.read_bytes()
        stat, sha, aid = linked._identity(self.file), hashlib.sha256(self.bytes).hexdigest(), "a" * 32
        self.data.put("link." + aid, dict(path=str(self.file), source_stat=stat))
        self.data.put("asset." + aid, dict(id=aid, storage="linked", linked_source_id=aid, source_stat=stat, sha256=sha, status="ready", size=len(self.bytes), name="run.webm"))
        media = [dict(id="run", name="Rooftop run", kind="video", asset_ref=aid, source_kind="linked", linked_source_id=aid, source_stat=stat, sha256=sha,
                      ingest_job_id="job", ingest_status="ready", w=320, h=180, fps=30, duration=8, hue=48, mime="video/webm")]
        for n, name in enumerate(("Boss fight", "Lobby", "Lobby again", "Drone flight")):
            pic = "p%d" % n
            self.data.put("asset." + pic, dict(id=pic, status="ready", sha256=str(max(n, 1) if n < 3 else 9) * 64))
            media.append(dict(id=pic, name=name, kind="image", asset_ref=pic, mime="image/png", w=1920, h=1080, duration=5, hue=200, sha256=str(max(1, min(n, 1)) if n in (1, 2) else n + 5) * 64))

        def fill(project):
            project["video"]["media"] = media
            clips = [dict(id="c0", mediaId="p0", track="V1", start=0, speed=1, volume=1, muted=False, fadeIn=0, fadeOut=0, opacity=1, scale=1, x=0, y=0, rot=0,
                          flip=False, fit="contain", exp=1, con=1, sat=1, temp=0, blend="source-over", effect="none", trans="none", transDur=.5, transOut="none", transOutDur=.5, **{"in": 0, "out": 5})]
            project["video"]["seqs"][0]["clips"] = project["video"]["clips"] = clips
            return project
        out = self.core.mutate(self.pid, self.core.get_project(self.pid)["revision"], "fixture", fill)
        assert out["ok"], out
        self.data.put(library.STORE + sha, dict(version=library.footage.VERSION, duration=8., bin=.5, cuts=[], motion=[.01] * 6 + [.3, .3] + [.01] * 8, loud=[], beats=[],
                                                text=[dict(start=5., end=7., text="JUMP PAD", seen=2)], text_state="read", has_video=True, has_sound=False))

    def call(self, method, params):
        self.calls.append(method)
        if method in self.library:
            return dict(ok=False, error="Unknown method") if self.refuse else self.library[method](**params)
        project = self.core.get_project(self.pid)
        if method == "imk_project_list":
            return dict(ok=True, items=[dict(id=self.pid, name=project["name"], updated=1, revision=project["revision"], summary={})])
        ingest = dict(ok=True, item=dict(id="job", status="completed", stage="ready", progress=1), proxy_transport=dict(ok=True, playable=True, url=SITE + "/media/run.webm?copy"),
                      original_transport=dict(ok=True, url=SITE + "/media/run.webm?original"))
        if method == "imk_project_open":
            return dict(ok=True, item=project, missing=[], later=[], ingest=dict(job=ingest), links={m["asset_ref"]: dict(url=SITE + "/media/p.png", mime="image/png", size=len(PIXEL))
                                                                                                    for m in project["video"]["media"] if m["kind"] == "image"})
        if method == "imk_media_ingest_get":
            return ingest
        if method in self.base:
            return self.base[method](**params)
        if method == "imk_media_put":
            def change(doc):
                next(m for m in doc["video"]["media"] if m["id"] == params["media_id"]).update(params["fields"])
                return doc
            return self.core.mutate(self.pid, params["expected_revision"], method, change)
        return dict(ok=True, items=[], item=project, revision=project["revision"])

    def message(self, name, params):
        if name == "plugin.call":
            return self.call(params["method"], {k: v for k, v in (params.get("params") or {}).items() if v is not None})
        if name == "files.pick":
            return dict(files=[dict(path=str(self.picked), kind="video", name="x")])
        return dict(vars={}) if name == "theme.get" else dict(confirmed=True) if name == "ui.confirm" else dict(ok=True)


PARENT = """<iframe id=p sandbox="allow-scripts" style="width:1500px;height:950px;border:0" src="/plugin-ui/island-media-kit/ui/index.html"></iframe><script>
addEventListener('message',async e=>{const m=e.data;if(!m?.method)return;const result=JSON.parse(await hostCall(m.method,JSON.stringify(m.params||{})));e.source.postMessage({channel:'uefn-plugin-ui',id:m.id,ok:true,result},'*')});</script>"""
FIND = """() => { const r=document.getElementById('imk-root'),k=Object.keys(r).find(k=>k.startsWith('__reactContainer$'));
 let f=r[k].stateNode.current; while(f&&!(f.stateNode&&f.stateNode.renderVals))f=f.child; window.c=f.stateNode }"""
THEME = ":root{--bg:#0b0d10;--card:#14171c;--sidebar:#101317;--bg-elevated:#1b1f26;--bg-hover:#22272f;--btn-bg:#22272f;--input-bg:#0f1216;--border:#2b313a;--border-light:#3a424d;--border-subtle:#20252c;--fg:#eceff3;--fg-dim:#b9c0ca;--fg-inverse:#0b0d10;--muted:#858e9a;--accent:#f2b84b;--amber:#f2b84b;--yellow:#e8d44d;--green:#4cc38a;--red:#ec5d5e;--blue:#5b9df5;--purple:#a78bfa;--purple-dim:#2a2440;--font-mono:monospace}body{background:var(--bg);color:var(--fg);font-family:system-ui}"


def serve(host):
    def answer(route):
        path = route.request.url[len(SITE):].split("?")[0]
        cors = {"Access-Control-Allow-Origin": "*"}
        if path == "/":
            return route.fulfill(body=PARENT, content_type="text/html")
        if path == "/media/run.webm":
            span = re.match(r"bytes=(\d+)-(\d*)", route.request.headers.get("range", ""))
            a, z = (int(span[1]), int(span[2] or len(host.bytes) - 1)) if span else (0, len(host.bytes) - 1)
            return route.fulfill(status=206 if span else 200, body=host.bytes[a:z + 1], content_type="video/webm",
                                 headers={**cors, "Accept-Ranges": "bytes", "Content-Range": "bytes %d-%d/%d" % (a, z, len(host.bytes))})
        if path.startswith("/media/"):
            return route.fulfill(body=PIXEL, content_type="image/png", headers=cors)
        file = ROOT / path.split("/plugin-ui/island-media-kit/")[-1]
        if "/plugin-ui/island-media-kit/" in path and file.is_file():
            body = file.read_bytes()
            if file.name == "style.css":
                body = THEME.encode() + body
            return route.fulfill(body=body, content_type=mimetypes.guess_type(file.name)[0] or "text/javascript", headers=cors)
        route.fulfill(status=200, body="", content_type="text/javascript")
    return answer


def panel(browser, host):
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
    frame.evaluate("()=>new Promise(r=>c.setState({tab:'video',lOpen:true,lTab:'media'},r))")
    return page, frame


errors, shots = [], Path(sys.argv[1]) if len(sys.argv) > 1 else None
with tempfile.TemporaryDirectory(prefix="imk-library-panel-") as tmp, sync_playwright() as p:
    host = Host(Path(tmp))
    browser = p.chromium.launch(headless=True, channel="msedge", args=["--disable-features=IsolateSandboxedIframes", "--disable-site-isolation-trials", "--autoplay-policy=no-user-gesture-required"])
    page, frame = panel(browser, host)
    side = frame.locator("aside").first
    until = lambda js: frame.wait_for_function(js, timeout=8000)
    tiles = lambda: frame.evaluate("[...document.querySelectorAll('aside [draggable=true]')].map(e=>e.title)")
    stored = lambda mid: (host.data.get("library." + host.pid) or {}).get("items", {}).get(mid, {})
    snap = lambda name: shots and page.wait_for_timeout(250) is None and page.screenshot(path=str(shots / (name + ".png")))
    side.get_by_label("Search your media").wait_for()
    assert len(tiles()) == 5, tiles()

    # A folder, two files in it, four stars on one: filter Gameplay, 4 stars.
    side.get_by_label("New folder").click()
    side.get_by_label("Folder name").fill("Gameplay")
    side.get_by_label("Folder name").press("Enter")
    side.get_by_text("Nothing fits this filter.").wait_for()
    side.get_by_role("button", name="All 5").click()
    for name in ("Boss fight", "Drone flight"):
        frame.locator("aside [draggable=true][title$='%s']" % name).click()
        side.get_by_label("Folder", exact=True).select_option(label="Gameplay")
    side.get_by_label("4 stars").click()
    side.get_by_label("Favourite").click()
    side.get_by_label("green", exact=True).click()
    side.get_by_label("Tags").fill("Aerial, slow , aerial")
    side.get_by_label("Tags").press("Enter")
    until("[...document.querySelectorAll('aside [draggable=true]')].some(e=>e.title==='\u2665 \u2605\u2605\u2605\u2605 Drone flight')")
    page.wait_for_timeout(200)
    assert stored("p3")["stars"] == 4 and stored("p3")["favourite"] and stored("p3")["color"] == "green", stored("p3")
    assert stored("p3")["tags"] == ["Aerial", "slow"], stored("p3")
    snap("details")
    side.get_by_role("button", name="Gameplay 2").click()
    side.get_by_role("button", name="Filter").click()
    side.get_by_label("Stars", exact=True).select_option("4")
    until("document.querySelectorAll('aside [draggable=true]').length===1")
    assert tiles()[0].endswith("Drone flight") and side.get_by_text("1 of 5").count() == 1
    snap("filter")
    side.get_by_role("button", name="Show all").click()
    side.get_by_label("Show", exact=True).select_option("duplicates")
    assert [t[-5:] for t in tiles()] == ["Lobby", "again"], tiles()
    side.get_by_label("Show", exact=True).select_option("unused")
    assert len(tiles()) == 4 and not any("Boss" in t for t in tiles())
    side.get_by_role("button", name="Show all").click()
    side.get_by_label("Search your media").fill("aer")
    until("document.querySelectorAll('aside [draggable=true]').length===1")
    side.get_by_label("Search your media").fill("")
    frame.locator("aside [draggable=true][title$='Boss fight']").click()
    side.get_by_text("Used in").wait_for()

    # A name is kept when it is done, never an empty one.
    name = side.get_by_label("Name", exact=True)
    name.fill("")
    name.press("Enter")
    assert frame.evaluate("c.md('p0').name") == "Boss fight"
    name.fill("Final boss")
    name.press("Enter")
    assert frame.evaluate("c.md('p0').name") == "Final boss"

    # The file moves and gets another name: missing, then found by its content.
    moved = Path(tmp) / "takes" / "archive" / "take 7.webm"
    moved.parent.mkdir()
    host.file.rename(moved)
    frame.evaluate("()=>c.order.load()")
    side.get_by_text("1 file is missing.").wait_for()
    snap("missing")
    side.get_by_role("button", name="Find it").click()
    side.get_by_text("1 file is missing.").wait_for(state="detached")
    assert host.data.get("link." + "a" * 32)["path"] == str(moved)
    # Not in its old folders: the person points at it.
    with tempfile.TemporaryDirectory() as other:
        host.picked = Path(shutil.move(moved, Path(other) / "elsewhere.webm"))
        frame.evaluate("()=>c.order.load()")
        frame.locator("aside [draggable=true][title$='Rooftop run']").click()
        side.get_by_role("button", name="Find this file").click()
        until("!c.order.busy&&c.order.rows.get('run').state==='ready'")
        assert host.data.get("link." + "a" * 32)["path"] == str(host.picked)

        # Inside the footage: "jump" is on screen at 5 s and maybe the fast part at 3 s.
        side.get_by_label("Search your media").fill("jump")
        side.get_by_role("button", name="Look inside the footage").click()
        side.get_by_text("2 moments inside the footage").wait_for()
        assert side.get_by_text("JUMP PAD").count() == 1
        snap("found")
        if host.video:
            side.get_by_role("button", name="Play", exact=True).first.click()
            until("(v=>v&&v.currentTime>=5&&v.currentTime<7.1)(document.querySelector('aside video'))")
            until("(v=>v.paused&&Math.abs(v.currentTime-7)<.3)(document.querySelector('aside video'))")
            snap("playing")
        side.get_by_role("button", name="Add to video").first.click()
        until("c.state.clips.length===2")
        clip = frame.evaluate("c.state.clips.find(x=>x.mediaId==='run')")
        assert (clip["in"], clip["out"]) == (5, 7), clip
        side.get_by_label("Back to your media").click()
        side.get_by_role("button", name="Show all").click()

        # Originals in the preview: only where it plays from changes; nothing is edited by it.
        if host.video:
            frame.wait_for_function("c.state.saveState==='Saved'&&!c.inflight")
            page.wait_for_timeout(1500)
            count = host.calls.count("imk_project_save")
            box = side.get_by_role("checkbox")
            box.click()
            until("c.md('run').url.endsWith('?original')")
            frame.evaluate("()=>IMK.projects.refresh(true)")
            page.wait_for_timeout(1500)
            assert frame.evaluate("c.md('run').url").endswith("?original"), "a refresh keeps the choice"
            box.click()
            until("c.md('run').url.endsWith('?copy')")
            page.wait_for_timeout(1500)
            assert host.calls.count("imk_project_save") == count

    side.get_by_role("button", name=re.compile("^Gameplay")).click()
    side.get_by_role("button", name="Remove folder").click()
    side.get_by_role("button", name=re.compile("^Gameplay")).wait_for(state="detached")
    assert len(tiles()) == 5 and "folder" not in stored("p3")
    page.close()

    # Without the library's backend the media is the plain list it always was.
    host.refuse = True
    page, frame = panel(browser, host)
    page.wait_for_timeout(300)
    assert len(tiles()) == 5 and frame.locator("aside").first.get_by_label("Search your media").count() == 0
    browser.close()
assert not errors, errors
print("PASS library: folders, stars, tags, filter, used, duplicates, rename, a moved file found by content and by hand, a found moment " + ("plays and " if host.video else "") + "lands on the timeline, originals switch, plain list without the backend")
