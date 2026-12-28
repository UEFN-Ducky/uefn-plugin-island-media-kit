"""The timeline in the real panel (hidden Edge, a small made-up host), worked with mouse and keyboard.

Run: py -3 tests/ui/timeline.browser.py [folder for screenshots, or -] [checks to run]
IMK_SLOW=15 runs the page that many times slower, as on a busy PC.
"""
import base64
import json
import math
import mimetypes
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend import effects  # noqa: E402,F401  (registers what an adjustment clip carries)
from backend.edit import anim, timeline as tl  # noqa: E402
from backend.edit.ops import resolve  # noqa: E402

SITE = "http://kit.test"
# Ducky's shared kit as every panel gets it: a script that puts its style sheet in front of the panel's own.
KIT = {"ducky.css": Path(__file__).with_name("ducky-kit.css").read_text(encoding="utf-8"),
       "ducky.js": "(()=>{const l=document.createElement('link');l.rel='stylesheet';l.href=document.currentScript.src.replace('.js','.css');document.head.appendChild(l)})()"}
SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] != "-" else None


def png(w=32, h=18):
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xffffffff)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress((b"\0" + b"\x40\x80\xc0" * w) * h)) + chunk(b"IEND", b"")


CLIP = dict(speed=1, volume=1, muted=False, fadeIn=0, fadeOut=0, opacity=1, scale=1, x=0, y=0, rot=0, flip=False, fit="contain", exp=1, con=1, sat=1,
            temp=0, blend="source-over", effect="none", trans="none", transDur=.5, transOut="none", transOutDur=.5)


def clip(ident, media, track, start, length=3):
    return dict(CLIP, id=ident, mediaId=media, track=track, start=start, **{"in": 0, "out": length})


def lane(ident, **more):
    return dict(dict(id=ident, hide=False, mute=False, lock=False), **more)


SEQ = dict(id="s1", name="Trailer 1", markers=[], inPt=None, outPt=None, vMode="trailer", target=24, ga={}, aspect="16:9",
           clips=[clip("a", "m0", "V1", 0), clip("b", "m1", "V1", 3), clip("c", "m0", "V1", 6), clip("s1", "au", "A1", 0), clip("s2", "au", "A1", 6), clip("t", "m1", "A2", 6)],
           lanes=[lane("V1", main=True), lane("A1"), lane("A2")])
PROJECT = dict(id="p1", name="Test island", revision=4, vCur="A", policy={}, variants={}, thumbs=dict(vCur="A"),
               video=dict(seqCur="s1", seqs=[SEQ], media=[dict(id="m%d" % i, name="Pic %d" % i, kind="image", asset_ref="a%d" % i, mime="image/png", w=32, h=18, duration=5, hue=48) for i in range(2)]
                          + [dict(id="au", name="Song", kind="audio", asset_ref="a0", mime="audio/wav", duration=20, hue=48)]))
LINKS = {"a%d" % i: dict(url=SITE + "/media/a%d.png" % i, mime="image/png", size=len(png())) for i in range(2)}
PARENT = """<iframe id=p sandbox="allow-scripts" style="width:1500px;height:950px;border:0" src="/plugin-ui/island-media-kit/ui/index.html"></iframe><script>
const P=%s,L=%s;window.kept={};addEventListener('message',e=>{const m=e.data;if(!m?.method)return;const say=result=>e.source.postMessage({channel:'uefn-plugin-ui',id:m.id,ok:true,result},'*');
 if(m.method==='data.put'){kept[m.params.key]=m.params.value;return say({ok:true})}if(m.method==='data.get')return say({ok:true,value:kept[m.params.key]??null});
 if(m.method!=='plugin.call')return say(m.method==='theme.get'?{vars:{}}:{ok:true});const {method,params}=m.params;
 if(method==='imk_project_list')return say({ok:true,items:[{id:P.id,name:P.name,updated:1,revision:4,summary:{}}]});
 if(method==='imk_edit_ops')return pyOps(params,P).then(say);if(method==='imk_edit_resolved')return pyResolved(params,P).then(say);
 if(method==='imk_project_open')return pyProject(P).then(item=>say({ok:true,item,links:L,missing:[],later:[],ingest:{}}));
 if(method==='imk_project_get')return pyProject(P).then(item=>say({ok:true,item}));
 say({ok:true,items:[],item:{...P,revision:5},links:{},missing:[],thumbs:{},revision:5})});</script>""" % (json.dumps(PROJECT), json.dumps(LINKS))
FIND = """() => { const r=document.getElementById('imk-root'),k=Object.keys(r).find(k=>k.startsWith('__reactContainer$'));
 let f=r[k].stateNode.current; while(f&&!(f.stateNode&&f.stateNode.renderVals))f=f.child; window.c=f.stateNode;
 window.saved=[];DB.put=async p=>{saved.push(JSON.parse(JSON.stringify(p)));await pySave(saved[saved.length-1])} }"""


class Backend:
    """What was saved, and imk_edit_ops with the real edit model behind it."""
    def __init__(self):
        self.project, self.calls = None, []

    def current(self, opened):
        """The project of the page (other tests put their own in PARENT) until something was saved."""
        if self.project is None:
            video = opened["video"]
            self.project = dict(opened, video=tl.load_sequence(video, video["seqs"], video["seqs"][0]))
        return self.project

    def save(self, record):
        links = {m["id"]: m for m in self.project["video"]["media"]}
        video = record["video"]
        video["media"] = [dict(m, asset_ref=links.get(m["id"], {}).get("asset_ref", m.get("asset_ref"))) for m in video["media"]]
        self.project = dict(self.project, video=video, revision=self.project["revision"] + 1)

    def resolved(self, p, opened):
        """What the preview plays (ui/nested.js); a wrong answer here takes the whole panel down."""
        try:
            return dict(ok=True, item=resolve.resolved(self.current(opened)["video"], p["sequence_id"]))
        except ValueError as exc:
            return dict(ok=False, code="invalid_edit", error=str(exc))

    def ops(self, p, opened):
        self.current(opened)
        if p["expected_revision"] != self.project["revision"]:
            return dict(ok=False, code="revision_conflict", error="The project changed.", revision=self.project["revision"])
        self.calls.append(p["action"])
        try:
            done = tl.reduce(self.project["video"], p["action"], p["payload"], p["context"])
        except ValueError as exc:
            return dict(ok=False, code="invalid_edit", error=str(exc))
        video = done["state"]
        video["seqs"] = tl.sequence_list(video)
        self.project = dict(self.project, video=video, revision=self.project["revision"] + 1)
        return dict(ok=True, item=self.project, revision=self.project["revision"], selection=done["selection"], **done["uiEffects"])
THEME = ":root{--bg:#14161a;--bg-panel:#1b1e24;--bg-hover:#262a32;--border:#363b46;--border-light:#444b58;--border-subtle:#2a2e37;--fg:#e8eaf0;--fg-dim:#aab0bd;--fg-inverse:#fff;--muted:#7d8492;--accent:#3d8bfd;--red:#e5534b;--green:#3fb950;--blue:#58a6ff;--blue-dim:#1f3a5f;--purple:#a371f7;--purple-dim:#3c2a63;--amber:#e3a008;--yellow:#e8c547;--input-bg:#101216;--card:#262a32;--btn-bg:#262a32}body{background:var(--bg);color:var(--fg);font-family:sans-serif}"


