"""The clip settings in a hidden Edge: dragging numbers, units, several clips at once, copy and paste, before and after;
crop, corners, skew, width and anchor by hand, and the preview against the real export.

Run: py -3 tests/ui/inspector.browser.py
"""
import base64
import io
import json
import mimetypes
import shutil
import sys
import tempfile
from pathlib import Path
from PIL import Image, ImageChops, ImageStat
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
SITE = "http://kit.test"
sys.path.insert(0, str(ROOT / "backend/transform"))
import test_transform as export  # noqa: E402
TMP = Path(tempfile.mkdtemp())
ART = TMP / "art.png"
export.picture(ART)
export.W, export.H = 1280, 720
FILM_BLACK = [10, 10, 12, 1]     # behind every clip, whatever the theme (ui/style.css)
CLIP = dict(speed=1, volume=1, muted=False, fadeIn=0, fadeOut=0, opacity=1, scale=1, x=0, y=0, rot=0, flip=False, fit="contain", exp=1, con=1, sat=1,
            temp=0, blend="source-over", effect="none", trans="none", transDur=.5, transOut="none", transOutDur=.5)
clips = [dict(CLIP, id="c%d" % i, mediaId="pic", track="V1", start=i * 5, **{"in": 0, "out": 5}) for i in range(6)]
clips.append(dict(CLIP, id="t1", mediaId=None, kind="text", text="HELLO", font="Geist", weight=800, size=56, color="var(--fg-inverse)", track="T1", start=0, **{"in": 0, "out": 3}))
clips.append(dict(CLIP, id="L", mediaId="pic", track="LK", start=0, **{"in": 0, "out": 5}))
clips += [dict(CLIP, id=k, mediaId="snd", track="A1", start=i * 5, **{"in": 0, "out": 5}) for i, k in enumerate(("a1", "a2"))]
lanes = [dict(id=k, main=k == "V1", hide=False, mute=False, lock=k == "LK") for k in ("LK", "T1", "V1", "A1")]
seq = dict(id="s1", name="Trailer 1", clips=clips, markers=[], inPt=None, outPt=None, vMode="trailer", target=24, ga={}, aspect="16:9", lanes=lanes)
project = dict(id="p1", name="Test island", revision=4, vCur="A", policy={}, variants={}, thumbs=dict(vCur="A"),
               video=dict(seqCur="s1", seqs=[seq], media=[dict(id="pic", name="Pic", kind="image", demo=True, w=1280, h=720, duration=5, hue=48),
                                                          dict(id="art", name="Art", kind="image", asset_ref="art", mime="image/png", w=export.SW, h=export.SH, duration=5, hue=48),
                                                          dict(id="snd", name="Song", kind="audio", demo=True, duration=20, hue=48)]))
PARENT = """<iframe id=p sandbox="allow-scripts" style="width:1500px;height:950px;border:0" src="/plugin-ui/island-media-kit/ui/index.html"></iframe><script>
const P=%s,LINKS=%s;addEventListener('message',e=>{const m=e.data;if(!m?.method)return;const say=result=>e.source.postMessage({channel:'uefn-plugin-ui',id:m.id,ok:true,result},'*');
 if(m.method!=='plugin.call')return say(m.method==='theme.get'?{vars:{}}:{ok:true});const {method}=m.params;
 if(method==='imk_project_list')return say({ok:true,items:[{id:P.id,name:P.name,updated:1,revision:4,summary:{}}]});
 if(method==='imk_project_open')return say({ok:true,item:P,links:LINKS,missing:[],later:[],ingest:{}});
 say({ok:true,items:[],item:{...P,revision:5},revision:5})});</script>""" % (json.dumps(project), json.dumps(dict(art=dict(url=SITE + "/media/art.png", mime="image/png", size=ART.stat().st_size))))
FIND = """() => { const r=document.getElementById('imk-root'),k=Object.keys(r).find(k=>k.startsWith('__reactContainer$'));
 let f=r[k].stateNode.current; while(f&&!(f.stateNode&&f.stateNode.renderVals))f=f.child; window.c=f.stateNode }"""


