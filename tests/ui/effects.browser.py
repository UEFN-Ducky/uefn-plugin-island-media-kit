"""The effect stack in the real panel, in a hidden Edge: adding, order, every setting, keyframes, presets and favorites.

Run: py -3 tests/ui/effects.browser.py [folder for screenshots]
"""
import json
import mimetypes
import struct
import sys
import zlib
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
SITE = "http://kit.test"
SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 else None


def png(w=320, h=180):
    """A picture with a bright spot, colored areas and fine lines, so every effect has something to change."""
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xffffffff)
    rows = bytearray()
    for y in range(h):
        rows.append(0)
        for x in range(w):
            spot = (x - 220) ** 2 + (y - 50) ** 2 < 500
            rows += bytes((250, 246, 230) if spot else (30, 30, 40) if x % 40 < 3 else (40 + x // 3, 90 + y // 2, 200 - x // 3))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(bytes(rows))) + chunk(b"IEND", b"")


CLIP = dict(speed=1, volume=1, muted=False, fadeIn=0, fadeOut=0, opacity=1, scale=1, x=0, y=0, rot=0, flip=False, fit="contain", exp=1, con=1, sat=1,
            temp=0, blend="source-over", effect="none", trans="none", transDur=.5, transOut="none", transOutDur=.5)
clips = [dict(CLIP, id="c%d" % i, mediaId="m0", track="V1", start=i * 5, **{"in": 0, "out": 5}) for i in range(3)]
clips[2]["effect"] = "panRight"
seq = dict(id="s1", name="Trailer 1", clips=clips, markers=[], inPt=None, outPt=None, vMode="trailer", target=24, ga={}, aspect="16:9",
           lanes=[dict(id="V1", main=True, hide=False, mute=False, lock=False)])
project = dict(id="p1", name="Test island", revision=4, vCur="A", policy={}, variants={}, thumbs=dict(vCur="A"),
               video=dict(seqCur="s1", seqs=[seq], media=[dict(id="m0", name="Pic", kind="image", asset_ref="a0", mime="image/png", w=320, h=180, duration=5, hue=48)]))
PNG = png()
LINKS = dict(a0=dict(url=SITE + "/media/a0.png", mime="image/png", size=len(PNG)))
PARENT = """<iframe id=p sandbox="allow-scripts" style="width:1500px;height:950px;border:0" src="/plugin-ui/island-media-kit/ui/index.html"></iframe><script>
const P=%s,L=%s;window.calls=[];window.kept={presets:[],favorites:[]};addEventListener('message',e=>{const m=e.data;if(!m?.method)return;const say=result=>e.source.postMessage({channel:'uefn-plugin-ui',id:m.id,ok:true,result},'*');
 if(m.method==='ui.confirm')return say({confirmed:true});if(m.method!=='plugin.call')return say(m.method==='theme.get'?{vars:{}}:{ok:true});const {method,params}=m.params;calls.push([method,params]);const saved=()=>say({ok:true,...kept});
 if(method==='imk_effect_saved')return saved();
 if(method==='imk_effect_preset_save'){kept.presets=[...kept.presets.filter(p=>p.name.toLowerCase()!==params.name.toLowerCase()),{name:params.name,fx:params.fx}];return saved()}
 if(method==='imk_effect_preset_delete'){kept.presets=kept.presets.filter(p=>p.name!==params.name);return saved()}
 if(method==='imk_effect_favorite'){kept.favorites=kept.favorites.filter(i=>i!==params.effect_id).concat(params.on?[params.effect_id]:[]);return saved()}
 if(method==='imk_project_list')return say({ok:true,items:[{id:P.id,name:P.name,updated:1,revision:4,summary:{}}]});
 if(method==='imk_project_open')return say({ok:true,item:P,links:L,missing:[],later:[],ingest:{}});
 if(method==='imk_project_get')return say({ok:true,item:P});
 if(method==='imk_asset_links')return say({ok:true,links:Object.fromEntries(params.asset_ids.filter(a=>L[a]).map(a=>[a,L[a]])),missing:[],thumbs:{}});
 say({ok:true,items:[],item:{...P,revision:5},revision:5})});</script>""" % (json.dumps(project), json.dumps(LINKS))
FIND = """() => { const r=document.getElementById('imk-root'),k=Object.keys(r).find(k=>k.startsWith('__reactContainer$'));
 let f=r[k].stateNode.current; while(f&&!(f.stateNode&&f.stateNode.renderVals))f=f.child; window.c=f.stateNode }"""
# Ducky's look, so a screenshot shows real colors.
THEME = """:root{--bg:#16181d;--bg-panel:#16181d;--bg-hover:#2a2e37;--bg-elevated:#23262e;--card:#1c1f26;--sidebar:#191c22;--fg:#e8eaf0;--fg-dim:#b4bac8;--fg-inverse:#ffffff;--muted:#838b9c;
--border:#333845;--border-light:#454c5c;--border-subtle:#282c36;--input-bg:#14161b;--btn-bg:#2a2e38;--accent:#4c8dff;--blue:#4c8dff;--blue-dim:#20304d;--purple:#a779ff;--purple-dim:#33284d;--green:#45c486;--green-dim:#1c3b2c;--amber:#f0b14a;--yellow:#f0d24a;--red:#f0616d;--red-dim:#4a2227;--font-ui:Segoe UI,sans-serif;--font-mono:Consolas,monospace}"""


def serve(route):
    path = route.request.url[len(SITE):].split("?")[0]
    cors = {"Access-Control-Allow-Origin": "*"}
    if path == "/":
        return route.fulfill(body=PARENT, content_type="text/html")
    if path.startswith("/media/"):
        return route.fulfill(body=PNG, content_type="image/png", headers=cors)
    file = ROOT / path.split("/plugin-ui/island-media-kit/")[-1]
    if "/plugin-ui/island-media-kit/" in path and file.is_file():
        return route.fulfill(body=file.read_bytes(), content_type=mimetypes.guess_type(file.name)[0] or "text/javascript", headers=cors)
    route.fulfill(status=200, body="", content_type="text/javascript")


# Every setting of every effect, set to another value, must change the picture at some moment; unchanged ones never do.
SETTINGS = """()=>{const W=320,H=180,len=4,pic=c.imgOf(c.md('m0')),cv=document.createElement('canvas');cv.width=W;cv.height=H;const x=cv.getContext('2d',{willReadFrequently:true});
 const shot=(fx,p)=>{x.setTransform(1,0,0,1,0,0);x.globalAlpha=1;x.globalCompositeOperation='source-over';x.filter='none';x.clearRect(0,0,W,H);x.drawImage(pic,0,0,W,H);IMKFx.run(x,fx,W,H,p,len);return x.getImageData(0,0,W,H).data};
 const apart=(a,b)=>{let n=0;for(let i=0;i<a.length;i++)if(Math.abs(a[i]-b[i])>1)n++;return n};
 const times=[0,.02,.1,.2,.26,.35,.5,.62,1.1,1.8,2.52,3,3.9],bare={},dead=[],unsteady=[],still=[];
 const need={shake:{amount:3,rotation:3},glow:{threshold:.5,intensity:1},vapor:{},flash:{},glitch:{chance:80,shift:5,split:1},crash:{},dust:{amount:100,size:1.5,scratches:3},tape:{jitter:1,tear:10,drops:6,comb:.5},signal:{chance:80,size:1},blocks:{chance:60,shift:15}};
 const more={'glow.protect':{intensity:2,threshold:.2},'flash.cap':{},'flash.calm':{strength:90},'tiltShift.px':{shape:'circle'},'timecode.back':{plate:90},'badge.back':{plate:90},'redact.strength':{how:'blur'}};let count=0;
 // A shadow only shows around a picture that does not fill the frame.
 for(const d of IMKFx.LIST.filter(d=>d.id!=='shadow')){const base=params=>[{id:d.id,seed:5,params}],own=need[d.id]||{};
  if(!times.some(p=>apart(shot(base(own),p),shot([],p))))still.push(d.id);
  for(const p of times){const a=shot(base(own),p);shot(base(own),times[(times.indexOf(p)+5)%times.length]);if(apart(a,shot(base(own),p)))unsteady.push(d.id+'@'+p)}
  for(const s of d.params){count++;const from={...own,...(more[d.id+'.'+s.key]||{})},was=from[s.key]!==undefined?from[s.key]:s.def;
   const others=s.kind==='num'?[s.lo,s.hi,(s.lo+s.hi)/2,s.lo+(s.hi-s.lo)*.37]:s.kind==='choice'?s.options.map(o=>o[0]):['var(--red)','var(--green)'];
   if(!others.some(v=>v!==was&&times.some(p=>apart(shot(base({...from,[s.key]:v}),p),shot(base(from),p)))))dead.push(d.id+'.'+s.key)}
  if(d.seeded&&!times.some(p=>apart(shot([{id:d.id,seed:5,params:own}],p),shot([{id:d.id,seed:6,params:own}],p))))dead.push(d.id+'.seed')}
 const mid=(m,p)=>shot([{id:'bw',mix:m}],p),half=mid(.5,1),none=mid(0,1),full=mid(1,1);let mixOff=0;for(let i=0;i<half.length;i+=4)mixOff=Math.max(mixOff,Math.abs(half[i]-(none[i]+full[i])/2));
 const A={id:'pixelate',params:{size:12}},B={id:'grain',seed:2,params:{strength:60}};
 return{count,dead,unsteady,still,mixOff,order:apart(shot([A,B],1),shot([B,A],1)),off:apart(shot([{id:'bw',on:false}],1),none),windowed:[.5,1.5,2.5].map(p=>apart(shot([{id:'bw',start:1,end:2}],p),shot([],p))>0),
  keyed:[0,1,2].map(p=>IMKFx.values({id:'blur',anim:[{t:0,radius:0},{t:2,radius:4,ease:'linear'}]},p).radius),unknown:apart(shot([{id:'fromTheFuture'}],1),none)}}"""
FX = "c.state.clips.find(q=>q.id==='%s').fx"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, channel="msedge", args=["--disable-features=IsolateSandboxedIframes", "--disable-site-isolation-trials"])
    page = browser.new_page(viewport=dict(width=1500, height=950))
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "Island Media Kit" in m.text else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("**/*", serve)
    page.goto(SITE + "/")
    f = page.frames[1]
    f.wait_for_function("document.body.innerText.includes('Test island')")
    f.add_style_tag(content=THEME)
    f.evaluate(FIND)
    f.evaluate("()=>{c.openProject(c.state.projects[0])}")
    f.wait_for_function("c.state.pid==='p1'&&!c.state.projectLoading")
    f.evaluate("()=>new Promise(r=>c.setState({tab:'video',sel:['c0'],rOpen:true,rTab:'effects',lOpen:true,lTab:'effects',t:1},r))")
    f.wait_for_function("(i=>i&&i.complete&&i.naturalWidth)(c.imgOf(c.md('m0')))")

    label = lambda text: f.get_by_label(text, exact=True)

    def seek(t):
        f.evaluate("t=>c.seek(t)", t)
        f.wait_for_function("t=>c.state.t===t", arg=t)
        f.evaluate("()=>new Promise(r=>c.setState({},r))")

    def comes(get, want, what=""):
        """The panel can need a moment after a key press on a busy PC."""
        for _ in range(100):
            if get() == want:
                return
            page.wait_for_timeout(50)
        raise AssertionError((what, get(), want))
    second = lambda: f.evaluate(FX % "c0")[1]

    def enter(field, text):
        """Like a person: into the field first, then the text, then Enter. All in one moment loses the text."""
        field.focus()
        f.wait_for_function("!!c.state.numEdit")
        page.wait_for_timeout(30)
        field.fill(text)
        f.wait_for_function("t=>c.state.numEdit&&c.state.numEdit.text===t", arg=text)
        field.press("Enter")
        f.wait_for_function("!c.state.numEdit")
    r = f.evaluate(SETTINGS)
    assert not r["dead"], "settings that change nothing: %s" % r["dead"]
    assert not r["still"] and not r["unsteady"], (r["still"], r["unsteady"])
    assert r["mixOff"] <= 2 and r["order"] > 1000 and r["off"] == 0 and r["unknown"] == 0, r
    assert r["windowed"] == [False, True, False] and r["keyed"] == [0, 2, 4], r
    assert f.evaluate("EFFECTS.filter(e=>e[0]!=='none'&&!IMKFx.fromOld(e[0])).length") == 0, "every older effect opens as one with settings"

    # Search, categories, pictures and favorites.
    tiles = f.locator("[data-fx-tile]")
    assert tiles.count() == f.evaluate("IMKFx.LIST.length+IMKFx.RECIPES.length")
    f.wait_for_function("[...document.querySelectorAll('[data-fx-tile]>div')].every(e=>e.style.backgroundImage.includes('data:image/jpeg'))")
    assert f.evaluate("new Set([...document.querySelectorAll('[data-fx-tile]>div')].map(e=>e.style.backgroundImage)).size") >= 70, "each effect shows its own picture"
    label("Search effects").fill("bloom")
    assert [t.get_attribute("data-fx-tile") for t in tiles.all()] == ["Glow", "Dream"]
    label("Add to favorites").first.click()
    label("Search effects").fill("")
    f.get_by_title("Favorites", exact=True).click()
    assert tiles.count() == 1 and page.evaluate("kept.favorites") == ["glow"]
    f.get_by_title("Camera", exact=True).click()
    assert tiles.count() == f.evaluate("IMKFx.LIST.concat(IMKFx.RECIPES).filter(d=>d.group==='camera').length") == 10
    f.locator("[data-fx-tile='Camera shake']").hover(position=dict(x=90, y=20))
    assert f.evaluate("c.state.fxHover.key") == "shake"
    f.get_by_title("All", exact=True).click()

    # A ready-made stack arrives as its effects, and one undo takes it away.
    f.locator("[data-fx-tile='Old film']").click()
    assert [e["id"] for e in f.evaluate(FX % "c0")] == ["filmic", "shake", "dust", "grain"]
    f.evaluate("()=>c.undo()")
    f.wait_for_function("!(%s||[]).length" % (FX % "c0"))
    f.evaluate("()=>new Promise(r=>c.setState({sel:['c0']},r))")

    # A stack: added in order, dragged, switched off, duplicated, undone.
    for name in ("Camera shake", "Flash", "Black & white"):
        f.locator("[data-fx-tile='%s']" % name).click()
    ids = lambda clip="c0": f.evaluate("(%s||[]).map(e=>e.id)" % (FX % clip))
    assert ids() == ["shake", "flash", "bw"]
    page.wait_for_timeout(400)  # the row that was open folds away first
    grip, first = label("Move Black & white").bounding_box(), f.locator("[data-fx-row='0']").bounding_box()
    page.mouse.move(grip["x"] + 8, grip["y"] + 8)
    page.mouse.down()
    page.mouse.move(first["x"] + 40, first["y"] + 20, steps=4)
    page.mouse.move(first["x"] + 40, first["y"] + 3, steps=2)
    page.mouse.up()
    assert ids() == ["bw", "shake", "flash"], ids()
    label("Move Black & white").press("ArrowDown")
    comes(ids, ["shake", "bw", "flash"])
    label("Turn off Black & white").click()
    assert f.evaluate(FX % "c0")[1] == dict(id="bw", on=False)
    label("Turn on Black & white").click()
    assert f.evaluate(FX % "c0")[1] == dict(id="bw"), "a value at its default is not stored"
    label("Duplicate Flash").click()
    assert ids() == ["shake", "bw", "flash", "flash"]
    f.evaluate("()=>c.undo()")
    f.wait_for_function("(%s||[]).length===3" % (FX % "c0"))
    f.evaluate("()=>new Promise(r=>c.setState({sel:['c0'],fxOpen:{clip:'c0',i:1}},r))")

    # A slider, a typed value and a mix show in the preview at once.
    look = lambda: f.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>{const cv=c.canvasRef.current,d=cv.getContext('2d').getImageData(0,0,cv.width,cv.height).data;let n=0;for(let i=0;i<d.length;i+=40)n=(n*31+d[i])%1000000007;r(n)})))")
    before = look()
    label("Strength slider").evaluate("e=>{const set=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;set.call(e,'30');e.dispatchEvent(new Event('input',{bubbles:true}))}")
    comes(second, dict(id="bw", params=dict(amount=30)))
    after = look()
    assert before != after, "the preview follows a slider"
    field = label("Mix")
    enter(field, "250")
    assert "mix" not in f.evaluate(FX % "c0")[1], "held at 100 %"
    enter(field, "40")
    f.wait_for_function("%s[1].mix===.4" % (FX % "c0"))
    assert look() != after

    # Dragging on a number is one step in the history; Escape gives the stack back; Before shows the clip without effects.
    page.wait_for_timeout(700)
    f.evaluate("()=>c.commitHistory()")
    kept, steps = f.evaluate(FX % "c0"), f.evaluate("c.hist().list.length")
    box = label("Contrast").bounding_box()
    page.mouse.move(box["x"] + 20, box["y"] + 8)
    page.mouse.down()
    page.mouse.move(box["x"] + 60, box["y"] + 8, steps=8)
    assert f.evaluate(FX % "c0")[1]["params"]["contrast"] > 120
    page.keyboard.press("Escape")
    page.mouse.up()
    assert f.evaluate(FX % "c0") == kept and f.evaluate("c.hist().list.length") == steps
    page.mouse.move(box["x"] + 20, box["y"] + 8)
    page.mouse.down()
    page.mouse.move(box["x"] + 60, box["y"] + 8, steps=8)
    page.mouse.up()
    assert f.evaluate("c.hist().list.length") == steps + 1
    label("Contrast").dblclick()
    assert f.evaluate(FX % "c0") == kept, "a double click resets"
    shown = look()
    f.evaluate("()=>c.compare(true)")
    assert look() != shown
    f.evaluate("()=>c.compare(false)")
    assert look() == shown

    # Keyframes: two values, the curve between them, and a key that is taken away again.
    label("Animate: add a keyframe at the playhead: Strength").click()
    seek(3)
    strength = label("Strength")
    enter(strength, "90")
    comes(lambda: second().get("anim"), [dict(t=1, amount=30, ease="inOut"), dict(t=3, amount=90, ease="inOut")])
    assert f.locator("[data-fx-key]").count() == 2
    seek(2)
    comes(strength.input_value, "60%")
    if SHOTS:
        SHOTS.mkdir(parents=True, exist_ok=True)
        page.wait_for_timeout(300)
        page.screenshot(path=str(SHOTS / "effect-stack-keyframes.png"))
    f.locator("[data-fx-key]").first.click()
    label("Into this key").select_option("linear")
    label("Remove this keyframe: Strength").click()
    seek(3)
    label("Remove this keyframe: Strength").click()
    comes(second, dict(id="bw", mix=.4, params=dict(amount=90)), "the last key leaves its value")
    enter(label("Until"), "2")
    comes(lambda: second().get("end"), 2)

    # The example: save Impact, use it on another clip, take one part out, keep the first clip as it is.
    label("Preset name").fill("Impact")
    f.get_by_role("button", name="Save", exact=True).last.click()
    f.wait_for_function("(c.state.fxPresets||[]).length===1")
    f.evaluate("()=>new Promise(r=>c.setState({sel:['c1']},r))")
    f.get_by_title("Your presets").click()
    f.locator("[data-fx-tile='Impact']").click()
    stored = f.evaluate(FX % "c0")
    assert f.evaluate(FX % "c1") == stored
    label("Remove Flash").click()
    assert ids("c1") == ["shake", "bw"] and f.evaluate(FX % "c0") == stored
    label("Delete this preset").click()
    f.wait_for_function("(c.state.fxPresets||[]).length===0")
    assert len(ids("c1")) == 2

    # A clip from before stacks keeps its effect until it is opened as one with settings.
    f.evaluate("()=>new Promise(r=>c.setState({sel:['c2'],t:11},r))")
    assert f.evaluate("c.state.clips[2].effect") == "panRight" and not ids("c2")
    f.get_by_role("button", name="Get settings").click()
    assert f.evaluate("[c.state.clips[2].effect,c.state.clips[2].fx]") == ["none", [dict(id="pan", params=dict(way="right"))]]
    label("Remove Pan").click()
    assert f.evaluate("'fx' in c.state.clips[2]") is False
    if SHOTS:
        f.evaluate("()=>new Promise(r=>c.setState({sel:['c0'],t:.05,fxGroup:'all',fxOpen:{clip:'c0',i:0}},r))")
        page.wait_for_timeout(500)
        page.screenshot(path=str(SHOTS / "effect-library.png"))
    ms = f.evaluate("async()=>{let sum=0;for(let i=0;i<40;i++){const t=performance.now();await new Promise(r=>c.setState({hoverT:i/10},r));sum+=performance.now()-t}return sum/40}")
    assert ms < 12, "moving over the timeline costs %.1f ms a move" % ms
    assert not errors, errors
    browser.close()
print("PASS effects: %d settings each change the picture, seeking equals playing, order, mix, keyframes, presets, favorites, older effects (%.1f ms per move)" % (r["count"], ms))
