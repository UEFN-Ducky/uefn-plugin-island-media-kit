"""The real panel in a hidden Edge with a small made-up host: opening, redraws, handlers, exits and typed values.

Run: py -3 tests/ui/panel-speed.browser.py
"""
import base64
import json
import mimetypes
import struct
import time
import zlib
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
SITE = "http://kit.test"


def png(w=32, h=18):
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xffffffff)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress((b"\0" + b"\x40\x80\xc0" * w) * h)) + chunk(b"IEND", b"")


CLIP = dict(speed=1, volume=1, muted=False, fadeIn=0, fadeOut=0, opacity=1, scale=1, x=0, y=0, rot=0, flip=False, fit="contain", exp=1, con=1, sat=1,
            temp=0, blend="source-over", effect="none", trans="none", transDur=.5, transOut="none", transOutDur=.5)
clips = [dict(CLIP, id="c%d" % i, mediaId="m%d" % (i % 5), track="V1", start=i * 5, **{"in": 0, "out": 5}) for i in range(40)]
seq = dict(id="s1", name="Trailer 1", clips=clips, markers=[], inPt=None, outPt=None, vMode="trailer", target=24, ga={}, aspect="16:9",
           lanes=[dict(id="V1", main=True, hide=False, mute=False, lock=False)])
project = dict(id="p1", name="Test island", revision=4, vCur="A", policy={}, variants={}, thumbs=dict(vCur="A", src=dict(asset_ref="art"), box=dict(x=.2, y=.6, w=.5, h=.2)),
               video=dict(seqCur="s1", seqs=[seq], media=[dict(id="m%d" % i, name="Pic %d" % i, kind="image" if i else "video", asset_ref="a%d" % i, mime="image/png", w=32, h=18, duration=5, hue=48) for i in range(5)]))
LINKS = {a: dict(url=SITE + "/media/%s.png" % a, mime="image/png", size=len(png())) for a in ["art"] + ["a%d" % i for i in range(5)]}
PARENT = """<iframe id=p sandbox="allow-scripts" style="width:1500px;height:950px;border:0" src="/plugin-ui/island-media-kit/ui/index.html"></iframe><script>
const P=%s,L=%s;window.calls=[];addEventListener('message',e=>{const m=e.data;if(!m?.method)return;const say=result=>e.source.postMessage({channel:'uefn-plugin-ui',id:m.id,ok:true,result},'*');
 if(m.method!=='plugin.call')return say(m.method==='theme.get'?{vars:{}}:{ok:true});const {method,params}=m.params;calls.push(method);
 if(method==='imk_project_list')return say({ok:true,items:[{id:P.id,name:P.name,updated:1,revision:4,summary:{}}]});
 if(method==='imk_project_open')return say({ok:true,item:P,links:L,missing:[],later:[],ingest:{}});
 if(method==='imk_project_get')return say({ok:true,item:P});
 if(method==='imk_asset_links')return say({ok:true,links:Object.fromEntries(params.asset_ids.filter(a=>L[a]).map(a=>[a,L[a]])),missing:[],thumbs:{}});
 if(method==='imk_asset_bundle')return say({ok:true,items:[],skipped:params.asset_ids,remaining:[]});
 say({ok:true,items:[],item:{...P,revision:5},revision:5})});</script>""" % (json.dumps(project), json.dumps(LINKS))
FIND = """() => { const r=document.getElementById('imk-root'),k=Object.keys(r).find(k=>k.startsWith('__reactContainer$'));
 let f=r[k].stateNode.current; while(f&&!(f.stateNode&&f.stateNode.renderVals))f=f.child; window.c=f.stateNode }"""


def serve(route):
    path = route.request.url[len(SITE):].split("?")[0]
    cors = {"Access-Control-Allow-Origin": "*"}
    if path == "/":
        return route.fulfill(body=PARENT, content_type="text/html")
    if path.startswith("/media/"):
        return route.fulfill(body=png(), content_type="image/png", headers=cors) if serve.reachable else route.abort()
    file = ROOT / path.split("/plugin-ui/island-media-kit/")[-1]
    if "/plugin-ui/island-media-kit/" in path and file.is_file():
        return route.fulfill(body=file.read_bytes(), content_type=mimetypes.guess_type(file.name)[0] or "text/javascript", headers=cors)
    route.fulfill(status=200, body="", content_type="text/javascript")


def panel(browser, reachable=True):
    serve.reachable = reachable
    page = browser.new_page(viewport=dict(width=1500, height=950))
    page.route("**/*", serve)
    page.goto(SITE + "/")
    frame = page.frames[1]
    frame.wait_for_function("document.body.innerText.includes('Test island')")
    frame.evaluate(FIND)
    page.evaluate("calls.length=0")
    frame.evaluate("()=>{c.openProject(c.state.projects[0])}")
    frame.wait_for_function("c.state.pid==='p1'&&!c.state.projectLoading")
    return page, frame


