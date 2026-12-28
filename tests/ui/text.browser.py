"""The Text settings in a hidden Edge: any color, a color from the picture, a font of this PC, gradient, shadows and moving words.

Run: py -3 tests/ui/text.browser.py [picture.png]
"""
import base64
import json
import mimetypes
import sys
from pathlib import Path
from types import SimpleNamespace
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "edit"))
from test_export_text import small_font  # noqa: E402
from imk_runtime import text  # noqa: E402

TOOLS = text.build(SimpleNamespace(data=None, local_dir=lambda name="": str(ROOT / "unused")), None, {})
GALLERY = [t for t in TOOLS["imk_text_template"]()["templates"] if t["id"] != "lower_third"]     # its green background is for agents that key it

SITE = "http://kit.test"
CLIP = dict(speed=1, volume=1, muted=False, fadeIn=0, fadeOut=0, opacity=1, scale=1, x=0, y=0, rot=0, flip=False, fit="contain", exp=1, con=1, sat=1,
            temp=0, blend="source-over", effect="none", trans="none", transDur=.5, transOut="none", transOutDur=.5)
clips = [dict(CLIP, id="c0", mediaId="pic", track="V1", start=0, **{"in": 0, "out": 5}),
         dict(CLIP, id="t1", mediaId=None, kind="text", text="AB CD", font="Bungee", weight=400, size=120, color="var(--fg-inverse)", track="T1", start=0, **{"in": 0, "out": 4})]
lanes = [dict(id=k, main=k == "V1", hide=False, mute=False, lock=False) for k in ("T1", "V1")]
seq = dict(id="s1", name="Trailer 1", clips=clips, markers=[], inPt=None, outPt=None, vMode="trailer", target=24, ga={}, aspect="16:9", lanes=lanes)
project = dict(id="p1", name="Test island", revision=4, vCur="A", policy={}, variants={}, thumbs=dict(vCur="A"),
               video=dict(seqCur="s1", seqs=[seq], media=[dict(id="pic", name="Pic", kind="image", demo=True, w=1280, h=720, duration=5, hue=48)]))
FONT = dict(sha256="b" * 64, name="Block Test", style="Regular", licence="Test licence", restricted=False, variable=False)
PARENT = """<iframe id=p sandbox="allow-scripts" style="width:1500px;height:950px;border:0" src="/plugin-ui/island-media-kit/ui/index.html"></iframe><script>
const P=%s,FONT=%s,BYTES=%s;let added=[],palettes=[];window.calls=[];addEventListener('message',e=>{const m=e.data;if(!m?.method)return;const say=result=>e.source.postMessage({channel:'uefn-plugin-ui',id:m.id,ok:true,result},'*');
 if(m.method==='plugin.call'&&m.params.method==='imk_text_template')return template(m.params.params).then(say);
 if(m.method==='plugin.call'&&m.params.method==='imk_motion_generate'){calls.push([m.params.method,m.params.params]);return say({ok:true,scene:{id:'sc1'}})}
 if(m.method==='plugin.call'&&m.params.method==='imk_motion_place'){calls.push([m.params.method,m.params.params]);return say({ok:true,placed:true})}
 if(m.method!=='plugin.call')return say(m.method==='theme.get'?{vars:{}}:{ok:true});const {method,params}=m.params;calls.push([method,params]);
 if(method==='imk_project_list')return say({ok:true,items:[{id:P.id,name:P.name,updated:1,revision:4,summary:{}}]});
 if(method==='imk_project_open')return say({ok:true,item:P,links:{},missing:[],later:[],ingest:{}});
 if(method==='imk_text_fonts')return say({ok:true,added,installed:[{name:'Block Test',style:'Regular',path:'C:/Fonts/block.ttf',restricted:false}],more:0});
 if(method==='imk_text_font_add'||method==='imk_text_font_upload'){added=[FONT];return say({ok:true,font:FONT,note:'Check that the licence of this font allows videos.'})}
 if(method==='imk_text_font_data')return say(params.sha256===FONT.sha256?{ok:true,part:0,parts:1,b64:BYTES}:{ok:false,error:'This font is not on this PC.'});
 if(method==='imk_text_palettes'){if(params.name)palettes=params.remove?[]:[{name:params.name,colors:params.colors}];return say({ok:true,palettes})}
 say({ok:true,items:[],item:{...P,revision:5},revision:5})});</script>""" % (json.dumps(project), json.dumps(FONT), json.dumps(base64.b64encode(small_font()).decode()))
FIND = """() => { const r=document.getElementById('imk-root'),k=Object.keys(r).find(k=>k.startsWith('__reactContainer$'));
 let f=r[k].stateNode.current; while(f&&!(f.stateNode&&f.stateNode.renderVals))f=f.child; window.c=f.stateNode }"""


