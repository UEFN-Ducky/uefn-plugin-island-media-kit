"""The clip settings in a hidden Edge: dragging numbers, units, several clips at once, copy and paste, before and after.

Run: py -3 tests/ui/inspector.browser.py
"""
import json
import mimetypes
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
SITE = "http://kit.test"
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
                                                          dict(id="snd", name="Song", kind="audio", demo=True, duration=20, hue=48)]))
PARENT = """<iframe id=p sandbox="allow-scripts" style="width:1500px;height:950px;border:0" src="/plugin-ui/island-media-kit/ui/index.html"></iframe><script>
const P=%s;addEventListener('message',e=>{const m=e.data;if(!m?.method)return;const say=result=>e.source.postMessage({channel:'uefn-plugin-ui',id:m.id,ok:true,result},'*');
 if(m.method!=='plugin.call')return say(m.method==='theme.get'?{vars:{}}:{ok:true});const {method}=m.params;
 if(method==='imk_project_list')return say({ok:true,items:[{id:P.id,name:P.name,updated:1,revision:4,summary:{}}]});
 if(method==='imk_project_open')return say({ok:true,item:P,links:{},missing:[],later:[],ingest:{}});
 say({ok:true,items:[],item:{...P,revision:5},revision:5})});</script>""" % json.dumps(project)
FIND = """() => { const r=document.getElementById('imk-root'),k=Object.keys(r).find(k=>k.startsWith('__reactContainer$'));
 let f=r[k].stateNode.current; while(f&&!(f.stateNode&&f.stateNode.renderVals))f=f.child; window.c=f.stateNode }"""


def serve(route):
    path = route.request.url[len(SITE):].split("?")[0]
    if path == "/":
        return route.fulfill(body=PARENT, content_type="text/html")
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
    assert not errors, errors
    browser.close()
print("PASS clip settings: five clips dragged from 100 to 135 with one undo, fine steps, units, mixed values, locked tracks, copy and paste, before and after")
