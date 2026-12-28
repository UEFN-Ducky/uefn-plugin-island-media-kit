"""Transitions in the real panel (hidden Edge): thumbnails, a tile dropped on a cut, the length handle, and every look
drawn by the preview against the same frame from the export.

Run: py -3 tests/ui/transitions.browser.py [folder for screenshots]
"""
import base64
import importlib.util
import subprocess
import sys
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "edit"), str(HERE.parent / "render")]
import test_export_transitions as export  # noqa: E402
spec = importlib.util.spec_from_file_location("timeline_browser", HERE / "timeline.browser.py")
host = importlib.util.module_from_spec(spec)
spec.loader.exec_module(host)
W, H, SW, SH = 1280, 720, 64, 36
EXE = export.ffmpeg()
NO_WINDOW = dict(creationflags=subprocess.CREATE_NO_WINDOW) if hasattr(subprocess, "CREATE_NO_WINDOW") else {}


def ffmpeg(args, **more):
    done = subprocess.run([EXE, "-v", "error", "-y", *map(str, args)], capture_output=True, timeout=120, **NO_WINDOW, **more)
    assert not done.returncode, done.stderr.decode(errors="replace")[-1500:]
    return done.stdout


def pictures(folder):
    """Two pictures that look nothing like each other."""
    out = []
    for name, source in (("a0", "gradients=s=1280x720:c0=0xd02010:c1=0xf0c040:x0=0:y0=0:x1=1280:y1=720:d=1"), ("a1", "gradients=s=1280x720:c0=0x1030c0:c1=0x30e0d0:x0=1280:y0=0:x1=0:y1=720:d=1")):
        path = Path(folder) / (name + ".png")
        ffmpeg(["-f", "lavfi", "-i", source, "-frames:v", "1", path])
        out.append(path)
    return out


def serve(files):
    plain = host.serve

    def route(r):
        path = r.request.url[len(host.SITE):].split("?")[0]
        if path.startswith("/media/a"):
            return r.fulfill(body=files[int(path[8])].read_bytes(), content_type="image/png", headers={"Access-Control-Allow-Origin": "*"})
        plain(r)
    return route


def tools(p):
    p.js("()=>c.openProject&&new Promise(r=>c.setState({lTab:'transitions',lOpen:true,rOpen:true},r))")
    p.js("()=>new Promise(r=>c.setState({pps:80,sel:['b'],rTab:'transition'},r))")
    p.page.wait_for_timeout(200)
    tile = lambda label: p.f.locator("[draggable=true][title='%s']" % label).first  # noqa: E731
    image = lambda label: tile(label).locator("div div").first.evaluate("e=>getComputedStyle(e).backgroundImage")  # noqa: E731
    look = lambda ident: p.f.evaluate("i=>c.state.clips.find(q=>q.id===i)", ident)  # noqa: E731

    # Every family has its tiles, each with a picture of its own, and moving over one plays it.
    seen = set()
    for family, count in (("Basic", 22), ("Clean", 6), ("Direction", 12), ("Camera", 9), ("Graphic", 15), ("Signal", 7)):
        p.f.get_by_role("button", name=family, exact=True).first.click()
        p.page.wait_for_timeout(60)
        urls = p.js("[...document.querySelectorAll('aside')][0].querySelectorAll('[draggable=true]').length")
        shown = p.js("[...[...document.querySelectorAll('aside')][0].querySelectorAll('[draggable=true] div div')].map(e=>getComputedStyle(e).backgroundImage).filter(u=>u.startsWith('url'))")
        assert len(shown) == count and urls == count + (family == "Basic"), (family, urls, len(shown))
        seen |= set(shown)
        p.shot("family_" + family.lower())
    assert len(seen) == 71, len(seen)
    p.f.get_by_role("button", name="Direction", exact=True).first.click()
    before, box = image("Blinds"), tile("Blinds").bounding_box()
    p.page.mouse.move(box["x"] + box["width"] * .9, box["y"] + 15)
    p.page.wait_for_timeout(100)
    assert image("Blinds") != before, "moving over a tile plays it"

    # Dropped near the cut it goes on the clip that starts there, sits on the cut, and undo takes it away.
    p.js("()=>new Promise(r=>c.setState({sel:[]},r))")
    lane = p.f.locator("[data-track=V1] [data-lane]").bounding_box()
    tile("Blinds").drag_to(p.f.locator("[data-track=V1] [data-lane]"), target_position=dict(x=3 * 80 + 10, y=lane["height"] / 2))
    b = look("b")
    assert (b["trans"], b.get("transAlign"), b["transDur"]) == ("blinds", "center", .5), b
    p.undo()
    assert look("b")["trans"] == "none"
    p.f.evaluate("()=>c.trPut(c.state.clips.find(q=>q.id==='b'),'blinds')")

    # The handle: 40 px at 80 px a second on one side of a centred transition is 1 s more.
    grip = p.f.locator("[data-clip=b] [data-tr-grip=in]")
    p.drag(p.middle(grip), 40, 0)
    assert abs(look("b")["transDur"] - 1.5) < .04, look("b")["transDur"]
    p.undo()
    assert look("b")["transDur"] == .5, "one pull is one undo"
    p.drag(p.middle(p.f.locator("[data-clip=a] [data-tr-grip=out]")), -40, 0)
    assert abs(look("b")["transDur"] - 1.5) < .04
    p.select("b")
    p.shot("on_the_timeline")
    p.f.get_by_role("button", name="Hold last frame").click()
    stored = p.js("()=>{c.save(true);return saved[saved.length-1].video.seqs[0].clips.find(q=>q.id==='b')}")
    assert "transAlign" not in stored and "transDir" not in stored, stored


