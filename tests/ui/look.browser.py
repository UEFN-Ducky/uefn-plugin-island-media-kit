"""The panel as it stands inside Ducky (hidden Edge): with the app's shared style sheet on the page and a theme that has
dark words on its accent colour. Nothing is squeezed, crooked, cut or on top of another, the panel fits a narrow
window, and white in a video stays white.

Run: py -3 tests/ui/look.browser.py [folder for screenshots, or -] [checks to run]
"""
import importlib.util
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("timeline_browser", Path(__file__).with_name("timeline.browser.py"))
tb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tb)
DARK_WORDS = ":root{--accent:#f8a800;--fg-inverse:#0a0a0a;--bg:#0a0a0a;--card:#1c1c1c;--radius-sm:6px;--font-ui:'Segoe UI',sans-serif;--font-ui-size:13px;--font-mono:Consolas,monospace;--font-mono-size:12px}"
CROOKED = r"""()=>{const out=[],R=e=>e.getBoundingClientRect(),name=e=>(e.title||e.getAttribute('aria-label')||e.innerText||e.tagName).trim().replace(/\s+/g,' ').slice(0,40);
 const seen=e=>{const s=getComputedStyle(e),r=R(e);if(s.visibility==='hidden'||+s.opacity===0||r.width<2||r.height<2)return null;let b={l:Math.max(0,r.left),t:Math.max(0,r.top),r:Math.min(innerWidth,r.right),b:Math.min(innerHeight,r.bottom)};
  for(let p=e.parentElement;p;p=p.parentElement){const q=getComputedStyle(p);if(q.overflowX!=='visible'||q.overflowY!=='visible'){const z=R(p);b={l:Math.max(b.l,z.left),t:Math.max(b.t,z.top),r:Math.min(b.r,z.right),b:Math.min(b.b,z.bottom)}}}return b.r-b.l>2&&b.b-b.t>2?b:null};
 const all=[...document.querySelectorAll('#imk-root *')].filter(e=>!(e instanceof SVGElement)).map(e=>[e,seen(e)]).filter(q=>q[1]),px=v=>/^[\d.]+px$/.test(v)?parseFloat(v):null;
 for(const [e] of all){const s=getComputedStyle(e),r=R(e);if(/^matrix\((?!1, 0, 0, 1,)/.test(s.transform))continue;const h=px(e.style.height),w=px(e.style.width);
  if(h!=null&&Math.abs(r.height-h)>1)out.push(name(e)+': '+h+'px high became '+r.height.toFixed(0));if(w!=null&&!e.style.flex&&Math.abs(r.width-w)>1)out.push(name(e)+': '+w+'px wide became '+r.width.toFixed(0));
  if(s.borderRadius==='50%'&&Math.abs(r.width-r.height)>1)out.push(name(e)+': a circle of '+r.width.toFixed(0)+' by '+r.height.toFixed(0));
  if(e.tagName==='BUTTON'&&r.height<44&&r.width<60&&!e.querySelector('div,img')&&s.textAlign!=='left'){const g=document.createRange();g.selectNodeContents(e);const svg=e.querySelector('svg'),q=svg&&!e.innerText.trim()?[R(svg)]:[...g.getClientRects()].filter(b=>b.width>1&&b.height>1);
   if(q.length){const x=(Math.min(...q.map(b=>b.left))+Math.max(...q.map(b=>b.right)))/2-(r.left+r.right)/2,y=(Math.min(...q.map(b=>b.top))+Math.max(...q.map(b=>b.bottom)))/2-(r.top+r.bottom)/2;if(Math.abs(x)>1.6||Math.abs(y)>1.6)out.push(name(e)+': off its middle by '+x.toFixed(1)+', '+y.toFixed(1))}}}
 const live=all.filter(([e])=>/^(BUTTON|INPUT|SELECT|TEXTAREA)$/.test(e.tagName)&&!e.closest('[data-clip],[data-lane]'));
 for(let i=0;i<live.length;i++)for(let j=i+1;j<live.length;j++){const [a,p]=live[i],[b,q]=live[j];if(a.contains(b)||b.contains(a))continue;if(Math.min(p.r,q.r)-Math.max(p.l,q.l)>2&&Math.min(p.b,q.b)-Math.max(p.t,q.t)>2)out.push(name(a)+' lies on '+name(b))}
 if(document.scrollingElement.scrollWidth>innerWidth+1)out.push('wider than the window by '+(document.scrollingElement.scrollWidth-innerWidth));return[...new Set(out)]}"""


def dressed(p):
    p.f.add_style_tag(content=DARK_WORDS)
    p.page.wait_for_timeout(200)


def straight(p, name):
    p.page.mouse.move(2, 2)
    p.page.wait_for_timeout(350)
    p.shot("look-" + name.replace(" ", "-"))
    found = p.js(CROOKED)
    assert not found, "%s: %s" % (name, "; ".join(found[:8]))