def serve(route):
    path = route.request.url[len(SITE):].split("?")[0]
    if path == "/":
        return route.fulfill(body=PARENT, content_type="text/html")
    if path == "/media/art.png":
        return route.fulfill(body=ART.read_bytes(), content_type="image/png", headers={"Access-Control-Allow-Origin": "*"})
    file = ROOT / path.split("/plugin-ui/island-media-kit/")[-1]
    # The self-check needs the real host; its error banner would move the fields under the mouse.
    if file.name != "diagnostics.js" and "/plugin-ui/island-media-kit/" in path and file.is_file():
        return route.fulfill(body=file.read_bytes(), content_type=mimetypes.guess_type(file.name)[0] or "text/javascript", headers={"Access-Control-Allow-Origin": "*"})
    route.fulfill(status=200, body="", content_type="text/javascript")


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, channel="msedge", args=["--disable-features=IsolateSandboxedIframes", "--disable-site-isolation-trials"])
    page = browser.new_page(viewport=dict(width=1500, height=950))
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("**/*", serve)
    page.goto(SITE + "/")
    frame = page.frames[1]
    frame.wait_for_function("document.body.innerText.includes('Test island')")
    frame.evaluate(FIND)
    frame.evaluate("()=>{c.openProject(c.state.projects[0])}")
    frame.wait_for_function("c.state.pid==='p1'&&!c.state.projectLoading")
    FIVE = ["c0", "c1", "c2", "c3", "c4"]

    def show(sel, tab):
        frame.evaluate("([sel,rTab])=>new Promise(r=>c.setState({tab:'video',sel,rOpen:true,rTab},r))", [sel, tab])
        page.wait_for_timeout(250)

    def get(key, ids=FIVE):
        return frame.evaluate("([k,ids])=>ids.map(i=>{const v=c.state.clips.find(q=>q.id===i)[k];return v===undefined?null:v})", [key, ids])

    def steps():
        return frame.evaluate("()=>{c.commitHistory();return c.hist().list.filter(e=>!e.undone).length}")

    def undo():
        frame.evaluate("()=>c.undo()")
        page.wait_for_timeout(60)

    def drag(label, *moves, release=True):
        """moves: pixels to go, 'Shift' to press or let go of it, ('wait', ms)"""
        frame.get_by_label(label, exact=True).last.hover()  # waits until the panel has slid in
        box = frame.get_by_label(label, exact=True).last.bounding_box()
        x, y, fine = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, False
        page.mouse.move(x, y)
        page.mouse.down()
        for m in moves:
            if m == "Shift":
                fine = not fine
                (page.keyboard.down if fine else page.keyboard.up)("Shift")
            elif isinstance(m, tuple):
                page.wait_for_timeout(m[1])
            else:
                x += m
                page.mouse.move(x, y, steps=4)
        if release:
            page.mouse.up()
        page.wait_for_timeout(60)

    # Five clips: Scale from 100 to 135, with a rest in the middle that is longer than the pause that ends a step.
    show(FIVE, "transform")
    before = steps()
    drag("Scale", 20, ("wait", 1600), 15)
    assert get("scale") == [1.35] * 5, get("scale")
    assert get("scale", ["c5"]) == [1]
    assert steps() == before + 1, "a drag is one step"
    undo()
    assert get("scale") == [1] * 5

    # Shift is ten times finer; Escape puts everything back and leaves no step.
    show(["c0"], "transform")
    drag("Scale", 10, "Shift", 20, "Shift")
    assert get("scale", ["c0"]) == [1.12], get("scale", ["c0"])
    undo()
    show(["c0"], "transform")
    before = steps()
    drag("Scale", 40, release=False)
    assert get("scale", ["c0"]) == [1.4]
    page.keyboard.press("Escape")
    page.mouse.up()
    page.wait_for_timeout(60)
    assert get("scale", ["c0"]) == [1] and steps() == before
    # Transparency shows the opposite of what is stored, and a drag stops at its ends.
    show(["c0"], "adjust")
    drag("Transparency", 30)
    assert get("opacity", ["c0"]) == [.7], get("opacity", ["c0"])
    drag("Transparency", -200)
    assert get("opacity", ["c0"]) == [1]

    # Different values: the field says so, a drag moves each from its own, typing makes them equal.
    frame.evaluate("()=>c.edit(st=>({clips:st.clips.map(q=>q.id==='c1'?{...q,scale:2}:q)}))")
    show(FIVE, "transform")
    field = frame.get_by_label("Scale", exact=True).last
    assert field.input_value() == "Mixed"
    drag("Scale", 10)
    assert get("scale") == [1.1, 2.1, 1.1, 1.1, 1.1], get("scale")
    field.click()
    assert field.input_value() == ""
    field.press("ArrowUp")
    assert get("scale") == [1.11, 2.11, 1.11, 1.11, 1.11], get("scale")
    field.fill("150")
    field.press("Enter")
    assert get("scale") == [1.5] * 5 and field.input_value() == "150%"
    field.dblclick()
    page.wait_for_timeout(60)
    assert get("scale") == [1] * 5 and field.input_value() == "100%", (get("scale"), field.input_value())

    # Slower and back: the clips behind are pushed and come back to where they were.
    frame.evaluate("()=>c.setPicked({speed:1},['c0'])")
    starts = get("start")
    # Units of a time, and a text that is no number.
    show(["c0"], "fade")
    field = frame.get_by_label("Fade in", exact=True).last
    for text, want in (("12f", .4), ("500ms", .5), ("0:02", 2), ("1,5", 1.5), ("abc", 1.5), ("99", 5)):
        field.click()
        field.fill(text)
        field.press("Enter")
        assert abs(get("fadeIn", ["c0"])[0] - want) < 1e-6, (text, get("fadeIn", ["c0"]))
        if text == "abc":
            assert "number" in frame.evaluate("c.state.toast")
    assert "Goes from 0s to 5s" in frame.evaluate("c.state.toast")
    show(["a1"], "speed")
    drag("Speed", -50, release=False)
    assert get("speed", ["a1"]) == [.5] and get("start", ["a1", "a2"])[1] > 9.9
    page.mouse.move(page.viewport_size["width"] - 5, 500)
    page.keyboard.press("Escape")
    page.mouse.up()
    page.wait_for_timeout(60)
    assert get("start", ["a1", "a2"]) == [0, 5] and get("start") == starts

    # A locked track keeps its values; settings only go to clips they are for.
    show(["c0", "L", "t1", "a1"], "transform")
    drag("Rotation", 12)
    assert get("rot", ["c0", "L", "t1", "a1"]) == [12, 0, 12, 0], get("rot", ["c0", "L", "t1", "a1"])
    show(["L"], "transform")
    drag("Rotation", 12)
    assert get("rot", ["L"]) == [0]

    # The slider: one drag, one step, also with a rest.
    show(FIVE, "adjust")
    before = steps()
    knob = frame.get_by_label("Exposure", exact=True).locator("xpath=preceding-sibling::input")
    knob.hover()
    slider = knob.bounding_box()
    y = slider["y"] + slider["height"] / 2
    page.mouse.down()
    page.mouse.move(slider["x"] + slider["width"] * .6, y)
    page.wait_for_timeout(1000)
    page.mouse.move(slider["x"] + slider["width"] * .8, y)
    page.mouse.up()
    page.wait_for_timeout(60)
    assert len(set(get("exp"))) == 1 and get("exp")[0] > 1.1, get("exp")
    assert steps() == before + 1

    # Copy and paste: the look travels, what the clip shows and when stays, and defaults are not stored.
    frame.evaluate("()=>c.edit(st=>({clips:st.clips.map(q=>q.id==='c0'?{...q,sat:1.4,effect:'bw',fadeIn:1,fx:[{id:'x',on:true}]}:q.id==='c5'?{...q,crop:{l:.1,t:0,r:0,b:0}}:q)}))")
    show(["c0"], "adjust")
    frame.get_by_text("Copy", exact=True).click()
    show(["c5", "t1", "a1"], "adjust")
    before, where = steps(), get("start", ["c5", "t1", "a1"])
    page.keyboard.press("Control+Alt+v")
    page.wait_for_timeout(60)
    assert get("sat", ["c5", "t1", "a1"]) == [1.4, 1.4, 1] and get("fadeIn", ["c5", "t1", "a1"]) == [1, 1, 1]
    assert get("effect", ["c5"]) == ["bw"] and get("fx", ["c5"]) == [[{"id": "x", "on": True}]] and get("crop", ["c5"]) == [None]
    assert get("text", ["t1"]) == ["HELLO"] and get("start", ["c5", "t1", "a1"]) == where and steps() == before + 1
    frame.evaluate("()=>{const f={ids:['c5'],key:'sx',mult:100,unit:'%',step:1,def:1};c.setNum(f,()=>2);c.setNum(f,()=>1)}")
    page.wait_for_timeout(60)
    assert not frame.evaluate("'sx' in c.state.clips.find(q=>q.id==='c5')")

    # Before: held down it shows the clip without its look, let go it is back; the project is not touched.
    frame.evaluate("()=>{c.seek(2);window.seen=[];const was=c.renderClip;c.renderClip=function(x,q,...r){seen.push([q.id,q.effect,!!q.fx]);return was.call(this,x,q,...r)}}")
    show(["c0"], "adjust")
    before = steps()
    frame.evaluate("seen.length=0")
    frame.get_by_text("Before", exact=True).hover()
    page.mouse.down()
    page.wait_for_timeout(150)
    assert ["c0", "none", False] in frame.evaluate("seen"), frame.evaluate("seen")
    frame.evaluate("seen.length=0")
    page.mouse.up()
    page.wait_for_timeout(150)
    assert ["c0", "bw", True] in frame.evaluate("seen") and steps() == before

    # ---------- crop, corners, width and height, skew, anchor ----------
    def only(*looks):
        """These clips and nothing else, each on a track of its own, the first selected."""
        rows = [{**CLIP, "id": "k%d" % i, "mediaId": "art", "track": "K%d" % i, "start": 0, "in": 0, "out": 5, **look} for i, look in enumerate(looks)]
        frame.evaluate("""rows=>new Promise(r=>{c.commitHistory();c.tNow=1;c.setState({t:1,clips:rows,lanes:rows.map((q,i)=>({id:q.track,main:!i,hide:false,mute:false,lock:false})),sel:['k0']},()=>{c.commitHistory();r()})})""", rows)
        page.wait_for_timeout(200)

    def clip(i="k0"):
        return frame.evaluate("i=>c.state.clips.find(q=>q.id===i)", i)

    show([], "transform")
    only({})
    frame.wait_for_function("c.imgs.art&&c.imgs.art.complete&&c.imgs.art.naturalWidth>0")
    worst = 0
    for name, look in export.Export.CASES.items():
        only(look)
        shown = frame.evaluate("()=>{c.draw(1);return c.canvasRef.current.toDataURL('image/png').split(',')[1]}")
        preview = Image.open(io.BytesIO(base64.b64decode(shown))).convert("RGB")
        only(dict(look, opacity=0))
        empty = Image.open(io.BytesIO(base64.b64decode(frame.evaluate("()=>{c.draw(1);return c.canvasRef.current.toDataURL('image/png').split(',')[1]}")))).convert("RGB")
        assert max(high for _, high in empty.getextrema()) < 16, "the empty frame is black, as in the export: %s" % (empty.getextrema(),)
        real = export.exported(ART, look, TMP / "out.png", bg=FILM_BLACK)
        off = sum(ImageStat.Stat(ImageChops.difference(preview, real)).mean) / 3 / 255
        print("  preview and export, %-30s %.2f %%" % (name, off * 100))
        worst = max(worst, off)
        assert off < .02, name

    # Together with other features on the same clip: effects that move it, a mask, a green screen, a tracked blur.
    follow = dict(items=[dict(id="it", kind="area", name="Face", keys=[[0, .3, .3, .2, .25], [5, .7, .6, .2, .25]])])
    blur = dict(id="b", shape="rect", use="pixelate", x=.3, y=.3, w=.26, h=.32, amount=60, privacy=True, follow=dict(item="it", ref=0))
    TOGETHER = {
        "150 % wide, pan left": (dict(sx=1.5, effect="panLeft"), 4.5),
        "150 % wide, shake": (dict(sx=1.5, sy=1.2, effect="shake"), 2.3),
        "crop and a round mask": (dict(crop=dict(l=.2, t=.1, r=0, b=0), masks=[dict(id="m", shape="ellipse", x=.45, y=.5, w=.7, h=.8, feather=4)], scale=.9, rot=8), 1),
        "corners and a green screen": (dict(corners=[[.1, .05], [-.2, .15], [.05, -.1], [-.15, .1]], key=dict(type="chroma", color="#14c85a", tol=20, soft=5)), 1),
        "skew and a tracked blur": (dict(skx=20, sky=-8, scale=.8, tracked=follow, masks=[blur]), 3),
        "all of it and a tracked blur": (dict(crop=dict(l=.05, t=.1, r=0, b=0), sx=1.3, ax=.2, corners=[[0, 0], [.1, .1], [0, 0], [0, -.1]], rot=-15, scale=.7, flip=True, tracked=follow, masks=[blur]), 3),
    }
    for name, (look, at) in TOGETHER.items():
        only(look)
        preview = Image.open(io.BytesIO(base64.b64decode(frame.evaluate("t=>{c.draw(t);return c.canvasRef.current.toDataURL('image/png').split(',')[1]}", at)))).convert("RGB")
        real = export.exported(ART, {**look, "out": 5}, TMP / "out.png", at, bg=FILM_BLACK)
        off = sum(ImageStat.Stat(ImageChops.difference(preview, real)).mean) / 3 / 255
        print("  preview and export, %-30s %.2f %%" % (name, off * 100))
        worst = max(worst, off)
        if "blur" in name:
            # What the blur changed lies where the target is, on both sides.
            spot = frame.evaluate("t=>{const k=c.state.clips[0],b=c.gzBox(k,1280,720),q=IMKMasks.position(k.tracked.items[0],t);return IMKShape.at(b.m,q.x,q.y)}", at)
            only({k: v for k, v in look.items() if k != "masks"})
            bare = Image.open(io.BytesIO(base64.b64decode(frame.evaluate("t=>{c.draw(t);return c.canvasRef.current.toDataURL('image/png').split(',')[1]}", at)))).convert("RGB")
            open_ = export.exported(ART, {**{k: v for k, v in look.items() if k != "masks"}, "out": 5}, TMP / "out.png", at, bg=FILM_BLACK)
            for side, with_blur, without in (("preview", preview, bare), ("export", real, open_)):
                box = ImageChops.difference(with_blur, without).convert("L").point(lambda v: 255 * (v > 24)).getbbox()
                assert box and box[0] < spot[0] < box[2] and box[1] < spot[1] < box[3], (side, name, box, spot)
        if off >= .02:
            errors.append("%s: %.2f %% off" % (name, off * 100))

    def pull(u, v, dx, dy):
        """Drag the spot at (u, v) of the picture by a part of the frame."""
        spot = frame.evaluate("""([u,v])=>{const k=c.state.clips[0],cv=c.canvasRef.current,b=c.gzBox(k,cv.width,cv.height),p=IMKShape.at(b.m,u,v),r=cv.getBoundingClientRect();return[r.left+p[0]/cv.width*r.width,r.top+p[1]/cv.height*r.height,r.width,r.height]}""", [u, v])
        edge = page.locator("#p").bounding_box()
        spot[0] += edge["x"] + 3  # beside the middle of the handle, as a hand does
        spot[1] += edge["y"] + 2
        page.mouse.move(spot[0], spot[1])
        page.mouse.down()
        page.mouse.move(spot[0] + dx * spot[2] / 2, spot[1] + dy * spot[3] / 2, steps=3)
        page.wait_for_timeout(900)
        page.mouse.move(spot[0] + dx * spot[2], spot[1] + dy * spot[3], steps=3)
        page.wait_for_timeout(60)
        page.mouse.up()
        page.wait_for_timeout(80)

    # The crop handle in the middle of the left edge: a tenth of the picture, one undo step also with a rest.
    only(dict(scale=.5))
    frame.get_by_text("Crop", exact=True).click()
    page.wait_for_timeout(100)
    before, wide = steps(), frame.evaluate("()=>{const b=c.gzBox(c.state.clips[0],1280,720);return (b.corners[1][0]-b.corners[0][0])/1280}")
    pull(0, .5, wide * .1, 0)
    crop = clip()["crop"]
    assert abs(crop["l"] - .1) < .01 and not (crop["t"] or crop["r"] or crop["b"]), crop
    assert steps() == before + 1
    # Its number: the two sides never meet, and back at zero nothing is stored.
    field = frame.get_by_label("Right", exact=True)
    field.click()
    field.fill("95")
    field.press("Enter")
    assert clip()["crop"]["r"] == round(.99 - crop["l"], 4), clip()["crop"]
    frame.get_by_text("Reset crop").click()
    page.wait_for_timeout(60)
    assert "crop" not in clip()

    # A corner follows the mouse; one that would fold the picture over is refused.
    frame.get_by_text("Shape", exact=True).click()
    page.wait_for_timeout(100)
    pull(1, 0, -wide * .2, 0)
    corners = clip()["corners"]
    assert abs(corners[1][0] + .2) < .01 and abs(corners[1][1]) < .01 and corners[0] == [0, 0], corners
    pull(1, 0, -wide * 1.5, .6)
    assert frame.evaluate("IMKShape.convex(IMKShape.pins(c.state.clips[0]))")
    frame.get_by_text("Reset shape").click()
    page.wait_for_timeout(60)
    assert "corners" not in clip()

    # A moved anchor leaves the picture where it is; turning goes around it.
    frame.get_by_text("Place", exact=True).click()
    page.wait_for_timeout(60)
    corner = "()=>c.gzBox(c.state.clips[0],1280,720).corners[0].map(Math.round)"
    was = frame.evaluate(corner)
    drag("Anchor X", -50)
    drag("Anchor Y", -50)
    assert clip()["ax"] == 0 and clip()["ay"] == 0 and frame.evaluate(corner) == was
    drag("Rotation", 40)
    assert clip()["rot"] == 40 and frame.evaluate(corner) == was, frame.evaluate(corner)
    drag("Anchor X", 30, release=False)
    page.keyboard.press("Escape")
    page.mouse.up()
    page.wait_for_timeout(60)
    assert clip()["ax"] == 0 and frame.evaluate(corner) == was
    frame.get_by_text("Reset transform").click()
    page.wait_for_timeout(60)
    assert not {"ax", "ay", "sx", "crop"} & set(clip()) and clip()["x"] == 0

    # Lining up, with the same numbers as the agents' tool.
    only(dict(scale=.25, x=-30), dict(scale=.25, x=0, y=10), dict(scale=.25, x=40))
    show(["k0", "k1", "k2"], "transform")
    frame.get_by_text("Spread ↔").click()
    page.wait_for_timeout(60)
    assert [clip("k%d" % i)["x"] for i in range(3)] == [-30, 5, 40]
    frame.get_by_text("Left", exact=True).click()
    page.wait_for_timeout(60)
    media = dict(id="art", kind="image", w=export.SW, h=export.SH)
    sent = []
    tools = export.transform.build(None, None, dict(
        imk_timeline_get=lambda **_: dict(ok=True, item=dict(aspect="16:9", media=[media], clips=[dict(id="a", mediaId="art", scale=.25, x=5, y=10)])),
        imk_timeline_batch=lambda steps, **_: sent.extend(steps) or dict(ok=True)))
    assert tools["imk_clip_align"](project_id="p", clip_ids=["a"], to="left")["ok"]
    assert abs(clip("k1")["x"] - sent[0]["payload"]["patch"]["x"]) < .01, (clip("k1"), sent)

    # Guides are on the overlay, never on the picture that is recorded.
    picture = "()=>{c.draw(1);return c.canvasRef.current.toDataURL()}"
    show([], "transform")
    plain = frame.evaluate(picture)
    inked = "()=>{const o=c.gzLayer,d=o.getContext('2d').getImageData(0,0,o.width,o.height).data;let n=0;for(let i=3;i<d.length;i+=4)if(d[i])n++;return n}"
    assert frame.evaluate(inked) == 0
    frame.get_by_title("Guides over the preview").click()
    page.wait_for_timeout(120)
    assert frame.evaluate(inked) > 100 and frame.evaluate(picture) == plain
    assert not errors, errors
    browser.close()
shutil.rmtree(TMP, ignore_errors=True)
print("PASS clip settings: five clips dragged from 100 to 135 with one undo, fine steps, units, mixed values, locked tracks, copy and paste, before and after; "
      "crop, corners, skew, width and anchor look the same in preview and export (%.2f %% off at most), handles, lining up, guides" % (worst * 100))