def looks_like_the_export(p, files, folder):
    """0.1 s after the cut of a 1 s transition: the preview's canvas against the export, small and in colour."""
    worst, rows = [], [r[0] for r in export.lane.ROWS]
    p.js("()=>c.state.media.forEach(m=>m.kind==='image'&&c.imgOf(m))")
    p.f.wait_for_function("c.state.media.every(m=>m.kind!=='image'||c.imgOf(m).naturalWidth)")
    for name in rows:
        clip = dict(trans=name, transDur=1., transAlign="center")
        p.f.evaluate("([q])=>new Promise(r=>c.setState(s=>({clips:s.clips.filter(k=>k.id==='a'||k.id==='b').map(k=>k.id==='b'?{...k,...q}:k),t:3.1,sel:[]}),r))", [clip])
        # Averaged in blocks, as ffmpeg's area scaling does; the browser's own scaling skips pixels.
        got = p.js("""()=>{c.tNow=3.1;c.draw(3.1);const cv=c.canvasRef.current,W=cv.width,H=cv.height,d=cv.getContext('2d').getImageData(0,0,W,H).data,w=%d,h=%d,n=W/w,sum=new Float64Array(w*h*4);
          for(let y=0;y<H;y++)for(let x=0;x<W;x++){const to=(Math.floor(y/n)*w+Math.floor(x/n))*4,at=(y*W+x)*4;for(let i=0;i<4;i++)sum[to+i]+=d[at+i]}
          return btoa(String.fromCharCode(...sum.map(v=>v/n/n)))}""" % (SW, SH))
        seen = base64.b64decode(got)
        clips = [dict(id="a", mediaId="a", track="v", start=0, speed=1, **{"in": 0, "out": 3}), dict(id="b", mediaId="b", track="v", start=3, speed=1, **{"in": 0, "out": 3}, **clip)]
        request = export.request(clips)
        request.update(output=dict(width=W, height=H, fps="30", container="webm"), range=dict(start=3.1, duration=.1), media=[dict(id=k, kind="image", w=W, h=H) for k in "ab"])
        request["render_context"]["colors"]["bg"] = [10, 10, 12, 1]     # --bg of everything drawn on film (ui/style.css), whatever the theme
        plan = export.graphmod.compile_graph(export.lane.expand(request), dict(a=str(files[0]), b=str(files[1])))
        graph = plan["filter_complex"].rsplit(";", 1)
        label = graph[1][1:graph[1].index("]")]
        raw = ffmpeg([*plan["input_arguments"], "-filter_complex", graph[0] + ";[aout]anullsink;[" + label + "]trim=end_frame=1,scale=%d:%d:flags=area,format=rgb24[v]" % (SW, SH),
                      "-map", "[v]", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"])
        off = sum(abs(seen[i * 4 + n] - raw[i * 3 + n]) for i in range(SW * SH) for n in range(3)) / (SW * SH * 3)
        worst.append((round(off, 1), name))
        if host.SHOTS and off > 2:
            both = b"".join(bytes(v for i in range(y * SW, y * SW + SW) for v in seen[i * 4:i * 4 + 3]) + raw[y * SW * 3:(y + 1) * SW * 3] for y in range(SH))
            ffmpeg(["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (SW * 2, SH), "-i", "pipe:0", "-vf", "scale=iw*6:-1:flags=neighbor", host.SHOTS / ("pair_" + name + ".png")], input=both)
    worst.sort(reverse=True)
    print("     difference of 255, worst first:", worst[:12])
    assert worst[0][0] < 4, worst[:12]


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as play:
        files = pictures(folder)
        host.serve = serve(files)
        browser = play.chromium.launch(headless=True, channel="msedge", args=["--disable-features=IsolateSandboxedIframes", "--disable-site-isolation-trials"])
        for check, more in ((tools, ()), (looks_like_the_export, (files, folder))):
            panel = host.Panel(browser)
            check(panel, *more)
            assert not panel.errors, (check.__name__, panel.errors)
            panel.page.close()
            print("PASS", check.__name__, flush=True)
        browser.close()
