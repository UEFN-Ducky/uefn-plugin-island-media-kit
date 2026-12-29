"""Motion frames without the panel: the scene drawn in an isolated, installed Edge (headless).

Same sandbox as the panel's iframe (a CSP that allows nothing from outside) and the same call,
``render(t, ctx, w, h)`` on ``<canvas id="stage">`` resized each frame, so a hidden or closed
panel draws the same frames. One Edge run draws a batch of frames and hands them back as PNGs
in its DOM dump, stopping early once the batch reaches ``MAX_BATCH_BYTES`` (a 1080p frame can be
several MB of PNG); the next run continues there. A disposable profile lives in OS scratch.
"""
from __future__ import annotations
import base64
import html as htmllib
import json
import re
import secrets
import tempfile
from pathlib import Path

from ..edit import export_canvas

CSP = "default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'"
BATCH = 30
TIMEOUT = 180
MAX_BATCH_BYTES = 24 * 1024 * 1024  # base64 PNG per Edge run; bigger DOM dumps stall Edge

# Runs after load so inline data: pictures are decoded; the result is text, so the dump escapes it.
_HARNESS = ('<script>addEventListener("load",()=>{const q=JOB,out=[];let r,size=0;try{'
            'let c=document.getElementById("stage");if(!c){c=document.createElement("canvas");document.body.appendChild(c)}'
            'for(const t of q.times){c.width=q.w;c.height=q.h;const x=c.getContext("2d");x.clearRect(0,0,q.w,q.h);'
            'render(t,x,q.w,q.h);const f=c.toDataURL("image/png").split(",")[1];out.push(f);size+=f.length;if(size>q.max)break}r={frames:out}}'
            'catch(e){r={error:String(e&&e.message||e)}}'
            'const p=document.createElement("pre");p.id="MARK";p.textContent=JSON.stringify(r);document.body.appendChild(p)})</script>')


def available():
    try:
        export_canvas.edge_runtime()
        return True
    except ValueError:
        return False


def draw_frames(html, times, size, timeout=TIMEOUT, max_bytes=MAX_BATCH_BYTES):
    """PNG bytes of ``render(t)`` for the first times in ``times`` at ``size`` (w, h): all of them, or
    fewer (at least one) once ``max_bytes`` of frames are drawn. Raises RuntimeError."""
    w, h = int(size[0]), int(size[1])
    try:
        runtime = export_canvas.edge_runtime()
    except ValueError as exc:
        raise RuntimeError(str(exc))
    mark = "imk" + secrets.token_hex(8)
    job = json.dumps(dict(w=w, h=h, max=int(max_bytes), times=[float(t) for t in times])).replace("<", "\\u003c")
    page = ('<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="' + CSP
            + '"><body style="margin:0">' + str(html) + _HARNESS.replace("JOB", job).replace("MARK", mark))
    with tempfile.TemporaryDirectory(prefix="imk-motion-") as folder:
        root = Path(folder)
        target = root / "scene.html"
        target.write_text(page, encoding="utf-8")
        try:
            raw = export_canvas._run([str(runtime), "--headless=new", "--disable-gpu", "--no-first-run",
                                      "--no-default-browser-check", "--disable-background-networking",
                                      "--disable-component-update", "--disable-extensions",
                                      "--user-data-dir=" + str(root / "profile"), "--virtual-time-budget=5000",
                                      "--dump-dom", target.as_uri()], None, timeout=timeout)
        except (ValueError, InterruptedError) as exc:
            raise RuntimeError("Edge could not draw the motion frames: %s" % exc)
    found = re.search(rb'<pre id="' + mark.encode() + rb'">(.*?)</pre>', raw, re.S)
    if not found:
        raise RuntimeError("Edge drew no motion frames (it wrote %d bytes)." % len(raw))
    result = json.loads(htmllib.unescape(found[1].decode("utf-8")))
    if "error" in result:
        raise RuntimeError("The motion scene failed to draw: %s" % str(result["error"])[:200])
    frames = [base64.b64decode(f, validate=True) for f in result.get("frames") or []]
    if not frames or len(frames) > len(times):
        raise RuntimeError("Edge drew %d of %d motion frames." % (len(frames), len(times)))
    return frames


class HeadlessRasterizer:
    """``rasterizer(html, t, index, size)`` that draws a batch per Edge run once ``prepare`` told it
    every frame time (a run may return fewer; the rest come next call); without prepare one frame.
    With a ``crew`` (``film_crew.FilmCrew``) a longer plan is drawn by several Edges at once; where that
    does not get going, the batches do it."""

    def __init__(self, draw=draw_frames, batch=BATCH, crew=None):
        self.draw, self.batch, self.crew = draw, batch, crew
        self.plan, self.got, self.at_work = None, {}, None

    def prepare(self, html, times, size):
        self.close()
        self.plan = (str(html), list(times), (int(size[0]), int(size[1])))
        self.got.clear()

    def close(self):
        if self.at_work:
            self.at_work.close()
        self.at_work = None

    def _from_crew(self, html, index, size):
        """The frame from the crew, or None where the batches have to draw it."""
        if index == 0 and self.crew and self.plan and self.plan[0] == str(html) and self.plan[2] == size and len(self.plan[1]) > self.batch:
            self.at_work = self.crew(*self.plan)
        if not self.at_work:
            return None
        try:
            frame = self.at_work.frame(index)
        except OSError:  # it never got going; an error in the scene itself is a RuntimeError and stops the render
            self.close()
            return None
        if index == len(self.plan[1]) - 1:
            self.close()
        return frame

    def __call__(self, html, t, index, size):
        index = int(index)
        frame = self._from_crew(html, index, (int(size[0]), int(size[1])))
        if frame is not None:
            return frame
        if index not in self.got:
            frames = [(index, float(t))]
            if self.plan and self.plan[0] == str(html) and self.plan[2] == (int(size[0]), int(size[1])):
                times = self.plan[1]
                frames += [(i, times[i]) for i in range(index + 1, min(index + self.batch, len(times)))]
            drawn = self.draw(html, [ft for _, ft in frames], size)
            self.got.update(zip((i for i, _ in frames), drawn))
        return self.got.pop(index)
