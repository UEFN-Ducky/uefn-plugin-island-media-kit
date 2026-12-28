"""The real panel of one checkout in a hidden Edge, with a made-up host: exact preview frames, seeks and playback."""
from __future__ import annotations

import base64
import io
import json
import mimetypes
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# The dark theme the backend itself exports with when no panel sends one.
THEME = {"--bg": "rgb(10, 10, 12)", "--fg-inverse": "rgb(255, 255, 255)", "--amber": "rgb(255, 176, 0)", "--blue": "rgb(60, 140, 255)",
         "--green": "rgb(60, 200, 120)", "--red": "rgb(230, 70, 70)", "--border-light": "rgb(60, 60, 70)", "--fg": "rgb(230, 230, 235)"}
UI = "/plugin-ui/island-media-kit/"
HOST = """<body style="margin:0"><iframe id=p style="width:1500px;height:950px;border:0" src="%sui/index.html"></iframe><script>
const P=%s,V=%s;addEventListener('message',e=>{const m=e.data;if(!m?.method)return;const say=result=>e.source.postMessage({channel:'uefn-plugin-ui',id:m.id,ok:true,result},'*');
 if(m.method!=='plugin.call')return say(m.method==='theme.get'?{vars:V}:{ok:true});const {method,params}=m.params;
 if(method==='imk_project_list')return say({ok:true,items:[{id:P.id,name:P.name,updated:1,revision:P.revision,summary:{}}]});
 if(method==='imk_project_open')return say({ok:true,item:P,links:{},missing:[],later:[],ingest:{}});
 if(method==='imk_project_get')return say({ok:true,item:P});
 if(method==='imk_asset_links')return say({ok:true,links:{},missing:[],thumbs:{}});
 if(method==='imk_asset_bundle')return say({ok:true,items:[],skipped:params.asset_ids,remaining:[]});
 say({ok:true,items:[],item:P,revision:P.revision})});</script>"""
FIND = """() => { const r=document.getElementById('imk-root'),k=Object.keys(r).find(k=>k.startsWith('__reactContainer$'));
 let f=r[k].stateNode.current; while(f&&!(f.stateNode&&f.stateNode.renderVals))f=f.child; window.c=f.stateNode }"""
# A frame counts as shown when every clip under the playhead has decoded the asked picture and it was drawn.
# A version with features has clips of another length (a speed ramp) and longer than on the timeline (over a cut).
READY = """()=>{window.long=q=>window.IMKExt?IMKExt.length(q):(q.out-q.in)/q.speed;window.at=(q,p)=>window.IMKExt?IMKExt.at(q,p):q.in+p*q.speed;
window.shown=t=>{const s=c.state,near=(c.trClips?c.trClips():s.clips).filter(q=>{const p=t-q.start;return p>-.05&&p<long(q)+.6});
 for(const q of near){const m=s.media.find(m=>m.id===q.mediaId);if(!m)continue;
  if(m.kind==='image'){const i=c.imgs[m.id];if(!i||!i.complete||!i.naturalWidth)return false}
  if(m.kind==='video'){const e=c.pool[q.id];if(!e||e.seeking||e.readyState<2)return false}}
 return true};
window.settle=async t=>{c.seek(t);const from=performance.now();let calm=0;
 while(performance.now()-from<15000){await new Promise(requestAnimationFrame);calm=shown(t)&&c.lastDrawT===c.tNow&&!c.dirty?calm+1:0;if(calm>=2)return performance.now()-from}
 throw Error('The preview never settled at '+t+' s: '+JSON.stringify({now:c.tNow,drawn:c.lastDrawT,dirty:!!c.dirty,tab:c.state.tab,hidden:!!IMK.hidden,
  players:Object.values(c.pool).map(e=>({ready:e.readyState,seeking:e.seeking,at:e.currentTime,error:e.error&&e.error.message}))}))}}"""
SHOW = """async ({clips,lanes,media,aspect,captions})=>{Object.keys(c.pool).forEach(k=>{const e=c.pool[k];delete c.pool[k];e.pause();e.removeAttribute('src');e.load()});
 await new Promise(r=>c.setState(s=>({clips,lanes,media,aspect,seqs:s.seqs.map(q=>q.id===s.seqCur?{...q,captions}:q),tab:'video',sel:[],playing:false,inPt:null,outPt:null}),r));
 await document.fonts.ready;await IMK.fonts();c.dirty=true;return [c.canvasRef.current.width,c.canvasRef.current.height]}"""
PLAY = """async seconds=>{await settle(0);const draw=c.draw.bind(c);let last=0;const gaps=[];c.draw=t=>{const now=performance.now();if(last)gaps.push(now-last);last=now;draw(t)};
 c.play();await new Promise(r=>setTimeout(r,seconds*1000));c.pause();delete c.draw;
 let dropped=0,decoded=0;for(const e of Object.values(c.pool))if(e.getVideoPlaybackQuality){const q=e.getVideoPlaybackQuality();dropped+=q.droppedVideoFrames;decoded+=q.totalVideoFrames}
 return {gaps,dropped,decoded}}"""