def every_panel(p):
    rail = lambda side: p.js("c.renderVals().%sRail.map(r=>r.key)" % side)  # noqa: E731
    for size in ((1500, 950), (1150, 760)):
        p.page.set_viewport_size(dict(width=size[0], height=size[1]))
        p.page.evaluate("s=>{document.getElementById('p').style.width=s[0]+'px';document.getElementById('p').style.height=s[1]+'px'}", list(size))
        p.js("()=>new Promise(r=>c.setState({tlH:null},r))")
        for key in rail("left"):
            p.f.evaluate("k=>new Promise(r=>c.setState({sel:[],rOpen:false,lOpen:true,lTab:k},r))", key)
            straight(p, "%d left %s" % (size[0], key))
        for ident in ("a", "s1"):
            p.f.evaluate("i=>new Promise(r=>c.setState({sel:[i],lOpen:false,rOpen:true},r))", ident)
            for key in rail("right"):
                p.f.evaluate("k=>new Promise(r=>c.setState({rTab:k},r))", key)
                straight(p, "%d right %s %s" % (size[0], ident, key))


def the_timeline(p):
    p.js("()=>new Promise(r=>c.setState({sel:['a'],lOpen:false,rOpen:false,kfOpen:true},()=>{c.addTitle();c.setState({sel:['a']},r)}))")
    straight(p, "keys")
    left = p.f.locator("[data-kf-row]").first.locator("button").first
    words = left.evaluate("e=>{const g=document.createRange();g.selectNodeContents(e);return g.getBoundingClientRect().left-e.getBoundingClientRect().left}")
    assert abs(words) < 2, "names start at the left: %s" % words
    first = p.js("(()=>{const t=document.querySelector('[data-track]').parentElement.querySelector('div[style*=\"ew-resize\"]').children;return[...t].find(e=>e.innerText.trim()==='0').getBoundingClientRect().left-c.tlRef.current.getBoundingClientRect().left})()")
    assert first >= 12, "the first second is not cut off: %s" % first
    p.js("()=>new Promise(r=>c.setState({kfOpen:false},r))")
    p.js("()=>IMKExt.lists.tools.find(t=>t.key==='mixer').run(c,c.state)")
    straight(p, "mixer")


def other_screens(p):
    for tab in ("home", "thumbs", "submit", "rules"):
        p.f.evaluate("t=>new Promise(r=>c.setState({tab:t},r))", tab)
        straight(p, tab)
    p.js("()=>new Promise(r=>c.setState({tab:'video',exportOpen:true},r))")
    p.page.wait_for_timeout(300)
    boxes = p.js("(()=>[...document.querySelectorAll('[data-anim=shade] button')].map(e=>{const r=e.getBoundingClientRect();return[r.left,r.right]}))()")
    assert boxes and all(a >= 0 and b <= 1500 for a, b in boxes), "the export window fits"


def narrow(p):
    p.page.set_viewport_size(dict(width=860, height=700))
    p.page.evaluate("()=>{document.getElementById('p').style.width='860px';document.getElementById('p').style.height='700px'}")
    p.page.wait_for_timeout(300)
    wide = p.js("document.scrollingElement.scrollWidth-innerWidth")
    assert wide <= 1, "the panel is wider than a narrow window by %s" % wide


def white_is_white(p):
    assert p.js("getComputedStyle(document.documentElement).getPropertyValue('--fg-inverse').trim()") == "#0a0a0a"
    assert p.js("IMK.color('var(--fg-inverse)')") == "rgb(255, 255, 255)"
    drawn = p.js("(()=>{const v=document.createElement('canvas');v.width=v.height=1;const x=v.getContext('2d');x.fillStyle='var(--fg-inverse)';x.fillRect(0,0,1,1);return[...x.getImageData(0,0,1,1).data]})()")
    assert drawn == [255, 255, 255, 255], drawn
    colors = p.js("async()=>{const s=c.state;return(await IMKRenderContext.capture({aspect:'16:9',clips:[],lanes:s.lanes})).colors}")
    assert colors["fg-inverse"] == [255, 255, 255, 1] and max(colors["bg"][:3]) < 20, colors
    p.js("()=>new Promise(r=>c.setState({lOpen:true,lTab:'text',sel:[]},r))")
    p.page.wait_for_timeout(300)
    title = p.js("(()=>{const e=[...document.querySelectorAll('aside span')].find(e=>e.innerText==='YOUR ISLAND');return getComputedStyle(e).color})()")
    assert title == "rgb(255, 255, 255)", "the sample of a white title is white: %s" % title


CHECKS = [every_panel, the_timeline, other_screens, narrow, white_is_white]

if __name__ == "__main__":
    with tb.sync_playwright() as play:
        browser = play.chromium.launch(headless=True, channel="msedge", args=["--disable-features=IsolateSandboxedIframes", "--disable-site-isolation-trials"])
        for check in [q for q in CHECKS if len(sys.argv) < 3 or q.__name__ in sys.argv[2:]]:
            panel = tb.Panel(browser)
            dressed(panel)
            check(panel)
            assert not panel.errors, (check.__name__, panel.errors)
            panel.page.close()
            print("PASS", check.__name__, flush=True)
        browser.close()