def serve(route):
    path = route.request.url[len(SITE):].split("?")[0]
    cors = {"Access-Control-Allow-Origin": "*"}
    if path == "/":
        return route.fulfill(body=PARENT, content_type="text/html")
    if path.startswith("/media/"):
        return route.fulfill(body=png(), content_type="image/png", headers=cors)
    if path.startswith("/plugin-ui/_kit/") and Path(path).name in KIT:
        return route.fulfill(body=KIT[Path(path).name], content_type="text/css" if path.endswith(".css") else "text/javascript", headers=cors)
    file = ROOT / path.split("/plugin-ui/island-media-kit/")[-1]
    if "/plugin-ui/island-media-kit/" in path and file.is_file():
        return route.fulfill(body=file.read_bytes(), content_type=mimetypes.guess_type(file.name)[0] or "text/javascript", headers=cors)
    route.fulfill(status=200, body="", content_type="text/javascript")


class Panel:
    def __init__(self, browser):
        self.page = browser.new_page(viewport=dict(width=1500, height=950))
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.route("**/*", serve)
        self.server = Backend()
        self.page.expose_function("pySave", self.server.save)
        self.page.expose_function("pyOps", self.server.ops)
        self.page.expose_function("pyResolved", self.server.resolved)
        self.page.expose_function("pyProject", self.server.current)
        self.page.goto(SITE + "/")
        self.f = self.page.frames[1]
        self.f.wait_for_function("document.body.innerText.includes('Test island')")
        self.f.add_style_tag(content=THEME)
        self.f.evaluate(FIND)
        self.f.evaluate("()=>{c.openProject(c.state.projects[0])}")
        self.f.wait_for_function("c.state.pid==='p1'&&!c.state.projectLoading")
        self.f.evaluate("()=>new Promise(r=>c.setState({tab:'video',tlH:420,snap:false},r))")
        self.page.wait_for_timeout(300)
        if os.environ.get("IMK_SLOW"):
            self.page.context.new_cdp_session(self.page).send("Emulation.setCPUThrottlingRate", dict(rate=float(os.environ["IMK_SLOW"])))
        # On a busy PC React draws later than the next line here runs: everything is read, pressed and dragged after that.
        raw, press = self.f.evaluate, self.page.keyboard.press
        self.drawn = lambda: raw("()=>new Promise(r=>c.setState({},r))")

        def after(action):
            def run(*args, **more):
                self.drawn()
                return action(*args, **more)
            return run
        self.f.evaluate, self.page.keyboard.press = after(raw), after(press)

    def js(self, code):
        return self.f.evaluate(code)

    def lanes(self):
        return self.js("c.state.lanes")

    def lane(self, ident):
        return next(q for q in self.lanes() if q["id"] == ident)

    def anim(self, ident="a"):
        return self.f.evaluate("i=>c.state.clips.find(q=>q.id===i).anim||[]", ident)

    def starts(self):
        return self.js("Object.fromEntries(c.state.clips.map(q=>[q.id,Math.round(q.start*1000)/1000]))")

    def head(self, ident):
        return self.f.locator('[data-head="%s"]' % ident)

    def switch(self, ident, key):
        self.head(ident).locator('[data-switch="%s"]' % key).click()

    def drag(self, start, dx, dy, steps=6):
        self.drawn()
        self.page.mouse.move(*start)
        self.page.mouse.down()
        self.page.mouse.move(start[0] + dx, start[1] + dy, steps=steps)
        self.page.mouse.up()

    def middle(self, locator):
        self.drawn()
        b = locator.bounding_box()
        return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2

    def select(self, *ids):
        self.f.evaluate("ids=>new Promise(r=>c.setState({sel:ids,toast:null},r))", list(ids))

    def seek(self, t):
        self.f.evaluate("t=>new Promise(r=>{c.seek(t);c.setState({},()=>requestAnimationFrame(()=>requestAnimationFrame(r)))})", t)

    def undo(self):
        self.js("()=>c.undo()")

    def saved_lane(self, ident):
        """The track as the panel sent it to be stored."""
        self.js("async()=>{await c.save(true)}")
        return next(q for q in self.js("saved[saved.length-1].video.seqs[0].lanes") if q["id"] == ident)

    def shot(self, name):
        if SHOTS:
            SHOTS.mkdir(parents=True, exist_ok=True)
            self.page.screenshot(path=str(SHOTS / (name + ".png")))


def track_headers(p):
    before = p.lanes()
    assert p.saved_lane("A1") == before[1] == lane("A1"), "opening a project adds nothing to its tracks"
    assert p.head("A1").inner_text().split("\n")[0] == "Track 2" and p.head("V1").inner_text().startswith("Main")

    # Every switch saves and undoes; off again leaves nothing behind for the new ones.
    for key in ("hide", "mute", "solo", "lock", "sync"):
        p.switch("A1", key)
        assert p.lane("A1")[key] is True and p.saved_lane("A1")[key] is True, key
        p.undo()
        assert p.lanes() == before, key
        p.switch("A1", key)
        p.switch("A1", key)
        assert p.lanes() == before, key

    # Double click renames Track 2 to Music. Escape keeps the old name, an empty name brings the number back.
    def rename(text, key):
        p.head("A1").locator("[data-name]").dblclick()
        field = p.f.get_by_label("Track name")
        field.fill(text)
        field.press(key)
        assert p.f.get_by_label("Track name").count() == 0
    rename("Music", "Enter")
    assert p.saved_lane("A1")["name"] == "Music" and p.head("A1").inner_text().startswith("Music")
    rename("Nope", "Escape")
    assert p.lane("A1")["name"] == "Music"
    rename("", "Enter")
    assert p.lanes() == before
    p.undo()
    assert p.lane("A1")["name"] == "Music"
    p.undo()
    assert p.lanes() == before

    # Colour.
    p.head("A1").get_by_label("Track colour").click()
    p.head("A1").get_by_label("Green").click()
    assert p.saved_lane("A1")["color"] == "var(--green)"
    p.undo()
    assert p.lanes() == before

    # Height: the bottom edge, double click for automatic. Header and track stay the same height.
    edge = p.head("A1").locator("[data-size]")
    p.drag(p.middle(edge), 0, 50)
    assert p.lane("A1")["height"] == 88, p.lane("A1")
    assert p.f.locator('[data-track="A1"]').bounding_box()["y"] == p.head("A1").bounding_box()["y"] - 3
    edge.dblclick()
    assert p.lanes() == before
    p.undo()
    p.undo()
    assert p.lanes() == before

    # Order: drag a header over another one.
    x, y = p.middle(p.head("A2").locator("[data-name]"))
    p.drag((x, y), 0, p.head("V1").bounding_box()["y"] - y)
    assert [q["id"] for q in p.lanes()] == ["A2", "V1", "A1"]
    p.undo()
    assert p.lanes() == before