ENGINE = """src=>{const keep=IMKTemplate,tpl=IMK_TEMPLATE;
 window.IMK_TEMPLATE='<div><sc-if value="{{ !name }}"><b>none</b></sc-if><sc-for list="{{ rows }}" as="r"><p><i>{{ r.label }}</i><sc-for list="{{ r.kids }}" as="k"><button sc-camel-on-click="{{ k.go }}">{{ k.t }}</button></sc-for></p></sc-for><u style="color:red;left:{{ x }}">{{ name }}</u></div>';
 (new Function(src))();const T=IMKTemplate;T.nodeCount;window.IMKTemplate=keep;window.IMK_TEMPLATE=tpl;
 const host=document.createElement('div');document.body.append(host);const root=ReactDOM.createRoot(host),hits=[],me={};
 class View extends React.Component{render(){return T.render(this.props.v,me)}}
 const show=v=>ReactDOM.flushSync(()=>root.render(React.createElement(View,{v})));
 const vals=(n,extra)=>({name:'a',x:'1px',rows:[0,1].map(i=>({label:'L'+i,kids:[0,1].map(j=>({t:'B'+i+j,go:()=>hits.push(n+':'+i+j)}))})),...extra});
 show(vals(1));const first=host.querySelector('button'),changes=[];new MutationObserver(l=>changes.push(...l)).observe(host,{subtree:true,childList:true,attributes:true,characterData:true});
 show(vals(2));host.querySelectorAll('button')[3].click();
 return new Promise(r=>setTimeout(()=>{const quiet=changes.length;show(vals(3,{x:'9px',name:'b'}));setTimeout(()=>{const moved=changes.length-quiet;show(vals(4,{name:''}));
   r({hits,quiet,moved,same:first===host.querySelector('button'),none:!!host.querySelector('b'),left:host.querySelector('u').style.left})},20)},20))}"""

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, channel="msedge", args=["--disable-features=IsolateSandboxedIframes", "--disable-site-isolation-trials"])
    page, frame = panel(browser)
    calls = page.evaluate("calls")
    assert calls.count("imk_project_open") == 1 and "imk_asset_get" not in calls and "imk_asset_bundle" not in calls, calls
    assert frame.evaluate("c.state.src") == LINKS["art"]["url"] and frame.evaluate("c.md('m2').url") == LINKS["a2"]["url"]

    r = frame.evaluate(ENGINE, (ROOT / "ui/interpreter.js").read_text(encoding="utf-8"))
    assert r["quiet"] == 0, "the same data touches nothing on the page"
    assert r["hits"] == ["2:11"], "a row that was not redrawn still calls the newest handler: %s" % r["hits"]
    assert r["same"] and 1 <= r["moved"] <= 3 and r["none"], r

    frame.evaluate("()=>new Promise(r=>c.setState({tab:'video',sel:['c0'],rOpen:true,rTab:'speed'},r))")
    page.wait_for_timeout(400)
    ms = frame.evaluate("async()=>{let sum=0;for(let i=0;i<40;i++){const t=performance.now();await new Promise(r=>c.setState({hoverT:i/10},r));sum+=performance.now()-t}return sum/40}")
    assert ms < 12, "moving over the timeline costs %.1f ms a move" % ms

    # Leaving: the menu stays for its way out, then it is gone.
    frame.evaluate("()=>new Promise(r=>c.setState({menuOpen:true},r))")
    assert frame.locator("[data-anim=menu]").count() == 1
    frame.evaluate("()=>new Promise(r=>c.setState({menuOpen:false},r))")
    assert frame.locator(".imk-leave[data-anim=menu]").count() == 1
    page.wait_for_timeout(350)
    assert frame.locator("[data-anim=menu]").count() == 0

    # Typed values go past the slider; a wrong one is held at the real end; Escape changes nothing.
    field = frame.get_by_label("Speed", exact=True)
    for text, want in (("250", 2.5), ("8x", 8), ("16000", 100), ("abc", 100), ("100", 1)):
        field.click()
        field.fill(text)
        field.press("Enter")
        assert abs(frame.evaluate("c.state.clips.find(q=>q.id==='c0').speed") - want) < 1e-9, (text, frame.evaluate("c.state.clips[0].speed"))
    field.click()
    field.fill("300")
    field.press("Escape")
    assert frame.evaluate("c.state.clips.find(q=>q.id==='c0').speed") == 1
    field.click()
    field.press("ArrowUp")
    assert abs(frame.evaluate("c.state.clips.find(q=>q.id==='c0').speed") - 1.05) < 1e-9
    page.close()

    # A window that can't reach the links (a phone) uses the old calls instead of showing broken pictures.
    page, frame = panel(browser, reachable=False)
    page.wait_for_timeout(200)
    assert "imk_asset_bundle" in page.evaluate("calls") and not str(frame.evaluate("c.state.src")).startswith("http")
    browser.close()
print("PASS panel: one-call open with direct links, unchanged blocks untouched with fresh handlers (%.1f ms per move), menus leave, typed values past the sliders, fallback without links" % ms)
