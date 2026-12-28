"""The mixer in the real panel (hidden Edge) with real tones: levels, buses, solo, effects, loudness and volume points.

Run: py -3 tests/ui/mixer.browser.py [picture.png]
"""
import io
import json
import math
import mimetypes
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import types
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
pkg = types.ModuleType("imk_mixer_check")
pkg.__path__ = [str(ROOT / "backend")]
sys.modules["imk_mixer_check"] = pkg
from imk_mixer_check.media.export_audio import compile_audio  # noqa: E402


class Site(BaseHTTPRequestHandler):
    """A real local address: a sound worklet needs a secure origin, and its script is not seen by page.route."""

    def do_GET(self):
        path, kind, body, status, more = self.path.split("?")[0], "text/javascript", b"", 200, {}
        file = ROOT / path.split("/plugin-ui/island-media-kit/")[-1]
        if path == "/":
            kind, body = "text/html", PARENT.encode()
        elif path.startswith("/media/"):
            kind, body, span = "audio/wav", SOUNDS[Path(path).stem], self.headers.get("Range", "")
            if span.startswith("bytes="):
                a, b = span[6:].split("-")
                a, b = int(a), int(b or len(body) - 1)
                more, status, body = {"Content-Range": "bytes %d-%d/%d" % (a, b, len(body))}, 206, body[a:b + 1]
        elif "/plugin-ui/island-media-kit/" in path and file.is_file():
            kind, body = mimetypes.guess_type(file.name)[0] or "text/javascript", file.read_bytes()
        self.send_response(status)
        for k, v in {"Content-Type": kind, "Content-Length": str(len(body)), "Access-Control-Allow-Origin": "*", "Accept-Ranges": "bytes", **more}.items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(body)
        except ConnectionError:
            pass  # the player had enough

    def log_message(self, *a):
        pass


ThreadingHTTPServer.request_queue_size = 64
server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
SITE = "http://127.0.0.1:%d" % server.server_port


def tone(hz, level, seconds=20, rate=48000):
    out = io.BytesIO()
    with wave.open(out, "wb") as f:
        f.setnchannels(2), f.setsampwidth(2), f.setframerate(rate)
        one = b"".join(struct.pack("<hh", *[round(32767 * level * math.sin(2 * math.pi * hz * i / rate))] * 2) for i in range(rate))
        f.writeframes(one * seconds)
    return out.getvalue()


SOUNDS = {"voice": tone(1000, .5), "music": tone(100, .25)}
FFMPEG = os.environ.get("IMK_FFMPEG") or shutil.which("ffmpeg")
assert FFMPEG, "ffmpeg is needed: its filters are what the panel's effects are measured against"


def in_ffmpeg(filters):
    """The peak in dB the voice tone settles at behind these ffmpeg filters."""
    raw = subprocess.run([FFMPEG, "-v", "error", "-i", "-", "-af", filters, "-ss", "2", "-t", "1", "-f", "f32le", "-"], input=SOUNDS["voice"], capture_output=True, check=True).stdout
    return 20 * math.log10(max(abs(v) for (v,) in struct.iter_unpack("<f", raw)))


def in_export(sequence, a, b, seconds=6):
    """The peak in dB between a and b seconds of this video's exported sound."""
    rows = [dict(m, has_audio=True, audio_channels=2) for m in media]
    plan = compile_audio(dict(range=dict(start=0), sequence=sequence, media=rows), {m["id"]: i for i, m in enumerate(rows)}, seconds * 48000, seconds)
    with tempfile.TemporaryDirectory() as folder:
        argv = [FFMPEG, "-v", "error"]
        for m in rows:
            file = Path(folder) / (m["id"] + ".wav")
            file.write_bytes(SOUNDS[m["id"]])
            argv += ["-i", str(file)]
        done = subprocess.run(argv + ["-filter_complex", ";".join(plan["graph"]), "-map", "[aout]", "-f", "f32le", "-"], capture_output=True)
    assert done.returncode == 0, done.stderr.decode()[-800:]
    top = max(map(abs, memoryview(done.stdout).cast("f")[int(a * 48000) * 2:int(b * 48000) * 2]))
    return 20 * math.log10(top) if top else -200