def solo_is_for_listening(p):
    level = "(track,t)=>IMKExt.level(c.state.clips.find(q=>q.track===track),0,.8,c)"
    p.switch("A1", "solo")
    assert p.f.evaluate("()=>[(%s)('A1'),(%s)('V1')]" % (level, level)) == [.8, 0]
    assert not any(q["mute"] for q in p.lanes()), "solo mutes nothing in the stored video"
    assert p.f.evaluate("()=>{c.state.recording=true;const v=(%s)('V1');c.state.recording=false;return v}" % level) == .8
    p.undo()


def locked_tracks_refuse(p):
    p.switch("V1", "lock")
    clips = p.js("JSON.stringify(c.state.clips)")
    tries = {
        "delete": "()=>c.del(false)", "ripple delete": "()=>c.del(true)",
        "duplicate": "()=>c.dup()", "split": "()=>c.splitAt(['a'],1)", "inspector": "()=>c.setClip('a',{scale:2})",
        "effect": "()=>c.applyEffect('vhs')", "drop": "()=>c.placeMedia(c.md('m0'),'V1',20)",
        "add to the end": "()=>c.appendMedia(c.md('m0'))", "remove media": "()=>c.edit(st=>({clips:st.clips.filter(q=>q.mediaId!=='m0')}))",
    }
    for what, code in tries.items():
        p.select("a")
        p.js(code)
        p.page.wait_for_timeout(20)
        assert p.js("JSON.stringify(c.state.clips)") == clips, what + " changed a locked track"
        assert p.js("c.state.toast") == "This track is locked", what
    box = p.f.locator('[data-clip="a"]').bounding_box()
    p.drag((box["x"] + 40, box["y"] + 30), 90, 0)
    p.drag((box["x"] + box["width"] - 3, box["y"] + 30), -30, 0)
    assert p.js("JSON.stringify(c.state.clips)") == clips, "the mouse changed a locked track"

    # A title never lands on a locked track that happens to be free.
    p.js("()=>c.setState(st=>({lanes:[{id:'T',hide:false,mute:false,lock:true},...st.lanes]}))")
    p.js("()=>c.addText({text:'Hi'},null,1)")
    assert p.js("c.state.clips.find(q=>q.kind==='text').track") not in ("T", "V1")

    # Agents work on what was saved and are refused as well.
    p.js("()=>c.save(true)")
    video = tl.normalize_video(p.js("saved[saved.length-1].video"))
    for action, payload in (("delete", dict(clip_ids=["a"])), ("clip_patch", dict(clip_id="a", patch=dict(scale=2))), ("move", dict(clip_ids=["a"], delta=1)),
                            ("split", dict(clip_ids=["a"], time=1)), ("trim_right", dict(clip_id="a", delta=-1)), ("place_media", dict(media_id="m0", track="V1"))):
        try:
            tl.reduce(video, action, payload, {})
        except ValueError as exc:
            assert "locked" in str(exc), (action, exc)
        else:
            raise AssertionError("an agent could " + action + " on a locked track")


def sync_follows_ripples(p):
    start = p.starts()
    p.select("b")
    p.js("()=>c.del(true)")
    assert p.starts() == {k: v for k, v in dict(start, c=3).items() if k != "b"}, "other tracks stay without sync"
    p.undo()
    p.switch("A1", "sync")
    p.switch("A2", "sync")
    p.switch("A2", "lock")
    p.select("b")
    p.js("()=>c.del(true)")
    assert p.starts() == dict(a=0, c=3, s1=0, s2=3, t=6), "in sync moves along, locked stays: %s" % p.starts()


def scrolls_together(p):
    p.js("()=>new Promise(r=>c.setState({tlH:200},r))")
    p.page.mouse.move(*p.middle(p.head("A1")))
    p.page.mouse.wheel(0, 60)
    p.page.wait_for_timeout(250)
    assert p.js("c.tlRef.current.scrollTop") > 0
    for ident in ("V1", "A1", "A2"):
        assert abs(p.f.locator('[data-track="%s"]' % ident).bounding_box()["y"] + 3 - p.head(ident).bounding_box()["y"]) < 1, ident


def exported(keys, prop, t):
    """What FFmpeg gets for this moment: the export's own expression, worked out in Python."""
    text = anim.expression(anim.normalize(keys), prop, "T").replace("if(", "_if(").replace("lt(", "_lt(")
    return eval(text, {"_if": lambda a, b, c: b if a else c, "_lt": lambda a, b: a < b, "pow": math.pow, "T": t})


def drawn_is_exported(p, prop, length=3):
    """The curve line on screen against the export, every 24th of a second."""
    keys = p.anim()
    pps, clip_left = p.js("c.state.pps"), 0
    lo_hi = p.js("""()=>{const d=document.querySelector('[data-curve]').getAttribute('d'),t=document.querySelectorAll('[data-dot]');
      return {d,dots:[...t].map(e=>[e.dataset.dot,parseFloat(e.style.top)])}}""")
    points = [tuple(map(float, q.split(" "))) for q in lo_hi["d"][1:].split("L")]
    rows = {round(k["t"], 4): k[prop] for k in keys if prop in k}
    ends = [(y, rows[round(float(i.split("@")[1]), 4)]) for i, y in lo_hi["dots"]]
    (y0, v0), (y1, v1) = min(ends, key=lambda q: q[1]), max(ends, key=lambda q: q[1])
    for x, y in points:
        value = v0 + (y - y0) / (y1 - y0) * (v1 - v0)
        assert abs(value - exported(keys, prop, x / pps - clip_left)) < abs(v1 - v0) * .003, (prop, x / pps, value, exported(keys, prop, x / pps))