def serve(route):
    path = route.request.url[len(SITE):].split("?")[0]
    if path == "/":
        return route.fulfill(body=PARENT, content_type="text/html")
    file = ROOT / path.split("/plugin-ui/island-media-kit/")[-1]
    if file.name != "diagnostics.js" and "/plugin-ui/island-media-kit/" in path and file.is_file():
        return route.fulfill(body=file.read_bytes(), content_type=mimetypes.guess_type(file.name)[0] or "text/javascript", headers={"Access-Control-Allow-Origin": "*"})
    route.fulfill(status=200, body="", content_type="text/javascript")


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, channel="msedge", args=["--disable-features=IsolateSandboxedIframes", "--disable-site-isolation-trials"])
    page = browser.new_page(viewport=dict(width=1500, height=950))
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "Island Media Kit" in m.text else None)
    page.expose_function("template", lambda q: TOOLS["imk_text_template"](**q))
    page.route("**/*", serve)
    page.goto(SITE + "/")
    frame = page.frames[1]
    frame.wait_for_function("document.body.innerText.includes('Test island')")
    frame.evaluate(FIND)
    frame.evaluate("()=>{c.openProject(c.state.projects[0])}")
    frame.wait_for_function("c.state.pid==='p1'&&!c.state.projectLoading&&IMK.fontsReady")
    frame.evaluate("()=>new Promise(r=>c.setState({tab:'video',sel:['t1'],rOpen:true,rTab:'text'},r))")
    frame.get_by_label("Color code", exact=True).wait_for()
    page.wait_for_timeout(300)

    def clip(key):
        return frame.evaluate("k=>{const v=c.state.clips.find(q=>q.id==='t1')[k];return v===undefined?null:v}", key)

    def seen(color, near=14):
        """How many pixels of the preview are this color."""
        page.wait_for_timeout(200)
        frame.evaluate("()=>{c.dirty=true;return new Promise(r=>{let n=0;const go=()=>++n>4?r():requestAnimationFrame(go);go()})}")
        return frame.evaluate("""([h,n])=>{const s=c.canvasRef.current,o=document.createElement('canvas');o.width=s.width;o.height=s.height;const x=o.getContext('2d');x.drawImage(s,0,0);
          const d=x.getImageData(0,0,o.width,o.height).data,w=[1,3,5].map(i=>parseInt(h.slice(i,i+2),16));let k=0;for(let i=0;i<d.length;i+=4)if(w.every((v,j)=>Math.abs(v-d[i+j])<=n))k++;return k}""", [color, near])

    def choose(label, value):
        frame.evaluate("""([label,value])=>{const s=[...document.querySelectorAll('select')].find(q=>[...q.options].some(o=>o.value===value));if(!s)throw Error('no '+label);
          Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set.call(s,value);s.dispatchEvent(new Event('change',{bubbles:true}))}""", [label, value])
        page.wait_for_timeout(200)

    # The swatches name each color once.
    names = frame.evaluate("[...document.querySelectorAll('button[title^=\"var(--\"]')].map(b=>b.title)")
    assert len(names) and names.count("var(--amber)") <= 3, names

    # Any color, typed; a wrong one is refused and nothing changes.
    field = frame.get_by_label("Color code", exact=True)
    field.fill("#ffd400")
    field.press("Enter")
    assert clip("color") == "#FFD400", clip("color")
    assert seen("#FFD400") > 2000
    field.fill("yellowish")
    field.press("Enter")
    assert clip("color") == "#FFD400" and "#FFD400" in frame.evaluate("c.state.toast")

    # A color from the picture: the click picks, it does not move the title.
    where = frame.evaluate("()=>{const r=c.canvasRef.current.getBoundingClientRect();return [r.left,r.top,r.width,r.height]}")
    frame.get_by_role("button", name="Pick", exact=True).first.click()
    page.mouse.click(where[0] + where[2] * .03, where[1] + where[3] * .97)
    page.wait_for_timeout(100)
    picked = clip("color")
    assert picked.startswith("#") and picked != "#FFD400" and clip("x") == 0 and frame.evaluate("c.state.sel") == ["t1"], picked
    field.fill("#FFD400")
    field.press("Enter")

    # A font of this PC: added, drawn, and its licence is mentioned.
    before = seen("#FFD400")
    choose("Font", "p:C:/Fonts/block.ttf")
    frame.wait_for_function("[...document.fonts].some(f=>f.family.includes('IMKLocal'))")
    assert clip("fontFile") == dict(sha256="b" * 64, name="Block Test", style="Regular") and clip("font") == "Geist" and clip("weight") == 400
    assert abs(seen("#FFD400") - before) > 500
    assert "Test licence" in frame.evaluate("document.body.innerText")

    # Gradient, own shadow, spacing: only what differs from the default is stored.
    frame.get_by_text("On", exact=True).first.click()
    page.wait_for_timeout(100)
    assert clip("gradient")["stops"][0] == [0, "#FFD400"] and clip("gradient")["angle"] == 90
    frame.get_by_label("Gradient color 2 code", exact=True).fill("#FF0055")
    frame.get_by_label("Gradient color 2 code", exact=True).press("Enter")
    assert clip("gradient")["stops"][1] == [1, "#FF0055"]
    frame.get_by_text("Own", exact=True).click()
    page.wait_for_timeout(100)
    down = frame.get_by_label("Down", exact=True).last
    down.fill("12")
    down.press("Enter")
    assert clip("shadows") == [dict(x=0, y=12, blur=0, color="#000000")], clip("shadows")
    frame.evaluate("()=>c.setPicked({tracking:.1})")
    frame.evaluate("()=>c.setNum({ids:['t1'],key:'tracking',mult:100,unit:'%',step:1,def:0,limits:[-.5,5]},()=>0)")
    assert clip("tracking") is None

    # The handles go around the title as it is drawn.
    box = frame.evaluate("()=>{const q=c.state.clips.find(q=>q.id==='t1'),b=c.gzBox({...q,tracking:1},1280,720),a=c.gzBox(q,1280,720);return [a.corners[1][0]-a.corners[0][0],b.corners[1][0]-b.corners[0][0]]}")
    assert box[1] > box[0] + 300, box

    # Moving words: half of it is there half way, all of it at the end.
    choose("Word animation", "typewriter")
    assert clip("tanim") == dict(by="letter", dur=1, kind="typewriter"), clip("tanim")
    frame.evaluate("()=>{c.setPicked({gradient:undefined});c.seek(3)}")
    whole = seen("#FFD400")
    frame.evaluate("()=>c.seek(.55)")
    half = seen("#FFD400")
    assert .35 * whole < half < .65 * whole, (half, whole)

    # A palette is kept and offered.
    frame.get_by_label("Palette name", exact=True).fill("Island")
    frame.get_by_label("Palette name", exact=True).press("Enter")
    page.wait_for_timeout(150)
    assert ["imk_text_palettes", dict(name="Island", colors=["#FFD400"])] in page.evaluate("calls")
    assert "Remove palette Island" in frame.evaluate("document.body.innerText")

    # A font that is not here: said plainly.
    frame.evaluate("()=>{c.setPicked({fontFile:{sha256:'c'.repeat(64),name:'Lost Sans',style:''}});c.seek(3)}")
    frame.wait_for_function("document.body.innerText.includes('\"Lost Sans\" is not on this PC')")

    # Templates: every one has a picture, its fields, a playing preview and lands on the timeline.
    frame.evaluate("()=>c.setState({lTab:'templates',lOpen:true})")
    frame.wait_for_function("n=>Object.keys(c.state.txStills||{}).length===n", arg=len(GALLERY), timeout=60000)
    if len(sys.argv) > 1:
        page.screenshot(path=sys.argv[1].replace(".png", "-gallery.png"))
    for t in GALLERY:
        frame.evaluate("id=>c.txOpen(c.state.txTemplates.find(t=>t.id===id))", t["id"])
        frame.wait_for_function("id=>c.state.txTpl.id===id&&c.txSpot&&c.txSpot.querySelector('iframe')&&c.state.txDocSize", arg=t["id"])
        missing = [f["label"] for f in t["fields"] if f["label"] not in frame.evaluate("document.body.innerText")]
        assert not missing, (t["id"], missing)
    frame.evaluate("()=>c.txOpen(c.state.txTemplates.find(t=>t.id==='scorebug'))")
    frame.get_by_label("First team", exact=True).fill("WOLVES")
    frame.wait_for_function("c.txScene.includes('WOLVES')")
    assert not frame.evaluate("c.state.txTplError")
    frame.get_by_label("First team", exact=True).fill("x" * 130)
    frame.wait_for_function("c.state.txTplError.includes('longer than 120')")
    frame.get_by_label("First team", exact=True).fill("WOLVES")
    frame.wait_for_function("!c.state.txTplError")
    page.wait_for_timeout(700)
    if len(sys.argv) > 1:
        page.screenshot(path=sys.argv[1].replace(".png", "-template.png"))
    frame.get_by_text("Place at the playhead", exact=True).click()
    page.wait_for_timeout(400)
    sent = {m: q for m, q in page.evaluate("calls")}
    assert sent["imk_motion_generate"]["params"] == dict(left="WOLVES", size="1280x720"), sent["imk_motion_generate"]
    assert (sent["imk_motion_place"]["transparent"], sent["imk_motion_place"]["track"], sent["imk_motion_place"]["scene_id"]) == (True, "__top", "sc1")
    if len(sys.argv) > 1:
        frame.evaluate("()=>{c.setPicked({fontFile:undefined,font:'Bungee',tanim:undefined,gradient:{stops:[[0,'#FFD400'],[1,'#FF0055']],angle:90}});c.seek(3)}")
        page.wait_for_timeout(400)
        page.screenshot(path=sys.argv[1])
    assert not errors, errors
    browser.close()
print("PASS text settings: any color, a color from the picture, a font of this PC, gradient, shadow, moving words, palettes, %d templates with pictures and fields" % len(GALLERY))