lin = lambda db: 10 ** (db / 20)
CLIP = dict(speed=1, volume=1, muted=False, fadeIn=0, fadeOut=0, opacity=1, scale=1, x=0, y=0, rot=0, flip=False, fit="contain", exp=1, con=1, sat=1,
            temp=0, blend="source-over", effect="none", trans="none", transDur=.5, transOut="none", transOutDur=.5, start=0, **{"in": 0, "out": 20})
lane = lambda id, **k: dict(dict(id=id, hide=False, mute=False, lock=False), **k)
seq = dict(id="s1", name="Trailer 1", clips=[dict(CLIP, id="c1", mediaId="voice", track="A1"), dict(CLIP, id="c2", mediaId="music", track="A2")],
           markers=[], inPt=None, outPt=None, vMode="trailer", target=24, ga={}, aspect="16:9", lanes=[lane("V1", main=True), lane("A1"), lane("A2")])
media = [dict(id=i, name=i, kind="audio", asset_ref=i, mime="audio/wav", duration=20, hue=48, **({"vo": {"text": "Hello"}} if i == "voice" else {})) for i in SOUNDS]
project = dict(id="p1", name="Test island", revision=4, vCur="A", policy={}, variants={}, thumbs=dict(vCur="A"), video=dict(seqCur="s1", seqs=[seq], media=media))
LINKS = {a: dict(url=SITE + "/media/%s.wav" % a, mime="audio/wav", size=len(b)) for a, b in SOUNDS.items()}
PARENT = """<iframe id=p sandbox="allow-scripts" allow="autoplay" style="width:1500px;height:950px;border:0" src="/plugin-ui/island-media-kit/ui/index.html"></iframe><script>
const P=%s,L=%s;window.saved=[];addEventListener('message',e=>{const m=e.data;if(!m?.method)return;const say=result=>e.source.postMessage({channel:'uefn-plugin-ui',id:m.id,ok:true,result},'*');
 if(m.method!=='plugin.call')return say(m.method==='theme.get'?{vars:{}}:{ok:true});const {method,params}=m.params;
 if(method==='imk_project_list')return say({ok:true,items:[{id:P.id,name:P.name,updated:1,revision:4,summary:{}}]});
 if(method==='imk_project_open')return say({ok:true,item:P,links:L,missing:[],later:[],ingest:{}});
 if(method==='imk_project_get')return say({ok:true,item:P});
 if(method==='imk_audio_listen')return say({ok:true,speech:[[2,4],[10,14]]});
 if(method==='imk_asset_links')return say({ok:true,links:L,missing:[],thumbs:{}});
 say({ok:true,items:[],item:{...P,revision:5},revision:5})});</script>""" % (json.dumps(project), json.dumps(LINKS))
FIND = """() => { const r=document.getElementById('imk-root'),k=Object.keys(r).find(k=>k.startsWith('__reactContainer$'));
 let f=r[k].stateNode.current; while(f&&!(f.stateNode&&f.stateNode.renderVals))f=f.child; window.c=f.stateNode; window.m=IMKMixer.of(c);
 window.db=key=>IMKMixer.toDb(Math.max(...m.strips.get(key).read())); window.seq=()=>c.seqList()[0] }"""
THEME = ":root{--bg:#15171a;--bg-panel:#1b1e22;--card:#202429;--bg-hover:#2b3036;--bg-elevated:#262a30;--btn-bg:#2b3036;--input-bg:#15171a;--sidebar:#1b1e22;--fg:#eceef0;--fg-dim:#b4bac1;--muted:#7f8790;--fg-inverse:#fff;--border:#353b42;--border-light:#454c55;--border-subtle:#2b3036;--accent:#4f8ef7;--blue:#4f8ef7;--blue-dim:#27405f;--purple:#a57cf0;--purple-dim:#46366a;--green:#48b978;--amber:#e0a63a;--red:#e35d5d;--font-ui:Segoe UI,sans-serif;--font-mono:Consolas,monospace}"