def keyframes(p):
    box = p.f.locator('[data-clip="a"]').bounding_box()
    p.page.mouse.click(box["x"] + 60, box["y"] + 50)
    p.page.keyboard.press("Shift+K")
    p.f.locator("[data-kf-lane]").wait_for()
    row = lambda prop: p.f.locator('[data-kf-row="%s"]' % prop)  # noqa: E731
    seek = lambda t: p.js("()=>new Promise(r=>{c.seek(%s);c.setState({},r)})" % t)  # noqa: E731

    def typed(prop, text):
        field = row(prop).locator("input")
        field.click()
        field.fill(text)
        field.press("Enter")

    # Scale 100 to 120 with a soft start.
    seek(0)
    row("scale").locator("[data-kf=add]").click()
    assert p.anim() == [dict(t=0, scale=1)]
    seek(2)
    typed("scale", "120")
    assert p.anim() == [dict(t=0, scale=1), dict(t=2, scale=1.2)]
    p.f.get_by_role("button", name="In", exact=True).last.click()
    assert p.anim() == [dict(t=0, scale=1), dict(t=2, scale=1.2, ease="in")]
    drawn_is_exported(p, "scale")
    p.shot("keyframes_scale")
    typed("opacity", "900")
    assert p.anim()[-1]["opacity"] == 1, "a value past the end is held at the end"
    p.undo()

    # Previous and next, and the diamond takes a key away again.
    row("scale").locator("[data-kf=prev]").click()
    assert p.js("c.state.t") == 0
    row("scale").locator("[data-kf=next]").click()
    assert p.js("c.state.t") == 2 and row("scale").locator("[data-kf=add]").inner_text() == "\u25c6"
    row("scale").locator("[data-kf=add]").click()
    assert p.anim() == [dict(t=0, scale=1)]
    p.undo()

    # Move by mouse: one undo step, onto whole frames.
    pps, two = p.js("c.state.pps"), [dict(t=0, scale=1), dict(t=2, scale=1.2, ease="in")]
    key = lambda name: p.f.locator('[data-key="%s"]' % name)  # noqa: E731
    p.drag(p.middle(key("scale@2.0000")), -pps, 0)
    assert p.anim() == [dict(t=0, scale=1), dict(t=1, scale=1.2, ease="in")], p.anim()
    p.undo()
    assert p.anim() == two
    p.drag(p.middle(key("scale@2.0000")), 40 * pps, 0)
    assert p.anim()[-1]["t"] == 3, "a key stays inside its clip"
    p.undo()

    # In the curve a key also changes its value.
    p.drag(p.middle(p.f.locator('[data-dot="scale@2.0000"]')), 0, 20)
    assert p.anim()[-1]["t"] == 2 and 1.1 < p.anim()[-1]["scale"] < 1.2
    p.undo()
    assert p.anim() == two

    # Box pick, stretch with Alt, reverse, copy, paste, delete.
    lane = p.f.locator('[data-kf-keys="scale"]').bounding_box()
    box_pick = lambda: p.drag((lane["x"] + 2.8 * pps, lane["y"] + 20), -2.8 * pps - 8, -18)  # noqa: E731
    box_pick()
    assert sorted(p.js("c.state.kfSel.ids")) == ["scale@0.0000", "scale@2.0000"]
    p.page.keyboard.down("Alt")
    p.drag(p.middle(key("scale@2.0000")), -pps, 0)
    p.page.keyboard.up("Alt")
    assert [k["t"] for k in p.anim()] == [0, 1]
    p.undo()
    box_pick()
    p.f.get_by_role("button", name="Reverse").click()
    back = p.anim()
    assert [k["scale"] for k in back] == [1.2, 1] and back[1]["ease"] == "out"
    for t in (0, .4, 1, 1.7, 2):
        assert abs(anim.value(back, "scale", t) - anim.value(two, "scale", 2 - t)) < 1e-9
    p.undo()
    p.js("()=>c.setState({kfSel:{clip:'a',ids:['scale@0.0000']}})")
    p.page.keyboard.press("Control+c")
    seek(2.5)
    p.page.keyboard.press("Control+v")
    assert p.anim()[-1] == dict(t=2.5, scale=1)
    p.page.keyboard.press("Delete")
    assert p.anim() == two and p.js("c.state.clips.length") == 6, "Delete takes the picked key, not the clip"

    # A preset opens as keys, every value has its own diamonds, and each curve is what gets exported.
    p.select("a")
    p.js("()=>c.applyAnim('spinIn')")
    assert p.f.locator("[data-key]").count() == 6
    for prop in ("scale", "rot", "opacity"):
        row(prop).get_by_role("button", name=prop[:3].title()).first.click()
        drawn_is_exported(p, prop)

    # A curve of its own: the button starts from the ease it had, both handles bend it, one undo step each.
    p.f.evaluate("k=>c.setClip('a',{anim:k})", two)
    p.select("a")
    row("scale").get_by_role("button", name="Scale").click()
    p.js("()=>c.setState({kfSel:{clip:'a',ids:['scale@2.0000']}})")
    curve = p.f.get_by_role("button", name="Curve", exact=True)
    curve.click()
    assert p.anim()[1]["ease"] == "bezier(0.32,0,0.67,0)", p.anim()
    p.drag(p.middle(p.f.locator("[data-handle='0']")), .4 * pps, 0)
    p.drag(p.middle(p.f.locator("[data-handle='1']")), -.4 * pps, -90)
    bent = [float(v) for v in p.anim()[1]["ease"][7:-1].split(",")]
    assert abs(bent[0] - .52) < .02 and bent[1] == 0 and abs(bent[2] - .47) < .02 and bent[3] > 1, bent
    assert anim.normalize(p.anim()) == p.anim(), "stored the way the backend writes it"
    drawn_is_exported(p, "scale")
    p.shot("keyframes_bezier")
    p.f.locator('[data-kf-row="scale"]').wait_for()
    box_pick()
    p.f.get_by_role("button", name="Reverse").click()
    turned, was = p.anim(), None
    p.undo()
    was = p.anim()
    for t in (.1, .5, 1, 1.5, 1.9):
        assert abs(anim.value(turned, "scale", t) - anim.value(was, "scale", 2 - t)) < 1e-4, t
    p.undo()
    p.undo()
    assert p.anim()[1]["ease"] == "bezier(0.32,0,0.67,0)"

    # More than 32 keys are kept, drawn and exported; past the limit it says so and changes nothing.
    p.f.evaluate("()=>c.setClip('a',{anim:Array.from({length:60},(_,i)=>({t:Math.round(i*500)/10000,scale:1+i%2/5}))})")
    p.select("a")
    assert p.f.locator('[data-kf-keys="scale"] [data-key]').count() == 60
    drawn_is_exported(p, "scale")
    p.f.evaluate("()=>c.setClip('a',{anim:Array.from({length:500},(_,i)=>({t:Math.round(i*50)/10000,scale:1+i%2/5}))})")
    p.select("a")
    # Counted, not timed: how long a move takes depends on what else the PC does.
    ms, sums = p.js("""async()=>{const real=IMKAnim.value;let n=0;IMKAnim.value=(...a)=>{n++;return real(...a)};const t=performance.now();
      try{for(let i=0;i<20;i++)await new Promise(r=>c.setState({hoverT:i/10},r))}finally{IMKAnim.value=real}return[(performance.now()-t)/20,n/20]}""")
    print("     500 keys open: %d values and %.1f ms a move" % (sums, ms))
    assert 0 < sums < 1500, sums
    seek(2.9)
    p.js("()=>c.kfAdd('x')")
    assert len(p.anim()) == 500 and "500 keys" in p.js("c.state.toast")
    p.f.evaluate("()=>c.setClip('a',{anim:IMKAnim.preset('spinIn',3)})")

    # Locked: nothing moves. Titles have keys too, sound has none.
    saved = p.anim()
    p.switch("V1", "lock")
    p.drag(p.middle(key("scale@0.6000")), 30, 0)
    p.js("()=>c.kfSwitch('x')")
    assert p.anim() == saved and p.js("c.state.toast") == "This track is locked"
    p.switch("V1", "lock")
    p.select("s1")
    assert p.f.locator("[data-kf-lane]").count() == 0
    video = p.js("()=>{c.save(true);return saved[saved.length-1].video.seqs[0]}")
    assert next(q for q in video["clips"] if q["id"] == "a")["anim"] == anim.normalize(saved)