class Panel:
    """``with Panel(root, {media id: path}) as p``: p.show(sequence, media); p.frame(t) -> PIL image."""

    def __init__(self, root, files, args=()):
        self.args = args
        self.root, self.files = Path(root).resolve(), {k: Path(v) for k, v in files.items()}
        self.errors = []

    def __enter__(self):
        from playwright.sync_api import sync_playwright
        project = dict(id="bench", name="Benchmark", revision=1, vCur="A", policy={}, variants={}, thumbs=dict(vCur="A"),
                       video=dict(seqCur="s", media=[], seqs=[dict(id="s", name="s", clips=[], markers=[], vMode="trailer", target=24, ga={}, aspect="16:9",
                                                                  lanes=[dict(id="V1", main=True, hide=False, mute=False, lock=False)])]))
        page = (HOST % (UI, json.dumps(project), json.dumps(THEME))).encode()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(self.root, self.files, page))
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.site = "http://127.0.0.1:%d" % self.server.server_port
        self.playwright = sync_playwright().start()
        try:
            self.browser = self.playwright.chromium.launch(headless=True, channel="msedge", args=["--autoplay-policy=no-user-gesture-required", *self.args])
            self.page = self.browser.new_page(viewport=dict(width=1500, height=950))
            self.page.on("pageerror", lambda error: self.errors.append(str(error)))
            self.page.goto(self.site + "/")
            self.ui = self.page.frames[1]
            self.ui.wait_for_function("document.body.innerText.includes('Benchmark')")
            self.ui.evaluate(FIND)
            self.ui.evaluate("()=>{c.openProject(c.state.projects[0])}")
            self.ui.wait_for_function("c.state.pid==='bench'&&!c.state.projectLoading")
            self.ui.evaluate(READY)
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_):
        if hasattr(self, "browser"):
            self.browser.close()
        self.playwright.stop()
        self.server.shutdown()
        self.server.server_close()

    def show(self, sequence, media):
        rows = [dict(m, url=self.site + "/media/" + m["id"]) for m in media]
        return self.ui.evaluate(SHOW, dict(clips=sequence["clips"], lanes=sequence["lanes"], aspect=sequence["aspect"], captions=sequence.get("captions"), media=rows))

    def seek(self, t):
        """Milliseconds from the seek to the drawn picture."""
        return self.ui.evaluate("([t])=>settle(t)", [float(t)])

    def late(self, t):
        """Seconds between the picture a video shows and the one the playhead asks for (the worst clip)."""
        return self.ui.evaluate("""([t])=>Math.max(0,...c.state.clips.filter(q=>c.pool[q.id]&&t>=q.start&&t<q.start+long(q))
          .map(q=>Math.abs(c.pool[q.id].currentTime-at(q,t-q.start))))""", [float(t)])

    def frame(self, t):
        from PIL import Image
        self.seek(t)
        raw = self.ui.evaluate("([t])=>{c.draw(t);return c.canvasRef.current.toDataURL('image/png')}", [float(t)])
        picture = Image.open(io.BytesIO(base64.b64decode(raw.split(",", 1)[1]))).convert("RGBA")
        if picture.getextrema()[3][0] < 255:
            # The panel fills the whole canvas first, so a hole means the browser lost it: too little memory.
            raise RuntimeError("The browser lost the preview's canvas (too little memory).")
        return picture.convert("RGB")

    def play(self, seconds):
        return self.ui.evaluate(PLAY, seconds)

    def context(self, sequence):
        """The colours, fonts and text sizes the panel sends along with an export."""
        return self.ui.evaluate("s=>IMKRenderContext.capture(s)", sequence)

    def graphics(self):
        return self.ui.evaluate("""()=>{const g=document.createElement('canvas').getContext('webgl');if(!g)return 'none';
          const x=g.getExtension('WEBGL_debug_renderer_info');return String(g.getParameter(x?x.UNMASKED_RENDERER_WEBGL:g.RENDERER))}""")


def _handler(root, files, page):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_):
            pass

        def send(self, body, kind, status=200, headers=(), length=None):
            self.send_response(status)
            for key, value in (("Content-Type", kind), ("Content-Length", str(len(body) if length is None else length)), ("Accept-Ranges", "bytes"), *headers):
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split("?")[0]
            try:
                if path == "/":
                    return self.send(page, "text/html")
                if path.startswith("/media/") and path[7:] in files:
                    return self.media(files[path[7:]])
                target = (root / path[len(UI):]).resolve() if path.startswith(UI) else None
                if target and target.is_relative_to(root) and target.is_file():
                    return self.send(target.read_bytes(), mimetypes.guess_type(target.name)[0] or "text/javascript")
                self.send(b"", "text/javascript")
            except (ConnectionError, OSError):
                self.close_connection = True

        def media(self, file):
            size, kind = file.stat().st_size, mimetypes.guess_type(file.name)[0] or "application/octet-stream"
            asked = re.match(r"bytes=(\d+)-(\d*)$", self.headers.get("Range") or "")
            first = int(asked[1]) if asked else 0
            last = min(size - 1, int(asked[2]) if asked and asked[2] else size - 1, first + (1 << 22) - 1 if asked else size - 1)
            self.send(b"", kind, 206 if asked else 200, [("Content-Range", "bytes %d-%d/%d" % (first, last, size))] if asked else (), length=last - first + 1)
            with file.open("rb") as stream:
                stream.seek(first)
                for at in range(first, last + 1, 1 << 16):
                    self.wfile.write(stream.read(min(1 << 16, last + 1 - at)))
    return Handler
