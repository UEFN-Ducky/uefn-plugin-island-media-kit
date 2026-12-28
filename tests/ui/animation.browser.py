"""Animating in the real panel (hidden Edge) on a film with a single key frame, the slowest there is to jump in:
the picture never goes black while the playhead is dragged, keys are set, a clip is cut, a player gets another file or the
preview moves to another canvas, and a clicked animation can be seen.

Run: py -3 tests/ui/animation.browser.py
"""
import importlib.util
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

spec = importlib.util.spec_from_file_location("timeline_browser", Path(__file__).with_name("timeline.browser.py"))
tb = importlib.util.module_from_spec(spec)
argv, sys.argv = sys.argv, sys.argv[:1]
spec.loader.exec_module(tb)
sys.argv = argv
FILM = []
plain = tb.serve


def serve(route):
    if "/film" not in route.request.url:
        return plain(route)
    span = re.match(r"bytes=(\d+)-(\d*)", route.request.headers.get("range", ""))
    a, z = (int(span[1]), int(span[2] or len(FILM[0]) - 1)) if span else (0, len(FILM[0]) - 1)
    route.fulfill(status=206 if span else 200, body=FILM[0][a:z + 1], content_type="video/webm",
                  headers={"Access-Control-Allow-Origin": "*", "Accept-Ranges": "bytes", "Content-Range": "bytes %d-%d/%d" % (a, z, len(FILM[0]))})


tb.serve = serve
SETUP = """async()=>{c.loading=true;const base={...c.state.clips[0]};
 await new Promise(d=>c.setState(s=>({snap:false,sel:['film'],media:[...s.media,{id:'v0',name:'Film',kind:'video',mime:'video/webm',w:320,h:180,duration:20,has_audio:false,hue:48,url:'http://kit.test/film.webm'}],
  clips:[{...base,id:'film',mediaId:'v0',track:'V1',start:0,in:2,out:16}]}),d));c.loading=false}"""
# Every time the clip under the playhead was asked for a picture and had none.
WATCH = """()=>{window.seen={drawn:0,black:0};const draw=c.renderClip;c.renderClip=function(x,q,...rest){const ok=draw.call(this,x,q,...rest);if(q.mediaId==='v0'){seen.drawn++;if(!ok)seen.black++}return ok}}"""
LIT = """()=>{const cv=c.canvasRef.current,d=cv.getContext('2d').getImageData(cv.width/4,cv.height/4,cv.width/2,cv.height/2).data;let n=0;for(let i=0;i<d.length;i+=400)n+=d[i]+d[i+1]+d[i+2];return n/(d.length/400)}"""


def count(p, name, action, wait=900):
    p.js("()=>{seen.drawn=seen.black=0}")
    p.js(action)
    p.page.wait_for_timeout(wait)
    drawn, black = p.js("[seen.drawn,seen.black]")
    assert drawn and not black, "%s: %d of %d pictures were black" % (name, black, drawn)


def never_black(p):
    count(p, "dragging the playhead", "async()=>{for(let i=0;i<40;i++){c.seek(2+i*.2);await new Promise(r=>setTimeout(r,33))}}")
    count(p, "dragging it slowly", "async()=>{for(let i=0;i<40;i++){c.seek(2+i*.033);await new Promise(r=>setTimeout(r,33))}}")
    count(p, "setting keys", """async()=>{c.setState({kfOpen:true});await new Promise(r=>setTimeout(r,100));
      for(let i=0;i<8;i++){c.seek(2+i*.5);await new Promise(r=>setTimeout(r,120));c.kfAdd('scale',null,1+(i%2)*.3)}}""")
    count(p, "playing from the start", "()=>{c.seek(0);c.play()}", 1500)
    p.js("()=>c.pause()")
    count(p, "cutting a clip while it plays", "async()=>{c.seek(3);c.play();await new Promise(r=>setTimeout(r,500));c.split()}", 1200)
    assert p.js("(()=>{c.pause();return c.state.clips.length})()") == 2, "the clip was cut"
    count(p, "another file for the same video", "()=>new Promise(d=>c.setState(s=>({media:s.media.map(m=>m.id==='v0'?{...m,url:m.url+'?better'}:m)}),d))")


def a_new_canvas_is_drawn(p):
    p.seek(3)
    p.page.wait_for_timeout(600)
    lit = p.js(LIT)
    assert lit > 30, "the film shows"
    for name, there in (("another tab and back", "()=>new Promise(d=>c.setState({tab:'rules'},()=>setTimeout(()=>c.setState({tab:'video'},d),200)))"),
                        ("floating", "()=>c.toggleFloat()"), ("docked again", "()=>c.toggleFloat()")):
        p.js(there)
        p.page.wait_for_timeout(500)
        assert p.js(LIT) > lit * .8, name + " leaves an empty preview"


def a_clicked_animation_is_seen(p):
    p.js("()=>new Promise(d=>c.setState({sel:['film'],clips:c.state.clips.map(q=>({...q,anim:[]}))},d))")
    for name in ("popIn", "fadeIn", "popOut", "pulse"):
        p.seek(0)
        p.js("()=>c.applyAnim('%s')" % name)
        assert p.js("c.state.playing"), name + " plays when it is picked"
        p.f.wait_for_function("!c.state.playing", timeout=6000)
        p.page.wait_for_timeout(200)
        at = p.js("(()=>{const q=c.state.clips.find(q=>q.id==='film'),A=IMKAnim.at(q,c.tNow-q.start);return[A.clip.scale,A.opacity,c.tNow]})()")
        assert at[0] > .85 and at[1] > .85, (name, "rests where the clip is in full view", at)
    p.seek(1)
    p.js("()=>c.applyAnim('none')")
    assert not p.js("c.state.playing") and p.js("c.tNow") == 1, "taking it off plays nothing"


CHECKS = [never_black, a_new_canvas_is_drawn, a_clicked_animation_is_seen]

if __name__ == "__main__":
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        sys.exit("ffmpeg is needed for the test film")
    with tempfile.TemporaryDirectory() as folder:
        film = Path(folder) / "film.webm"
        subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=30:d=20", "-c:v", "libvpx-vp9", "-deadline", "realtime", "-cpu-used", "8",
                        "-pix_fmt", "yuv420p", "-g", "9999", str(film)], check=True)
        FILM.append(film.read_bytes())
    with tb.sync_playwright() as play:
        browser = play.chromium.launch(headless=True, channel="msedge", args=["--disable-features=IsolateSandboxedIframes", "--disable-site-isolation-trials", "--autoplay-policy=no-user-gesture-required"])
        for check in CHECKS:
            panel = tb.Panel(browser)
            panel.js(SETUP)
            panel.f.wait_for_function("c.pool.film&&c.pool.film.readyState>=2", timeout=20000)
            panel.js(WATCH)
            check(panel)
            assert not panel.errors, (check.__name__, panel.errors)
            panel.page.close()
            print("PASS", check.__name__, flush=True)
        browser.close()