FILM = dict(id="f", name="Film", kind="video", w=64, h=36, duration=10)
TRIMS = dict(clips=[clip("p", "m0", "V1", 0), dict(clip("q", "f", "V1", 3), **{"in": 2, "out": 5}), dict(clip("r", "f", "V1", 6), **{"in": 1, "out": 7, "speed": 2}),
                    clip("u", "m1", "V1", 11), dict(clip("s1", "au", "A1", 1, 4), **{"in": 3, "out": 7}), clip("s2", "au", "A1", 9), clip("t", "m1", "A2", 9.5)],
             lanes=[lane("V1", main=True), lane("A1", sync=True), lane("A2")])


def with_film(p, more=""):
    """The trim timeline on screen, with a film that can really be seeked."""
    p.f.evaluate("([v,film])=>new Promise(r=>c.setState(st=>({clips:v.clips,lanes:v.lanes,media:[...st.media,film],pps:60,sel:[]}),r))", [TRIMS, dict(FILM, url=with_film.url)])
    p.page.wait_for_timeout(100)
    p.page.mouse.click(*p.middle(p.head("A2").locator("[data-name]")))


def same_clips(ours, theirs, what):
    """Equal clips; one that was just made may have any id."""
    known = {c["id"] for c in TRIMS["clips"]}
    tidy = lambda rows: sorted((c["track"], round(c["start"], 4), round(c["in"], 4), round(c["out"], 4), c["mediaId"], c["id"] if c["id"] in known else "new", str([sorted((k, v if isinstance(v, str) else round(float(v), 3)) for k, v in q.items()) for q in c.get("anim") or []])) for c in rows)  # noqa: E731
    assert tidy(ours) == tidy(theirs), (what, tidy(ours), tidy(theirs))


def trims_equal_the_agents(p):
    media = PROJECT["video"]["media"] + [FILM]
    keys = [dict(t=0, scale=1), dict(t=2, scale=2, ease="in"), dict(t=2.6, x=20)]
    state = dict(TRIMS, clips=[dict(c, anim=keys) if c["id"] == "q" else c for c in TRIMS["clips"]], media=media, markers=[], vMode="trailer")
    dice, refused, limited = random.Random(4), 0, 0
    jobs = [(op, c["id"], round(dice.uniform(-4, 4), 3), edge) for op in ("ripple", "roll", "slip", "slide") for c in TRIMS["clips"] for edge in (("in", "out") if op == "ripple" else ("out",)) for _ in range(4)]
    for op, ident, by, edge in jobs:
        ours = p.f.evaluate("([st,op,id,by,edge])=>{try{const r=IMKTrim.trim(st,op,id,by,edge);return{...r,clips:c.resolve(r.clips)}}catch(e){return{error:e.message}}}", [state, op, ident, by, edge])
        try:
            theirs = tl.reduce(state, op, dict(clip_id=ident, delta=by, edge=edge), {})
        except ValueError:
            assert "error" in ours, (op, ident, by, edge)
            refused += 1
            continue
        assert "error" not in ours, (op, ident, by, edge, ours)
        same_clips(ours["clips"], tl.resolve(theirs["state"]["clips"]), (op, ident, by, edge))
        assert abs(ours["applied"] - theirs["uiEffects"]["applied"]) < 1e-6
        assert ours["limited"] == bool(theirs["uiEffects"].get("limited")), (op, ident, by)
        limited += ours["limited"]
    assert refused and limited > 10, (refused, limited)
    for how in ("insert", "overwrite", "append"):
        for at in (0, 2, 4.5, 6, 9.25, 30):
            ours = p.f.evaluate("([st,how,at,base])=>c.resolve(IMKTrim.put(st,how,{...base,id:'zz',mediaId:'f',start:at,in:1,out:2.5,track:'V1'}).clips)", [state, how, at, CLIP])
            same_clips(ours, tl.resolve(tl.reduce(state, how, dict(media_id="f", at=at, track="V1", **{"in": 1, "out": 2.5}), {})["state"]["clips"]), (how, at))
    for at in (3.7, 4.9, 5.3, 7):
        ours = p.f.evaluate("([st,at])=>st.clips.flatMap(c=>c.track==='V1'&&at>c.start+.03&&at<c.start+(c.out-c.in)/c.speed-.03?IMKTrim.cut(c,at):[c])", [state, at])
        same_clips(ours, tl.reduce(state, "split", dict(clip_ids=[c["id"] for c in state["clips"] if c["track"] == "V1"], time=at), {})["state"]["clips"], ("split", at))
    print("     %d trims, 18 placements and 4 cuts equal the backend" % len(jobs))


def trim_tools(p):
    with_film(p)
    total = lambda: p.js("c.dur()")  # noqa: E731
    get = lambda ident: p.f.evaluate("i=>{const q=c.state.clips.find(q=>q.id===i);return[q.start,q.in,q.out].map(v=>Math.round(v*1000)/1000)}", ident)  # noqa: E731
    body = lambda ident, at=.5: (lambda b: (b["x"] + b["width"] * at, b["y"] + 34))(p.f.locator('[data-clip="%s"]' % ident).bounding_box())  # noqa: E731
    press = p.page.keyboard.press
    start = p.js("JSON.stringify(c.state.clips)")

    def back():
        p.undo()
        assert p.js("JSON.stringify(c.state.clips)") == start, "one gesture is one undo step"

    # Slip: the clip stays, the footage under it moves; its first and last picture are shown while dragging.
    press("y")
    x, y = body("q")
    p.page.mouse.move(x, y)
    p.page.mouse.down()
    p.page.mouse.move(x - 60, y, steps=5)
    p.page.wait_for_timeout(700)
    shown = p.f.evaluate("()=>[...document.querySelectorAll('video[data-cut]')].map(v=>[v.currentTime,+v.dataset.at,v.videoWidth])")
    assert len(shown) == 2 and all(abs(now - want) < .02 and wide == 64 for now, want, wide in shown), shown
    assert abs(shown[0][1] - 3) < .001 and abs(shown[1][1] - (6 - 1 / 30)) < .001, shown
    assert p.f.get_by_text("+30 frames").count() == 1
    p.shot("trim_slip")
    p.page.mouse.up()
    assert get("q") == [3, 3, 6] and p.f.locator("[data-cut-view]").count() == 0
    back()
    # It stops where the footage ends.
    p.drag(body("q"), 60 * 9, 0)
    assert get("q") == [3, 0, 3]
    back()

    # Roll: the cut moves, the length stays. Ripple: what follows moves, tracks in sync too. Slide: the neighbours give way.
    press("e")
    length = total()
    p.drag(body("q", .95), -60, 0)
    # r plays at double speed and has half a second before its in point: that is where the roll stops.
    assert get("q") == [3, 2, 4.5] and get("r") == [5.5, 0, 7], (get("q"), get("r"))
    assert total() == length
    back()
    press("r")
    p.drag(body("q", .95), -60, 0)
    assert get("q") == [3, 2, 4] and get("r")[0] == 5 and get("s2")[0] == 8 and get("t")[0] == 9.5
    back()
    p.drag(body("q", .05), 60, 0)
    assert get("q") == [3, 3, 5] and get("r")[0] == 5
    back()
    press("u")
    p.drag(body("q"), 30, 0)
    assert get("p") == [0, 0, 3.5] and get("q") == [3.5, 2, 5] and get("r") == [6.5, 2, 7], (get("p"), get("q"), get("r"))
    back()

    # The same with keys: a tool, then Alt and the arrows, one or ten frames.
    p.select("q")
    press("y")
    press("Alt+ArrowRight")
    assert get("q") == [3, 2.033, 5.033] and p.f.locator("[data-cut-view]").count() == 1
    back()
    p.select("q")
    p.js("()=>c.setState({trimEdge:'r'})")
    press("r")
    press("Alt+Shift+ArrowLeft")
    assert get("q") == [3, 2, 4.667] and get("r")[0] == 5.667
    back()
    p.select("q")
    press("e")
    press("Alt+ArrowLeft")
    assert get("q")[2] == 4.967 and get("r")[0] == 5.967 and total() == length
    back()
    p.select("q")
    press("u")
    press("Alt+ArrowLeft")
    assert get("q") == [2.967, 2, 5] and get("p")[2] == 2.967
    back()
    # Q and W bring an edge to the playhead.
    press("v")
    p.seek(4)
    press("q")
    assert get("q") == [3, 3, 5] and get("r")[0] == 5 and p.js("c.state.t") == 3, (get("q"), get("r"), p.js("[c.state.t,c.tNow,c.state.toast,c.state.tool]"))
    back()
    p.seek(4)
    press("w")
    assert get("q") == [3, 2, 3] and get("r")[0] == 4
    back()

    # What can't be done says why and changes nothing.
    press("y")
    p.drag(body("p"), 40, 0)
    assert "no other footage" in p.js("c.state.toast")
    p.switch("V1", "lock")
    p.drag(body("q"), 40, 0)
    assert p.js("JSON.stringify(c.state.clips)") == start and p.js("c.state.toast") == "This track is locked"


