"""Does the export look like the preview? The same frames from the real panel (hidden Edge) and from the real export
(render/graph.py with FFmpeg), one number per case, worst first.

Run:  py -3 tests/reference/compare.py [words of a case ...] [--out folder]

    py -3 tests/reference/compare.py glow "words: slide"     only the cases with one of these in their kind or name

The number is the root mean square of the difference over all pixels, in percent of full scale: 0 is the same picture,
1 is hardly seen, a title one letter away is 5 and more. "seen" is the share of pixels off by more than a tenth.
Every case leaves preview, export and difference (four times stronger) of its worst frame side by side in the folder
(default: the temp folder), and results.json holds every frame. Ends with 1 when a case is over its limit or fails."""
from __future__ import annotations

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import importlib
import io
import json
import mimetypes
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types

from PIL import Image, ImageChops, ImageStat

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import cases as made  # noqa: E402

package = types.ModuleType("reference_kit")
package.__path__ = [str(ROOT / "backend")]
sys.modules["reference_kit"] = package
load = lambda name: importlib.import_module("reference_kit." + name)
FPS = made.FPS
SITE = "http://kit.test"
HIDE = dict(creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
# A plain dark Appearance; every colour is another one, so a mixed-up token shows.
LOOK = {"--bg": "#101216", "--bg-panel": "#16191f", "--fg": "#f2f4f7", "--fg-inverse": "#ffffff", "--border": "#2c323d", "--border-light": "#3a4250", "--accent": "#3b82f6",
        "--red": "#ef4444", "--green": "#22c55e", "--blue": "#3b82f6", "--amber": "#f59e0b", "--purple": "#a855f7"}
PARENT = """<iframe id=p sandbox="allow-scripts" style="width:1500px;height:950px;border:0" src="/plugin-ui/island-media-kit/ui/index.html"></iframe><script>
const P=%s,L=%s,LOOK=%s;addEventListener('message',e=>{const m=e.data;if(!m?.method)return;const say=result=>e.source.postMessage({channel:'uefn-plugin-ui',id:m.id,ok:true,result},'*');
 if(m.method!=='plugin.call')return say(m.method==='theme.get'?{vars:LOOK}:{ok:true});const {method,params}=m.params;
 if(method==='imk_project_list')return say({ok:true,items:[{id:P.id,name:P.name,updated:1,revision:4,summary:{}}]});
 if(method==='imk_project_open')return say({ok:true,item:P,links:L,missing:[],later:[],ingest:{}});
 if(method==='imk_asset_links')return say({ok:true,links:Object.fromEntries(params.asset_ids.filter(a=>L[a]).map(a=>[a,L[a]])),missing:[],thumbs:{}});
 say({ok:true,items:[],item:{...P,revision:5},revision:5})});</script>"""
FIND = """() => { const r=document.getElementById('imk-root'),k=Object.keys(r).find(k=>k.startsWith('__reactContainer$'));
 let f=r[k].stateNode.current; while(f&&!(f.stateNode&&f.stateNode.renderVals))f=f.child; window.c=f.stateNode }"""
# A hair past the frame, as a playing preview is: on the frame itself a sum like 0.1 + 0.2 may land just before it.
PAST = 1e-4
EDGE = threading.Lock()


def ffmpeg():
    base = Path(os.environ.get("LOCALAPPDATA") or "")
    rows = [Path(os.environ.get("IMK_FFMPEG") or "none"), *sorted((base / "UEFN-Ducky/tools/ffmpeg").glob("*/ffmpeg.exe"), reverse=True), base / "Programs/UEFN Ducky/_internal/tools/ffmpeg/ffmpeg.exe",
            *sorted((base / "UEFN-Ducky/versions").glob("*/host/_internal/tools/ffmpeg/ffmpeg.exe"), reverse=True)]
    found = next((str(p) for p in rows if p.is_file()), None) or shutil.which("ffmpeg")
    if not found:
        raise SystemExit("No FFmpeg. Set IMK_FFMPEG to the one Ducky uses.")
    return found


def sequence(case):
    last = max(case["frames"]) + 2
    length = max(c["start"] + load("render.hooks").clip_length(c) for c in case["clips"])
    return dict(id="s1", name="Trailer 1", clips=case["clips"], lanes=made.LANES, markers=[], inPt=None, outPt=min(length, last / FPS), vMode="trailer", target=24, ga={}, aspect=case["aspect"], **case["sequence"])


def project(seq):
    media = [dict(m, asset_ref="asset-" + m["id"], mime="video/webm" if m["kind"] == "video" else "image/png", hue=48, duration=m.get("duration", 5)) for m in made.MEDIA]
    return dict(id="p1", name="Test island", revision=4, vCur="A", policy={}, variants={}, thumbs=dict(vCur="A"), video=dict(seqCur=seq["id"], seqs=[seq], media=media))


class Preview:
    """The panel with a made-up host. One project stays open; every case puts its clips on the timeline."""

    def __init__(self, play, paths):
        self.files = {"/media/" + p.name: p.read_bytes() for p in paths.values()}
        links = {"asset-" + i: dict(url=SITE + "/media/" + p.name, mime=mimetypes.guess_type(p.name)[0], size=p.stat().st_size) for i, p in paths.items()}
        first = dict(clips=[made.clip()], frames=[5], sequence={}, aspect="16:9")
        self.html = PARENT % (json.dumps(project(sequence(first))), json.dumps(links), json.dumps(LOOK))
        self.browser = play.chromium.launch(headless=True, channel="msedge", args=["--disable-features=IsolateSandboxedIframes", "--disable-site-isolation-trials"])
        self.page, self.errors = self.browser.new_page(viewport=dict(width=1500, height=950)), []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" and "Island Media Kit" in m.text else None)
        self.page.route("**/*", self.serve)
        self.page.goto(SITE + "/")
        self.frame = self.page.frames[1]
        self.frame.wait_for_function("document.body.innerText.includes('Test island')")
        self.frame.evaluate(FIND)
        self.frame.evaluate("()=>{c.openProject(c.state.projects[0])}")
        self.frame.wait_for_function("c.state.pid==='p1'&&!c.state.projectLoading")
        # loading: the panel thinks a project is being opened and saves nothing.
        self.frame.evaluate("async()=>{await IMK.fonts();c.loading=true;await new Promise(r=>c.setState({tab:'video',lOpen:false,rOpen:false},r))}")

    def serve(self, route):
        path, head = route.request.url[len(SITE):].split("?")[0], {"Access-Control-Allow-Origin": "*"}
        if path == "/":
            return route.fulfill(body=self.html, content_type="text/html")
        if path in self.files:
            body, kind = self.files[path], mimetypes.guess_type(path)[0]
            part = re.fullmatch(r"bytes=(\d+)-(\d*)", route.request.headers.get("range", ""))
            head["Accept-Ranges"] = "bytes"
            if not part:
                return route.fulfill(body=body, content_type=kind, headers=head)
            a, b = int(part[1]), min(len(body) - 1, int(part[2] or len(body)))
            return route.fulfill(status=206, body=body[a:b + 1], content_type=kind, headers={**head, "Content-Range": "bytes %d-%d/%d" % (a, b, len(body))})
        file = ROOT / path.split("/plugin-ui/island-media-kit/")[-1]
        # The self-check needs the real host.
        if file.name != "diagnostics.js" and "/plugin-ui/island-media-kit/" in path and file.is_file():
            return route.fulfill(body=file.read_bytes(), content_type=mimetypes.guess_type(file.name)[0] or "text/javascript", headers=head)
        route.fulfill(status=200, body="", content_type="text/javascript")

    def show(self, case):
        """The case on the timeline, and the colours, fonts and text sizes an export takes from the panel."""
        self.errors.clear()
        return self.frame.evaluate("""async seq=>{await new Promise(r=>c.setState({clips:seq.clips,lanes:seq.lanes,seqs:[seq],seqCur:seq.id,aspect:seq.aspect,sel:[],playing:false},r));
          return IMKRenderContext.capture(seq)}""", sequence(case))

    def picture(self, frame):
        url = self.frame.evaluate("""async t=>{c.seek(t);const wait=ms=>new Promise(r=>setTimeout(r,ms)),used=new Set(c.state.clips.map(q=>q.mediaId));let calm=0;
          for(let n=0;n<600&&calm<2;n++){c.sync(t,false);await wait(12);const films=Object.values(c.pool),stills=c.state.media.filter(m=>m.kind==='image'&&used.has(m.id)).map(m=>c.imgOf(m));
            const broken=films.find(e=>e.error);if(broken)throw Error('The panel cannot play a film: '+broken.error.message);
            calm=films.every(e=>!e.seeking&&e.readyState>=2)&&stills.every(i=>i&&i.complete&&i.naturalWidth)?calm+1:0}
          if(calm<2)throw Error('The panel did not finish loading.');c.draw(t);return c.canvasRef.current.toDataURL('image/png')}""", frame / FPS + PAST)
        if self.errors:
            raise RuntimeError("Panel: " + self.errors[0][:300])
        return Image.open(io.BytesIO(base64.b64decode(url.split(",")[1]))).convert("RGB")


def titles(request, folder, case):
    """The export's titles. On a busy PC the Edge that draws them can fail: tried three times, and the table says so."""
    for again in range(3):
        try:
            with EDGE:
                return load("edit.export_text").prepare_text_resources(request, folder)["resources"]
        except ValueError as error:
            if again == 2 or "runtime" not in str(error):
                raise
            case["retried"] = again + 1


def exported(exe, case, context, paths, folder):
    """{frame: picture} of the export for each frame looked at and the ones beside it."""
    request = load("render.spec").make_request(project(sequence(case)), "s1", "webm", context)
    resources = titles(request, folder / "text", case)
    plan = load("render.graph").compile_graph(request, {i: str(p) for i, p in paths.items()}, text_resources=resources)
    wanted = sorted({n for f in case["frames"] for n in (f - 1, f, f + 1) if 0 <= n < plan["frame_count"]})
    file = folder / (slug(case) + ".graph.txt")
    file.write_text(plan["filter_complex"] + ";[aout]anullsink;[vout]select='" + "+".join("eq(n,%d)" % n for n in wanted) + "',scale=in_color_matrix=bt709:in_range=tv,format=rgb24[picked]", encoding="utf-8")
    run = subprocess.run([exe, "-nostdin", "-v", "error", *plan["input_arguments"], "-/filter_complex", str(file), "-map", "[picked]", "-fps_mode", "passthrough", "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"],
                         capture_output=True, timeout=600, **HIDE)
    file.unlink()
    if run.returncode:
        raise RuntimeError("FFmpeg: " + run.stderr.decode(errors="replace").strip()[-300:])
    W, H = made.FRAMES[case["aspect"]]
    size = W * H * 3
    if len(run.stdout) != size * len(wanted):
        raise RuntimeError("The export has %d of %d frames" % (len(run.stdout) // size, len(wanted)))
    return {n: Image.frombytes("RGB", (W, H), run.stdout[i * size:(i + 1) * size]) for i, n in enumerate(wanted)}


def apart(a, b):
    """(root mean square, share of pixels off by more than a tenth), both in percent."""
    diff = ImageChops.difference(a, b)
    rms = (sum(v * v for v in ImageStat.Stat(diff).rms) / 3) ** .5 / 2.55
    r, g, b = diff.split()
    most = ImageChops.lighter(ImageChops.lighter(r, g), b).histogram()
    return rms, 100 * sum(most[26:]) / sum(most)


def slug(case):
    return re.sub(r"[^a-z0-9]+", "-", (case["kind"] + " " + case["name"]).lower()).strip("-")


def measure(case, seen, out_frames, folder):
    rows = []
    for frame, shown in seen.items():
        number, off = apart(shown, out_frames[frame])
        beside = {n: apart(shown, out_frames[n])[0] for n in (frame - 1, frame + 1) if n in out_frames}
        near = min(beside, key=beside.get, default=None)
        note = ("fits the export's frame %s better" % ("before" if near < frame else "after")) if near is not None and number > .5 and beside[near] < number * .6 else ""
        rows.append(dict(frame=frame, differs=round(number, 2), seen=round(off, 2), note=note))
    worst = max(rows, key=lambda r: r["differs"])
    a, b = seen[worst["frame"]], out_frames[worst["frame"]]
    W, H = a.size
    sheet = Image.new("RGB", (W * 3 // 2 + 20, H // 2), (128, 128, 128))
    for n, img in enumerate((a, b, ImageChops.difference(a, b).point(lambda v: min(255, v * 4)))):
        sheet.paste(img.resize((W // 2, H // 2), Image.LANCZOS), (n * (W // 2 + 10), 0))
    sheet.save(folder / (slug(case) + ".png"))
    row = dict(kind=case["kind"], name=case["name"], limit=case["limit"], frames=rows, **{k: worst[k] for k in ("frame", "differs", "seen", "note")})
    if case.get("retried"):
        row["note"] = ", ".join(filter(None, (row["note"], "the title was only drawn at try %d" % (case["retried"] + 1))))
    return row


def table(rows, missing):
    """Failures first, then by how much of its limit a case uses."""
    rows = sorted(rows, key=lambda r: -1e9 if r.get("error") else -r["differs"] / r["limit"])
    wide = max([len(r["kind"] + ": " + r["name"]) for r in rows] + [4])
    print("\n%-*s  %6s  %8s  %6s  %6s" % (wide, "case", "at", "differs", "limit", "seen"))
    for r in rows:
        name = r["kind"] + ": " + r["name"]
        if r.get("error"):
            print("%-*s  FAILED  %s" % (wide, name, r["error"]))
        else:
            over = r["differs"] > r["limit"]
            print("%-*s  %d:%05.2f  %6.2f %%  %4.1f %%  %5.1f %%  %s" % (wide, name, r["frame"] // FPS // 60, r["frame"] / FPS % 60, r["differs"], r["limit"], r["seen"], ", ".join(filter(None, ("TOO MUCH" if over else "", r["note"])))))
    for c in missing:
        print("%-*s  not there yet" % (wide, c["kind"] + ": " + c["name"]))
    bad = [r for r in rows if r.get("error") or r["differs"] > r["limit"]]
    print("\n%d cases: %d fine, %d too far apart or failed, %d not there yet" % (len(rows) + len(missing), len(rows) - len(bad), len(bad), len(missing)))
    return bad


def main():
    ask = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ask.add_argument("words", nargs="*")
    ask.add_argument("--out", type=Path, default=Path(tempfile.gettempdir()) / "imk-reference")
    options = ask.parse_args()
    folder = options.out.resolve()
    if folder == ROOT or ROOT in folder.parents:
        raise SystemExit("The pictures go outside the repository.")
    from playwright.sync_api import sync_playwright
    begun, exe = time.monotonic(), ffmpeg()
    shutil.rmtree(folder / "work", ignore_errors=True)
    (folder / "work").mkdir(parents=True)
    offered = dict(load("features").modules(print))
    fields = load("edit.fields")
    effects = load("effects.registry").EFFECTS if "effects" in offered else []
    chosen = [c for c in made.every(load("edit.presets"), effects) if not options.words or any(w.lower() in (c["kind"] + ": " + c["name"]).lower() for w in options.words)]
    there = [c for c in chosen if all(name in fields.known(where) for where, name in c["needs"])]
    for c in there:
        # What the editor would store: checked, corrected, defaults left out.
        for clip in c["clips"]:
            added = {k: clip.pop(k) for k in list(clip) if k in fields.known("clip")}
            fields.apply("clip", clip, added)
        fields.apply("sequence", c["sequence"], dict(c["sequence"]))
    if "masks" in offered:
        load("masks.shapes").FOLDER[0] = lambda: folder / "work" / "masks"
    if "speech" in offered:
        load("speech.captions_draw").FOLDER[0] = lambda name: folder / "work" / name
    paths, rows, waiting = made.make_media(exe, folder / "work"), [], []

    def one(case, seen, context):
        try:
            return measure(case, seen, exported(exe, case, context, paths, folder / "work"), folder)
        except Exception as error:
            return dict(kind=case["kind"], name=case["name"], limit=case["limit"], error=" ".join(("%s: %s" % (type(error).__name__, error)).split())[:400])

    def collect(most):
        while len(waiting) > most:
            row = waiting.pop(0).result()
            rows.append(row)
            print("%3d/%d  %s: %s  %s" % (len(rows), len(there), row["kind"], row["name"], row.get("error") or "%.2f %%" % row["differs"]), flush=True)

    with sync_playwright() as play, ThreadPoolExecutor(2) as pool:
        preview = Preview(play, paths)
        for case in there:
            try:
                context = preview.show(case)
                seen = {f: preview.picture(f) for f in case["frames"]}
            except Exception as error:
                rows.append(dict(kind=case["kind"], name=case["name"], limit=case["limit"], error="preview: " + " ".join(str(error).split())[:400]))
                continue
            waiting.append(pool.submit(one, case, seen, context))
            collect(3)
        collect(0)
        preview.browser.close()
    shutil.rmtree(folder / "work", ignore_errors=True)
    (folder / "results.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    bad = table(rows, [c for c in chosen if c not in there])
    print("%d s. Pictures and every frame: %s" % (time.monotonic() - begun, folder))
    return int(bool(bad))


if __name__ == "__main__":
    raise SystemExit(main())