threading.Thread(target=server.serve_forever, daemon=True).start()

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, channel="msedge", args=["--disable-features=IsolateSandboxedIframes", "--disable-site-isolation-trials", "--autoplay-policy=no-user-gesture-required"])
    page = browser.new_page(viewport=dict(width=1500, height=950))
    errors = []
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(SITE + "/")
    frame = page.frames[1]
    frame.add_style_tag(content=THEME)
    frame.wait_for_function("document.body.innerText.includes('Test island')")
    frame.evaluate(FIND)
    frame.evaluate("""()=>{window.alarms=[];addEventListener('error',e=>alarms.push('error '+(e.message||e.target?.outerHTML?.slice(0,300)||e.target)),true);
        addEventListener('unhandledrejection',e=>alarms.push('promise '+(e.reason?.stack||e.reason)))}""")
    frame.evaluate("()=>{c.openProject(c.state.projects[0])}")
    frame.wait_for_function("c.state.pid==='p1'&&!c.state.projectLoading")
    frame.evaluate("()=>new Promise(r=>c.setState({tab:'video'},r))")

    def near(key, want, tol=.4, what=""):
        """The strip's level settles at `want` dB."""
        frame.evaluate("()=>{if(c.tNow>12)c.seek(0)}")  # the tones last 20 s
        try:
            frame.wait_for_function("([k,v,t])=>Math.abs(db(k)-v)<t", arg=[key, want, tol], timeout=6000)
        except Exception:
            raise AssertionError("%s %s: %.2f dB instead of %.2f" % (what, key, frame.evaluate("k=>db(k)", key), want))

    def silent(key):
        frame.wait_for_function("k=>db(k)<-80", arg=key, timeout=6000)

    # An untouched project does not touch the graph, and plays as it always did.
    frame.evaluate("c.play()")
    page.wait_for_timeout(500)
    assert frame.evaluate("!m.actx&&!c.actx&&!('audio' in seq())")
    before = frame.evaluate("c.persistSig()")

    # Opening it: every track finds its bus, the meters show the real level and move with playback.
    frame.get_by_role("button", name="Mixer", exact=False).first.click()
    frame.wait_for_function("m.ready", timeout=8000)
    assert frame.evaluate("c.persistSig()") == before, "looking is no edit"
    near("t:A1", -6.02)
    near("t:A2", -12.04)
    near("b:dialogue", -6.02)
    near("b:music", -12.04)
    silent("b:game")
    near("b:master", 20 * math.log10(.75), .5)
    page.wait_for_timeout(600)
    frame.locator('[data-mx-strip="b:dialogue"] [data-mx-peak]').click()  # the browser's player settles after the switch
    page.wait_for_timeout(300)
    meter = "document.querySelector('[data-mx-meter=\"b:dialogue\"] i').style.clipPath"
    shown = frame.evaluate(meter), frame.evaluate("document.querySelector('[data-mx-strip=\"b:dialogue\"] [data-mx-peak]').textContent")
    assert shown[0] != "inset(100% 0px 0px)" and shown[1].startswith("-6."), (shown, frame.evaluate("[m.strips.get('t:A1').peak,m.strips.get('b:dialogue').peak,db('b:dialogue')]"))

    # Loudness: a 1 kHz tone at -6 dB peak on both channels is about -6 LUFS.
    strip = lambda key: frame.locator('[data-mx-strip="%s"]' % key)
    strip("t:A1").get_by_label("Solo", exact=False).click()
    silent("b:music")
    # Solo is for listening: a recording has every track and bus.
    frame.evaluate("m.set('b:dialogue',{solo:true});c.setState({recording:true})")
    near("b:music", -12.04, what="recorded in spite of solo")
    frame.evaluate("m.set('b:dialogue',{solo:false});c.setState({recording:false})")
    silent("b:music")
    frame.evaluate("m.resetLoudness()")
    try:  # a busy PC drops sound now and then: the reading settles when it plays on. No reading yet is no wrong one.
        frame.wait_for_function("()=>{const l=m.loudness();if(m.steps.length>3&&(l.now>-5||l.now<-7))m.resetLoudness();return m.blocks.length>8&&Math.abs(l.now+6.02)<.4&&Math.abs(l.whole+6.02)<.6}", timeout=20000)
    except Exception:
        raise AssertionError(frame.evaluate("m.loudness()"))
    cost = frame.evaluate("()=>{const t=performance.now();for(let i=0;i<200;i++){m.apply(c.state);m.duck(c.tNow);m.paint()}return(performance.now()-t)/200}")
    assert cost < 2, "the mixer takes %.2f ms of a frame" % cost
    assert frame.evaluate("document.querySelector('[data-mx-lufs=whole]').textContent").startswith("-")
    strip("t:A1").get_by_label("Solo", exact=False).click()
    assert frame.evaluate("c.persistSig()") == before, "switched off again nothing is stored"

    # Typed level, fader by keyboard and by mouse, mute, pan.
    field = strip("b:music").get_by_label("Music dB")
    field.click()
    field.fill("-6")
    field.press("Enter")
    near("b:music", -18.06)
    near("t:A2", -12.04, what="only the bus")
    assert frame.evaluate("seq().audio") == {"buses": {"music": {"gainDb": -6}}}
    slider = strip("b:music").get_by_role("slider", name="Music level")
    slider.focus()
    slider.press("ArrowDown")
    near("b:music", -19.04)
    box = slider.bounding_box()
    page.mouse.move(box["x"] + 13, box["y"] + 60)
    page.mouse.down()
    page.mouse.move(box["x"] + 13, box["y"] + box["height"] + 30)
    page.mouse.up()
    silent("b:music")
    slider.dblclick()
    near("b:music", -12.04, what="double-click")
    strip("t:A1").get_by_label("Mute", exact=False).click()
    silent("t:A1")
    strip("t:A1").get_by_label("Mute", exact=False).click()
    frame.evaluate("m.set('t:A1',{pan:1})")
    frame.wait_for_function("(()=>{const [l,r]=m.strips.get('t:A1').read();return l<.001&&Math.abs(r-1)<.03})()")
    frame.evaluate("m.set('t:A1',{pan:0})")

    # Another bus, and undo.
    strip("t:A2").get_by_label("Track 3 bus").select_option("game")
    silent("b:music")
    near("b:game", -12.04)
    frame.evaluate("c.undo()")
    near("b:music", -12.04, what="undone")

    # Effects: chosen in the panel, heard, bypassed, removed.
    strip("t:A1").get_by_title("Effects of", exact=False).click()
    add = frame.locator("#imk-mixer").get_by_label("Add an effect")
    add.select_option("comp")
    field = frame.get_by_label("Compressor Threshold value")
    field.click()
    field.fill("-26")
    field.press("Enter")
    near("t:A1", in_ffmpeg("acompressor=threshold=%f:ratio=3:attack=10:release=150:knee=2.8" % lin(-26)), .3, "compressor")
    frame.get_by_label("Compressor on").click()
    near("t:A1", -6.02, what="bypassed")
    assert frame.evaluate("seq().audio.tracks.A1.inserts.map(({id,...i})=>i)") == [{"kind": "comp", "params": {"threshold": -26}, "on": False}]
    frame.get_by_title("Remove Compressor").click()
    for kind, params, want in (("eq", {"mid": 6}, 0), ("highpass", {"freq": 1000}, -9.03), ("lowpass", {"freq": 1000}, -9.03), ("limit", {"ceiling": -12}, -12),
                               ("gate", {"threshold": -3, "range": -20, "ratio": 20}, in_ffmpeg("agate=threshold=%f:range=%f:ratio=20:attack=5:release=150" % (lin(-3), lin(-20)))), ("hum", {"freq": 50, "harmonics": 8}, -6.02)):
        frame.evaluate("([kind,params])=>m.set('t:A1',{inserts:[{id:'x',kind,params}]})", [kind, params])
        near("t:A1", want, 1, kind)
    frame.evaluate("m.set('t:A1',{inserts:[{id:'x',kind:'deess',params:{freq:5500,threshold:-40}}]})")
    near("t:A1", -6.02, .4, "a de-esser leaves 1 kHz alone")
    frame.evaluate("m.set('t:A1',{inserts:[{id:'x',kind:'delay',params:{time:250,mix:100,feedback:0}}]})")
    near("t:A1", 0, .6, "a 1 kHz tone 250 ms later adds up")
    frame.evaluate("m.set('t:A1',{inserts:[]})")
    near("t:A1", -6.02)

    # The same settings give the same level in the panel and in the exported file.
    quiet = dict(tracks=dict(A2=dict(gainDb=-60)))
    for kind, params, gain in (("eq", dict(low=5, lowHz=900, mid=-7, midHz=1300, midQ=.7, high=4, highHz=1500), 0), ("highpass", dict(freq=1500), 0), ("lowpass", dict(freq=700), 0),
                               ("hum", dict(freq=62, harmonics=8, q=5), 0), ("comp", dict(threshold=-35, ratio=6, knee=8, makeup=9), 0), ("limit", dict(ceiling=-9), 0),
                               ("gate", dict(threshold=-20, ratio=2, range=-30), -20), ("deess", dict(freq=2000, threshold=-50, ratio=8), 0), ("denoise", dict(threshold=-30, amount=15), -30),
                               ("reverb", dict(time=.8, mix=60), 0), ("delay", dict(time=130, feedback=60, mix=70), 0)):
        mixer = dict(quiet, buses=dict(dialogue=dict(gainDb=-4, inserts=[dict(id="x", kind=kind, params=params)])))
        frame.evaluate("([a,g])=>{c.setState(s=>({seqs:s.seqs.map(q=>({...q,audio:a}))}));c.setClip('c1',{gainDb:g})}", [mixer, gain])
        made = seq | dict(audio=mixer, clips=[dict(q, **({"gainDb": gain} if q["id"] == "c1" and gain else {})) for q in seq["clips"]])
        page.wait_for_timeout(1300 if kind == "reverb" else 700)
        near("b:master", in_export(made, 4, 5), .5, "%s as exported" % kind)
    frame.evaluate("()=>{c.setState(s=>({seqs:s.seqs.map(({audio,...q})=>q)}));c.setClip('c1',{gainDb:0})}")
    near("b:master", 20 * math.log10(.75), .5)

    # Ducking: the music steps back where someone talks, in the panel as in the file.
    frame.get_by_role("button", name="Ducking").click()
    frame.wait_for_function("IMKMixer.audioOf(c.state).duck?.speech?.voice?.length===2")
    audio = frame.evaluate("seq().audio")
    assert audio == dict(duck=dict(db=8, lead=.08, hold=.2, release=.35, speech=dict(voice=[[2, 4], [10, 14]]))), audio
    alone = dict(audio, tracks=dict(A1=dict(gainDb=-60)))
    frame.evaluate("()=>{c.seek(11);c.play()}")
    near("b:music", in_export(seq | dict(audio=alone), 2.2, 3.8), .3, "in the dip")
    frame.evaluate("()=>{c.seek(5);c.play()}")
    near("b:music", in_export(seq | dict(audio=alone), 5, 5.9), .3, "behind the dip")
    points = [tuple(p.split(",")) for p in frame.locator('[data-mx-marks="c2"] polyline').get_attribute("points").split()]
    assert len(points) == 10 and float(points[2][1]) > float(points[0][1]), points
    said = frame.locator('[data-mx-marks="c1"] [data-mx-said]')
    assert said.count() == 2
    said.nth(1).click()
    assert frame.evaluate("seq().audio.duck.speech.voice") == [[2, 4], [10, 14, 0]]
    frame.evaluate("()=>{c.seek(11);c.play()}")
    near("b:music", -12.04, .3, "left out of the ducking")
    said.nth(1).click()
    field = frame.get_by_label("Ducking Lower by")
    field.click()
    field.fill("12")
    field.press("Enter")
    near("b:music", -24.04, .3, "typed depth")
    if len(sys.argv) > 1:
        page.screenshot(path=sys.argv[1].replace(".png", "-duck.png"))
    frame.get_by_role("button", name="Ducking").click()
    frame.get_by_label("Export loudness").select_option("-16")
    frame.get_by_label("Soft cuts").check()
    assert frame.evaluate("seq().audio") == dict(loudness=dict(lufs=-16, peak=-1.5), softCuts=True)
    frame.get_by_label("Export loudness").select_option("")
    frame.get_by_label("Soft cuts").uncheck()
    assert frame.evaluate("c.persistSig()") == before
    frame.evaluate("()=>{c.seek(1);c.play()}")
    near("t:A1", -6.02)

    # A clip's own gain and its volume points, made and moved on the clip itself.
    frame.evaluate("()=>new Promise(r=>c.setState({sel:['c1'],rOpen:true,rTab:'audio'},r))")
    field = frame.get_by_label("Gain", exact=True)
    field.click()
    field.fill("-10")
    field.press("Enter")
    near("t:A1", -16.02)
    field.click()
    field.fill("0")
    field.press("Enter")
    assert frame.evaluate("c.persistSig()") == before, "back at 0 dB nothing is stored"
    frame.evaluate("c.pause()")
    line = frame.locator('[data-mx-line="c1"]').bounding_box()
    page.mouse.move(line["x"] + 200, line["y"] + line["height"] * .25)
    page.mouse.down()
    page.mouse.move(line["x"] + 200, line["y"] + line["height"] * .6, steps=4)
    page.mouse.up()
    env = frame.evaluate("c.state.clips.find(q=>q.id==='c1').gainEnv")
    assert len(env) == 1 and abs(env[0]["t"] - 5) < .1 and -30 < env[0]["db"] < -10, env
    frame.evaluate("c.seek(0);c.play()")
    near("t:A1", -6.02 + env[0]["db"], .6, "volume point")
    if len(sys.argv) > 1:
        frame.evaluate("m.set('b:music',{gainDb:-6});m.set('t:A1',{inserts:[{id:'a',kind:'eq'},{id:'b',kind:'comp',params:{threshold:-26}}]});c.points;m.points('c1',l=>[{t:2,db:0},{t:5,db:-18},{t:9,db:0}])")
        page.wait_for_timeout(700)
        page.screenshot(path=sys.argv[1])
        frame.evaluate("m.set('b:music',{gainDb:0});m.set('t:A1',{inserts:[]});m.points('c1',l=>[{t:5,db:-18}])")
    frame.locator("[data-mx-point]").first.dblclick()
    assert frame.evaluate("c.persistSig()") == before

    # Louder and quieter shapes of a fade.
    shape = frame.evaluate("""()=>{const q=n=>IMKMixer.level({in:0,out:4,start:0,speed:1,fadeIn:2,fadeInCurve:n},1,.5);return[undefined,'equal','s','slow'].map(q)}""")
    assert [round(v, 4) for v in shape] == [.5, .7071, .5, .25], shape

    # Paused, the meters fall to nothing and the painting stops. Closed, the panel is gone and the timeline has its height back.
    frame.evaluate("c.pause()")
    frame.wait_for_function("!m.raf", timeout=5000)
    frame.get_by_title("Close the mixer").click()
    page.wait_for_timeout(350)
    assert frame.locator("#imk-mixer").count() == 0 and frame.evaluate("c.state.tlH") is None
    assert not errors, errors
    assert not frame.evaluate("alarms"), frame.evaluate("alarms")
    browser.close()
print("PASS mixer: levels, buses, solo, mute, pan, typed and dragged faders, effects with bypass, eleven of them level with the export, ducking, loudness, volume points, nothing stored at the defaults (%.2f ms a frame)" % cost)