def split_keeps_the_animation(p):
    p.js("()=>c.applyAnim&&c.setClip('a',{anim:[{t:0,scale:1},{t:3,scale:2,ease:'in'}],link:'L'})")
    p.js("()=>c.setClip('s1',{link:'L'})")
    whole = p.anim()
    p.js("()=>c.splitAt(['a','s1'],1.2)")
    halves = sorted((q for q in p.js("c.state.clips") if q["mediaId"] == "m0" and q["start"] < 3), key=lambda q: q["start"])
    assert [round(q["start"], 3) for q in halves] == [0, 1.2]
    for t in (0, .5, 1.1):
        assert abs(anim.value(halves[0]["anim"], "scale", t) - anim.value(whole, "scale", t)) < 1e-6
    for t in (0, .3, .9, 1.7):
        assert abs(anim.value(halves[1]["anim"], "scale", t) - anim.value(whole, "scale", 1.2 + t)) < .006, t
    right = [q for q in p.js("c.state.clips") if round(q["start"], 3) == 1.2]
    assert len(right) == 2 and right[0]["link"] == right[1]["link"] != "L", "the right halves belong to each other"


def groups(p):
    click = lambda ident, *held: p.f.locator('[data-clip="%s"]' % ident).click(position=dict(x=60, y=24), modifiers=list(held))  # noqa: E731
    sel = lambda: sorted(p.js("c.state.sel"))  # noqa: E731
    click("b")
    click("s2", "Shift")
    settle = lambda: p.f.wait_for_function("!c.opsRun")  # noqa: E731
    steps = p.js("c.hist().list.length")
    p.page.keyboard.press("Control+g")
    settle()
    assert p.server.calls == ["group"] and sel() == ["b", "s2"]
    last = p.js("c.hist().list.map(e=>[e.source,e.label])")
    assert len(last) == steps + 1 and last[-1][0] == "you", "a person's own edit is one step, not the AI's: %s" % last
    click("a")
    assert sel() == ["a"]
    click("b")
    assert sel() == ["b", "s2"], "one click picks the group"
    before, pps = p.starts(), p.js("c.state.pps")
    p.js("()=>c.setState(st=>({clips:st.clips.filter(q=>q.id!=='c')}))")
    b = p.f.locator('[data-clip="b"]').bounding_box()
    p.drag((b["x"] + 60, b["y"] + 40), pps, 0)
    assert p.starts()["b"] == before["b"] + 1 and p.starts()["s2"] == before["s2"] + 1
    p.undo()
    assert p.starts()["b"] == before["b"] and p.starts()["s2"] == before["s2"], "both go back with one undo"
    p.f.evaluate("()=>c.redo()")
    p.page.wait_for_timeout(50)
    click("b", "Alt")
    assert sel() == ["b"], "Alt picks one alone"
    # A box that touches one of them picks both; a copy is a group of its own.
    b = p.f.locator('[data-clip="b"]').bounding_box()
    p.drag((b["x"] + b["width"] + 60, b["y"] + 40), -100, -6)
    assert sel() == ["b", "s2"]
    p.page.keyboard.press("Control+d")
    ids = {q.get("group") for q in p.js("c.state.clips.filter(q=>q.group)")}
    assert len(ids) == 2
    click("b")
    p.page.keyboard.press("Control+Shift+g")
    settle()
    click("b")
    assert sel() == ["b"] and "group" not in p.js("c.state.clips.find(q=>q.id==='b')")


