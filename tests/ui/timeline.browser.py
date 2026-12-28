"""The timeline in the real panel (hidden Edge, a small made-up host), worked with mouse and keyboard.

Run: py -3 tests/ui/timeline.browser.py [folder for screenshots]
"""
import json
import math
import mimetypes
import struct
import sys
import zlib
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend.edit import anim, timeline as tl  # noqa: E402

SITE = "http://kit.test"
SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 else None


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
const P=%s,L=%s;addEventListener('message',e=>{const m=e.data;if(!m?.method)return;const say=result=>e.source.postMessage({channel:'uefn-plugin-ui',id:m.id,ok:true,result},'*');
 if(m.method!=='plugin.call')return say(m.method==='theme.get'?{vars:{}}:{ok:true});const {method,params}=m.params;
 if(method==='imk_project_list')return say({ok:true,items:[{id:P.id,name:P.name,updated:1,revision:4,summary:{}}]});
 if(method==='imk_project_open')return say({ok:true,item:P,links:L,missing:[],later:[],ingest:{}});
 if(method==='imk_project_get')return say({ok:true,item:P});
 say({ok:true,items:[],item:{...P,revision:5},links:{},missing:[],thumbs:{},revision:5})});</script>""" % (json.dumps(PROJECT), json.dumps(LINKS))
FIND = """() => { const r=document.getElementById('imk-root'),k=Object.keys(r).find(k=>k.startsWith('__reactContainer$'));
 let f=r[k].stateNode.current; while(f&&!(f.stateNode&&f.stateNode.renderVals))f=f.child; window.c=f.stateNode;
 window.saved=[];DB.put=async p=>{saved.push(JSON.parse(JSON.stringify(p)))} }"""
THEME = ":root{--bg:#14161a;--bg-panel:#1b1e24;--bg-hover:#262a32;--border:#363b46;--border-light:#444b58;--border-subtle:#2a2e37;--fg:#e8eaf0;--fg-dim:#aab0bd;--fg-inverse:#fff;--muted:#7d8492;--accent:#3d8bfd;--red:#e5534b;--green:#3fb950;--blue:#58a6ff;--blue-dim:#1f3a5f;--purple:#a371f7;--purple-dim:#3c2a63;--amber:#e3a008;--yellow:#e8c547;--input-bg:#101216;--card:#262a32;--btn-bg:#262a32}body{background:var(--bg);color:var(--fg);font-family:sans-serif}"


def serve(route):
    path = route.request.url[len(SITE):].split("?")[0]
    cors = {"Access-Control-Allow-Origin": "*"}
    if path == "/":
        return route.fulfill(body=PARENT, content_type="text/html")
    if path.startswith("/media/"):
        return route.fulfill(body=png(), content_type="image/png", headers=cors)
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
        self.page.goto(SITE + "/")
        self.f = self.page.frames[1]
        self.f.wait_for_function("document.body.innerText.includes('Test island')")
        self.f.add_style_tag(content=THEME)
        self.f.evaluate(FIND)
        self.f.evaluate("()=>{c.openProject(c.state.projects[0])}")
        self.f.wait_for_function("c.state.pid==='p1'&&!c.state.projectLoading")
        self.f.evaluate("()=>new Promise(r=>c.setState({tab:'video',tlH:420,snap:false},r))")
        self.page.wait_for_timeout(300)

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
        self.page.mouse.move(*start)
        self.page.mouse.down()
        self.page.mouse.move(start[0] + dx, start[1] + dy, steps=steps)
        self.page.mouse.up()

    def middle(self, locator):
        b = locator.bounding_box()
        return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2

    def select(self, *ids):
        self.f.evaluate("ids=>new Promise(r=>c.setState({sel:ids,toast:null},r))", list(ids))

    def undo(self):
        self.js("()=>c.undo()")

    def saved_lane(self, ident):
        """The track as the panel sent it to be stored."""
        self.js("()=>c.save(true)")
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
    ms = p.js("async()=>{const t=performance.now();for(let i=0;i<20;i++)await new Promise(r=>c.setState({hoverT:i/10},r));return (performance.now()-t)/20}")
    print("     500 keys open: %.1f ms a move" % ms)
    assert ms < 40, ms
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


CHECKS = [keyframes, track_headers, solo_is_for_listening, locked_tracks_refuse, sync_follows_ripples, scrolls_together]

if __name__ == "__main__":
    with sync_playwright() as play:
        browser = play.chromium.launch(headless=True, channel="msedge", args=["--disable-features=IsolateSandboxedIframes", "--disable-site-isolation-trials"])
        for check in CHECKS:
            panel = Panel(browser)
            check(panel)
            panel.shot(check.__name__)
            assert not panel.errors, (check.__name__, panel.errors)
            panel.page.close()
            print("PASS", check.__name__, flush=True)
        browser.close()
