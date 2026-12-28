"""The comparison of versions in the real panel (hidden Edge): four formats of one video play a real recording together.

Run: py -3 tests/ui/versions.browser.py [picture.png]
"""
import base64
import json
import mimetypes
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
SITE = "http://kit.test"
CLIP = dict(speed=1, volume=1, muted=False, fadeIn=0, fadeOut=0, opacity=1, scale=1, x=0, y=0, rot=0, flip=False, fit="contain", exp=1, con=1, sat=1,
            temp=0, blend="source-over", effect="none", trans="none", transDur=.5, transOut="none", transOutDur=.5)
lane = dict(main=True, hide=False, mute=False, lock=False)
seq = dict(id="s1", name="Trailer 1", markers=[], inPt=None, outPt=None, vMode="trailer", target=24, ga={}, aspect="16:9", lanes=[dict(lane, id="T", main=False), dict(lane, id="V1")],
           clips=[dict(CLIP, id="a", mediaId="m0", track="V1", start=0, **{"in": 0, "out": 3}),
                  dict(CLIP, id="t", kind="text", text="SKY RUSH", font="Bungee", weight=400, size=90, color="var(--fg-inverse)", ty=.5, track="T", start=0, **{"in": 0, "out": 3})])
project = dict(id="p1", name="Test island", revision=4, vCur="A", policy={}, variants={}, thumbs=dict(vCur="A"),
               video=dict(seqCur="s1", seqs=[seq], media=[dict(id="m0", name="Run", kind="video", asset_ref="a0", w=640, h=360, duration=4, hue=48)]))
PARENT = """<iframe id=p sandbox="allow-scripts" style="width:1500px;height:950px;border:0" src="/plugin-ui/island-media-kit/ui/index.html"></iframe><script>
const P=%s;window.saved=[];addEventListener('message',e=>{const m=e.data;if(!m?.method)return;const say=result=>e.source.postMessage({channel:'uefn-plugin-ui',id:m.id,ok:true,result},'*');
 if(m.method!=='plugin.call')return say(m.method==='theme.get'?{vars:{'--bg':'#0c0e12','--bg-panel':'#14171d','--sidebar':'#101318','--card':'#191d24','--bg-hover':'#252b35','--btn-bg':'#232833','--fg':'#eef1f5','--fg-dim':'#b4bbc6','--fg-inverse':'#ffffff','--muted':'#8a93a1','--border':'#2c323d','--border-light':'#3a4250','--border-subtle':'#20252e','--accent':'#3f7cff','--red':'#e5484d','--font-ui':'Segoe UI, sans-serif','--font-mono':'Consolas, monospace'}}:{ok:true});const {method,params}=m.params;
 if(method==='imk_project_list')return say({ok:true,items:[{id:P.id,name:P.name,updated:1,revision:4,summary:{}}]});
 if(method==='imk_project_open')return say({ok:true,item:P,links:{},missing:[],later:[],ingest:{}});
 if(method==='imk_project_save'){saved.push(params.fields.video.seqs);P.video=params.fields.video;P.revision++;return say({ok:true,item:P,revision:P.revision})}
 if(method==='imk_version_preview')return say({ok:true,revision:P.revision,items:[{format:'9:16',changes:2,conflicts:1,own:1,rows:[{kind:'update',part:'cuts',name:'Run'},{kind:'add',part:'cuts',name:'Jump'},{kind:'conflict',part:'look',name:'Run',why:'Changed in the main video and here'},{kind:'own',part:'titles',name:'SKY RUSH'}]},{format:'1:1',changes:2,conflicts:0,own:0,rows:[{kind:'update',part:'cuts',name:'Run'},{kind:'add',part:'cuts',name:'Jump'}]}]});
 if(method==='imk_project_get')return say({ok:true,item:P});
 say({ok:true,items:[],item:P,revision:P.revision})});</script>""" % json.dumps(project)
FIND = """() => { const r=document.getElementById('imk-root'),k=Object.keys(r).find(k=>k.startsWith('__reactContainer$'));
 let f=r[k].stateNode.current; while(f&&!(f.stateNode&&f.stateNode.renderVals))f=f.child; window.c=f.stateNode }"""