def linked_trims_equal_the_agents(p):
    """Picture and sound that belong together, some with an own edge, on tracks with neighbours and in sync."""
    def film(ident, track, start, a, b, **more):
        return dict(clip(ident, "f", track, start), **{"in": a, "out": b}, **more)
    base = [film("v1", "V1", 0, 1, 4, link="L1"), film("v2", "V1", 3, 2, 5, link="L2", group="G"), film("v3", "V1", 6, 1, 6), film("a1", "A1", 0, 1, 4, link="L1", kind="audio"),
            film("a2", "A1", 3, 2, 5, link="L2", kind="audio"), clip("m", "au", "A2", 7), clip("n", "m0", "A3", 3, 2), dict(clip("w", None, "A3", 6, 2), kind="seq", seqId="in", **{"in": .5, "out": 2.5}), dict(clip("t", "m1", "A3", 9, 2), group="G")]
    base[-2]["out"] = 2.5
    lanes = [lane("A3"), lane("V1", main=True), lane("A1"), lane("A2", sync=True)]
    media = PROJECT["video"]["media"] + [FILM]
    inner = dict(SEQ, id="in", name="Intro", clips=[clip("x", "m0", "V1", 0, 4)], lanes=[lane("V1", main=True)])
    dice, count = random.Random(7), 0
    for turn in range(60):
        clips = json.loads(json.dumps(base))
        if turn % 3 == 1:  # a sound that runs on under the next picture
            clips[4].update(start=3.5, **{"in": 2.5})
            clips[3]["out"] = 4.5
        if turn % 3 == 2:
            clips = [c for c in clips if c["id"] != "a1"]
        state = dict(clips=clips, lanes=[dict(q, lock=turn % 10 == 9 and q["id"] == "A1") for q in lanes], media=media, markers=[], vMode="trailer", seqs=[dict(SEQ, id="cur"), inner], seqCur="cur", aspect="16:9")
        for op in ("ripple", "roll", "slip", "slide"):
            ident, by, edge, alone = dice.choice([c["id"] for c in clips]), round(dice.uniform(-3, 3), 3), dice.choice(("in", "out")), dice.random() < .25
            ours = p.f.evaluate("([st,op,id,by,edge,alone])=>{try{const r=IMKTrim.trim(st,op,id,by,edge,alone);return{...r,clips:c.resolve(r.clips)}}catch(e){return{error:e.message}}}", [state, op, ident, by, edge, alone])
            what = (turn, op, ident, by, edge, alone)
            try:
                theirs = tl.reduce(state, op, dict(clip_id=ident, delta=by, edge=edge, alone=alone), {})
            except ValueError as exc:
                assert "error" in ours, (what, str(exc), ours)
                continue
            assert "error" not in ours, (what, ours)
            rows = lambda cs: sorted((c["id"], c["track"], *(round(c[k], 4) for k in ("start", "in", "out"))) for c in cs)  # noqa: E731
            assert rows(ours["clips"]) == rows(tl.resolve(theirs["state"]["clips"])), (what, rows(ours["clips"]), rows(theirs["state"]["clips"]))
            count += 1
        # Delete with ripple, and a cut: also the partners.
        ids = tl.together(state, [dice.choice([c["id"] for c in clips])])
        if not any(q["lock"] for q in state["lanes"]):
            ours = p.f.evaluate("([st,ids])=>c.resolve(c.closeUp(st.clips.filter(q=>!ids.includes(q.id)),st.lanes,st.clips.filter(q=>ids.includes(q.id))))", [state, ids])
            assert rows(ours) == rows(tl.reduce(state, "delete", dict(clip_ids=ids, ripple=True), {})["state"]["clips"]), (turn, "delete", ids)
    assert count > 150, count
    print("     %d linked trims and the ripple deletes equal the backend" % count)


def together_from_the_timeline(p):
    with_film(p)
    settle = lambda: p.f.wait_for_function("!c.opsRun")  # noqa: E731
    get = lambda ident: p.f.evaluate("i=>{const q=c.state.clips.find(q=>q.id===i);return q&&[q.start,q.in,q.out].map(v=>Math.round(v*1000)/1000)}", ident)  # noqa: E731
    part = lambda ident, at=.5: (lambda b: (b["x"] + b["width"] * at, b["y"] + b["height"] * .8))(p.f.locator('[data-clip="%s"]' % ident).bounding_box())  # noqa: E731
    menu = lambda name: p.f.get_by_role("menuitem", name=name).click()  # noqa: E731

    # Detach the sound from the clip's menu: a linked clip of its own, trimmed together, or alone with Alt.
    p.page.mouse.click(*part("q"), button="right")
    p.page.wait_for_timeout(300)
    p.shot("clip_menu")
    menu("Detach the sound")
    settle()
    sound = p.js("c.state.clips.find(q=>q.kind==='audio').id")
    assert get(sound) == get("q") == [3, 2, 5] and p.js("c.state.clips.find(q=>q.id==='q').muted")
    p.drag(part("q", .985), -60, 0)
    assert get("q") == get(sound) == [3, 2, 4], (get("q"), get(sound))
    p.undo()
    p.page.keyboard.down("Alt")
    p.drag(part("q", .985), -60, 0)
    p.page.keyboard.up("Alt")
    assert get("q") == [3, 2, 4] and get(sound) == [3, 2, 5], "Alt trims the picture alone"
    p.undo()
    p.drag(part("q"), 0, 0)
    assert sorted(p.js("c.state.sel")) == sorted(["q", sound])
    p.page.keyboard.press("y")
    p.drag(part("q"), -60, 0)
    assert get("q") == get(sound) == [3, 3, 6]
    p.undo()
    p.page.keyboard.press("v")
    p.js("()=>c.splitAt(['q'],4)")
    assert len([1 for q in p.js("c.state.clips") if round(q["start"], 3) == 4]) == 2, "a cut goes through both"
    p.undo()
    assert get("q") == [3, 2, 5]

    # A nested video: named, opened with a double click, and back to the same moment.
    p.select("q", sound)
    p.seek(4)
    p.page.keyboard.press("Alt+n")
    settle()
    made = p.js("c.state.clips.find(q=>q.kind==='seq')")
    assert (made["start"], made["out"]) == (3, 3) and get("q") is None and p.js("c.state.seqs.length") == 2
    box = p.f.locator('[data-clip="%s"]' % made["id"])
    assert "Nested video 1" in box.inner_text()
    p.js("()=>c.setState({clips:[...c.state.clips,{...c.state.clips[0],id:'adj',kind:'adjust',mediaId:null,track:'A2',start:0,in:0,out:4}]})")
    p.shot("nested_and_adjustment")
    p.js("()=>c.setState({clips:c.state.clips.filter(q=>q.id!=='adj')})")
    box.dblclick(position=dict(x=80, y=50))
    assert p.js("c.state.seqCur") == made["seqId"] and get("q") == [0, 2, 5] and get(sound) == [0, 2, 5]
    back = p.f.locator("[data-nest-back]")
    assert "Trailer 1" in back.inner_text()
    back.click()
    p.f.wait_for_function("c.state.seqCur==='s1'&&Math.abs(c.state.t-4)<.01")
    assert back.count() == 0

    # The nested video a second time, dropped from the list of videos; into itself is refused in words.
    count = len(p.js("c.state.clips"))
    p.f.get_by_title("Put another video of this project into this one").click()
    p.f.get_by_role("menuitem", name="Nested video 1").drag_to(p.f.locator('[data-track="A2"] [data-lane]'), target_position=dict(x=120, y=20))
    p.f.wait_for_function("c.state.clips.length===%d&&!c.opsRun" % (count + 1))
    again = [q for q in p.js("c.state.clips") if q.get("kind") == "seq" and q["id"] != made["id"]][0]
    assert again["track"] == "A2" and abs(again["start"] - 120 / p.js("c.state.pps")) < .05, (again["track"], again["start"], p.js("c.state.pps"))
    p.js("()=>c.switchSeq(%s)" % json.dumps(made["seqId"]))
    p.js("()=>c.dropVideo('s1','V1',0)")
    settle()
    assert "inside it already" in p.js("c.state.toast"), p.js("c.state.toast")
    p.js("()=>c.switchSeq('s1')")

    # An adjustment clip lies above what was picked. It has no keyframes and is not drawn as a picture.
    p.select("r")
    p.page.keyboard.press("Alt+a")
    settle()
    adj = p.js("c.state.clips.find(q=>q.kind==='adjust')")
    order = [q["id"] for q in p.lanes()]
    assert (adj["start"], adj["out"]) == (6, 3) and order.index(adj["track"]) < order.index("V1")
    p.undo()
    assert p.js("c.state.clips.some(q=>q.kind==='adjust')") is False

    # A named track stays when its last clip goes; a plain one goes too.
    p.js("()=>c.setLane('A2',{name:'Logos'})")
    p.f.evaluate("()=>new Promise(r=>c.setState(st=>({sel:st.clips.filter(q=>q.track==='A2'||q.track==='A1').map(q=>q.id)}),r))")
    p.js("()=>c.del(false)")
    p.page.wait_for_timeout(60)
    assert "A2" in [q["id"] for q in p.lanes()] and "A1" not in [q["id"] for q in p.lanes()]


def source_view(p):
    with_film(p)
    press = p.page.keyboard.press
    p.seek(4)
    press("f")
    p.f.wait_for_function("c.srcRef.current&&c.srcRef.current.readyState>1&&Math.abs(c.srcRef.current.currentTime-3)<.02")  # q plays 2 s in at 3 s
    now = lambda: p.js("c.srcRef.current.currentTime")  # noqa: E731
    settle = "!c.srcRef.current.seeking"
    press("ArrowRight")
    p.f.wait_for_function(settle)
    assert abs(now() - 3 - 1 / 30) < .01 and p.js("c.state.t") == 4, "the arrows move the source, not the video"
    bar = p.f.locator("[data-source-bar]").bounding_box()
    p.page.mouse.click(bar["x"] + bar["width"] * .2, bar["y"] + 8)
    p.f.wait_for_function(settle)
    press("i")
    p.page.mouse.click(bar["x"] + bar["width"] * .35, bar["y"] + 8)
    p.f.wait_for_function(settle)
    press("o")
    view = p.js("c.state.srcView")
    assert abs(view["in"] - 2) < .02 and abs(view["out"] - 3.5) < .02 and p.js("c.state.inPt") is None, view
    p.shot("source_view")
    before, length = p.starts(), p.js("c.dur()")
    press(",")
    got = p.js("c.state.clips.find(q=>q.id===c.state.sel[0])")
    assert got["start"] == 4 and abs(got["in"] - 2) < .02 and got["mediaId"] == "f"
    assert abs(p.js("c.dur()") - length - 1.5) < .02 and abs(p.starts()["r"] - before["r"] - 1.5) < .02 and p.starts()["t"] == before["t"]
    p.undo()
    assert p.starts() == before
    p.seek(4)
    press(".")
    assert p.js("c.dur()") == length and p.starts()["r"] == before["r"]
    p.undo()
    press("p")
    assert abs(p.js("c.dur()") - length - 1.5) < .02
    p.undo()
    press("Escape")
    p.page.wait_for_timeout(250)
    assert p.f.locator("[data-source]").count() == 0
    p.seek(4)
    press("f")
    assert abs(p.js("c.state.srcView.in") - 2) < .02, "in and out stay with the footage"


def shuttle(p):
    press, t = p.page.keyboard.press, lambda: p.js("c.state.t")
    p.page.mouse.click(*p.middle(p.head("A2").locator("[data-name]")))
    press("l")
    assert p.js("c.state.playing")
    press("l")
    press("l")
    assert p.js("[c.state.shut,c.state.playing]") == [4, False] and p.f.locator("[data-shuttle]").inner_text().endswith("4\u00d7")
    a, clock = t(), p.js("performance.now()")
    p.page.wait_for_timeout(500)
    speed = (t() - a) / (p.js("performance.now()") - clock) * 1000
    assert 1.5 < speed < 5, speed  # four times, less when the PC can't draw ten pictures a second
    press("k")
    still = t()
    p.page.wait_for_timeout(120)
    assert t() == still and p.f.locator("[data-shuttle]").count() == 0
    press("j")
    press("j")
    assert p.js("c.state.shut") == -2
    p.page.wait_for_timeout(300)
    assert t() < still
    press("Space")
    assert not p.js("c.state.shut||c.state.playing")
    p.seek(.3)
    press("j")
    p.page.wait_for_timeout(600)
    assert t() == 0 and not p.js("c.state.shut"), "it stops at the start"


def own_shortcuts(p):
    press = p.page.keyboard.press
    p.page.mouse.click(*p.middle(p.head("A2").locator("[data-name]")))
    press("?")
    p.f.locator("[data-shortcut=split]").click()
    p.shot("shortcuts")
    press("n")
    assert "Snapping" in p.js("c.state.keyNote") and p.f.locator("[data-shortcut=snap]").inner_text() == "none"
    p.f.locator("[data-shortcut=snap]").click()
    press("Control+z")
    assert "stays with" in p.js("c.state.keyNote")
    press("Escape")
    press("Escape")
    p.page.wait_for_timeout(250)
    assert p.f.get_by_role("dialog", name="Shortcuts").count() == 0
    p.select("a")
    p.seek(1)
    snap, count = p.js("c.state.snap"), len(p.js("c.state.clips"))
    press("s")
    assert len(p.js("c.state.clips")) == count, "the old key is free"
    press("n")
    assert len(p.js("c.state.clips")) == count + 1 and p.js("c.state.snap") == snap
    assert p.page.evaluate("kept['panel.shortcuts']") == dict(split=["N"], snap=[])
    # The next panel starts with them.
    p.f.evaluate("()=>{c.keyMap={}}")
    again = p.f.evaluate("async()=>{const C=IMKComponent,q=new C({});await q.keysReady;return q.keyMap}")
    assert again == dict(split=["N"], snap=[])


CHECKS = [trims_equal_the_agents, linked_trims_equal_the_agents, trim_tools, together_from_the_timeline, split_keeps_the_animation, groups, source_view, shuttle, own_shortcuts, keyframes, track_headers, solo_is_for_listening, locked_tracks_refuse, sync_follows_ripples, scrolls_together]

if __name__ == "__main__":
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        sys.exit("ffmpeg is needed for the test film")
    with tempfile.TemporaryDirectory() as folder:
        film = Path(folder) / "film.webm"
        subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "testsrc=s=64x36:r=30:d=10", "-c:v", "libvpx-vp9", "-pix_fmt", "yuv420p", "-g", "15", str(film)], check=True)
        with_film.url = "data:video/webm;base64," + base64.b64encode(film.read_bytes()).decode()
    with sync_playwright() as play:
        browser = play.chromium.launch(headless=True, channel="msedge", args=["--disable-features=IsolateSandboxedIframes", "--disable-site-isolation-trials"])
        for check in [q for q in CHECKS if len(sys.argv) < 3 or q.__name__ in sys.argv[2:]]:
            panel = Panel(browser)
            check(panel)
            panel.shot(check.__name__)
            assert not panel.errors, (check.__name__, panel.errors)
            panel.page.close()
            print("PASS", check.__name__, flush=True)
        browser.close()