RECORD = """async b64=>{const url=URL.createObjectURL(new Blob([Uint8Array.from(atob(b64),c=>c.charCodeAt(0))],{type:'video/webm'}));await new Promise(d=>c.setState(s=>({media:s.media.map(m=>({...m,url,asset_ref:'a0'}))}),d))}"""
GREYS = """()=>[...document.querySelectorAll('[data-version] canvas')].map(cv=>cv.getContext('2d').getImageData(cv.width/2|0,cv.height*.4|0,1,1).data[0])"""


def recording():
    """Four seconds whose grey level is their time (about 52 levels a second): the colour shows which moment is drawn."""
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "grey.webm"
        subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "color=gray:s=640x360:r=30:d=4", "-vf", "geq=lum='60+T*45':cb=128:cr=128",
                        "-c:v", "libvpx-vp9", "-pix_fmt", "yuv420p", "-g", "15", "-deadline", "realtime", "-cpu-used", "8", str(out)], check=True)
        return base64.b64encode(out.read_bytes()).decode()


def serve(route):
    path = route.request.url[len(SITE):].split("?")[0] if route.request.url.startswith(SITE) else ""
    if path == "/":
        return route.fulfill(body=PARENT, content_type="text/html")
    file = ROOT / path.split("/plugin-ui/island-media-kit/")[-1]
    if "/plugin-ui/island-media-kit/" in path and file.is_file():
        return route.fulfill(body=file.read_bytes(), content_type=mimetypes.guess_type(file.name)[0] or "text/javascript", headers={"Access-Control-Allow-Origin": "*"})
    route.fulfill(status=200, body="", content_type="text/javascript")


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, channel="msedge", args=["--disable-features=IsolateSandboxedIframes", "--disable-site-isolation-trials", "--autoplay-policy=no-user-gesture-required"])
    page = browser.new_page(viewport=dict(width=1500, height=950))
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "RANGE_NOT_SATISFIABLE" not in m.text else None)  # the browser probing past the end of a blob video
    page.route("**/*", serve)
    page.goto(SITE + "/")
    frame = page.frames[1]
    frame.wait_for_function("document.body.innerText.includes('Test island')")
    frame.evaluate(FIND)
    frame.evaluate("()=>{c.openProject(c.state.projects[0])}")
    frame.wait_for_function("c.state.pid==='p1'&&!c.state.projectLoading")
    frame.evaluate("()=>new Promise(r=>c.setState({tab:'video'},r))")
    frame.evaluate(RECORD, recording())
    frame.get_by_role("button", name="Versions").click()
    for label in ("+ 9:16", "+ 1:1", "+ 4:5"):
        frame.get_by_role("button", name=label).click()
    frame.wait_for_function("document.querySelectorAll('[data-version] canvas').length===4")
    frame.wait_for_function("(%s)().every(g=>g>40)" % GREYS, timeout=10000)

    sizes = frame.evaluate("[...document.querySelectorAll('[data-version] canvas')].map(e=>{const r=e.getBoundingClientRect();return [r.width,r.height]})")
    assert max(h for _, h in sizes) - min(h for _, h in sizes) < 3 and min(w for w, _ in sizes) > 120, "the formats stand at one height: %s" % sizes

    page.wait_for_timeout(400)
    start = frame.evaluate(GREYS)
    page.keyboard.press("Space")
    samples = []
    for _ in range(6):
        page.wait_for_timeout(250)
        samples.append(frame.evaluate(GREYS))
    assert samples[-1][0] > start[0] + 25, "they play: %s then %s" % (start, samples)
    # One player for all of them. It runs on while a hidden browser without a graphics card draws four pictures, so they may be 0.3 s apart here.
    assert frame.evaluate("new Set([...c.vrPlayers.rows.values()].map(r=>r.w.pool.a)).size===1&&c.vrPlayers.shared.size===1")
    assert all(max(s) - min(s) <= 16 for s in samples), "they stay together: %s" % samples
    page.keyboard.press("Space")
    page.wait_for_timeout(500)
    still = frame.evaluate(GREYS)
    assert max(still) - min(still) <= 2, "paused, all show the same moment: %s" % still

    # Captions are in the picture of every version that has them, and gone with their track.
    white = """()=>[...document.querySelectorAll('[data-version] canvas')].map(cv=>{const W=cv.width,H=cv.height,d=cv.getContext('2d').getImageData(0,H*.75|0,W,H*.2|0).data;let n=0;for(let i=0;i<d.length;i+=4)if(d[i]>240&&d[i+1]>240)n++;return n})"""
    show = "on=>new Promise(r=>c.setState(s=>({seqs:s.seqs.map(q=>({...q,captions:on?{tracks:[{id:'k',name:'Captions',kind:'import',show:true,style:{},cues:[{id:'u',at:0,to:4000,text:'Jump now',w:[0,500]}]}]}:undefined}))}),r))"
    frame.wait_for_function("IMK.fontsReady")
    before = frame.evaluate(white)
    frame.evaluate(show, True)
    page.wait_for_timeout(400)
    captioned = frame.evaluate(white)
    assert all(b > a + 300 for a, b in zip(before, captioned)), "the captions show: %s then %s" % (before, captioned)
    frame.evaluate(show, False)
    page.wait_for_timeout(400)
    assert frame.evaluate(white) == before, "without the track they are gone"

    # Marking what stays in, with the mouse on the main video.
    frame.get_by_role("button", name="Mark what stays in").click()
    r = frame.locator("[data-pin]").bounding_box()
    page.mouse.move(r["x"] + r["width"] * .7, r["y"] + r["height"] * .1)
    page.mouse.down()
    page.mouse.move(r["x"] + r["width"] * .8, r["y"] + r["height"] * .2)
    page.mouse.move(r["x"] + r["width"] * .9, r["y"] + r["height"] * .3)
    page.mouse.up()
    box = frame.evaluate("c.state.clips.find(q=>q.id==='a').keep[0].keys[0].box")
    assert all(abs(a - b) < .01 for a, b in zip(box, (.7, .1, .2, .2))), box
    assert frame.locator("[data-box]").count() == 1

    # A layout as the framing makes it: the whole picture over a darker copy of itself, in one version only.
    frame.evaluate("()=>new Promise(r=>c.setState(s=>({seqs:s.seqs.map(q=>q.aspect==='9:16'?{...q,clips:q.clips.map(k=>k.id==='a'?{...k,layout:{kind:'full',ground:true,panes:[{src:[0,0,1,1],dst:[0,.3418,1,.3164]}]}}:k)}:q)}),r))")
    page.wait_for_timeout(300)
    inside, ground = frame.evaluate("(()=>{const cv=document.querySelector(\"[data-version='9:16'] canvas\"),x=cv.getContext('2d');return[.4,.1].map(y=>x.getImageData(360,1280*y|0,1,1).data[0])})()")
    assert abs(inside - still[0]) <= 3 and abs(ground - still[0] * .6) < 8, (still[0], inside, ground)

    frame.get_by_role("button", name="TikTok").click()
    frame.get_by_role("button", name="Titles follows the main video").nth(0).click()
    assert frame.locator("[data-version='9:16'] [data-zone]").count() == 3 and frame.locator("[data-version='16:9'] [data-zone]").count() == 0
    frame.get_by_role("button", name="Update versions").click()
    frame.wait_for_function("document.body.innerText.includes('4 changes to bring over · 1 to decide')", timeout=15000)
    if len(sys.argv) > 1:
        page.wait_for_timeout(300)
        page.screenshot(path=sys.argv[1])
    page.wait_for_function("saved.length&&saved.at(-1).length===4&&saved.at(-1)[1].version.states.titles==='override'", timeout=10000)
    page.keyboard.press("Escape")
    frame.wait_for_function("!document.querySelector('[data-version]')")
    assert frame.evaluate("c.vrPlayers===null&&c.state.seqCur==='s1'") and not errors, errors
    browser.close()
print("PASS versions: four formats at one height play a real recording together (greys %s), safe area and follow state shown, saved, closed clean" % samples)
