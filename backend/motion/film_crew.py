"""Several hidden Edges draw one long scene together.

``headless.draw_frames`` starts an Edge for every batch and reads the pictures from its page dump: fine for a
title, minutes of waiting for a film. Here a few Edges stay open, ask a receiver on this PC for the next frames
and hand each picture over as soon as it is drawn. Same page rules (nothing from outside; the page may only talk
to its receiver), same call, same canvas, so the pictures are the same.
"""
from __future__ import annotations
import base64
import json
import os
import secrets
import signal
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from ..edit import export_canvas

WORKERS = max(2, min(6, (os.cpu_count() or 4) // 3))
AHEAD = 90      # pictures waiting for the encoder at most
AT_A_TIME = 5
FRESH = 90      # frames after which a page starts over, so its memory does not grow
FIRST = 45.     # seconds until the first picture must be there
NEXT = 120.     # seconds between two pictures at most
CSP = "default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'"

_HARNESS = """<script>addEventListener("load",async()=>{
const say=async(where,body)=>{for(let n=0;;n++){try{return await fetch(where,body==null?{}:{method:"POST",body})}catch(e){if(n>20)throw e;await new Promise(r=>setTimeout(r,200+100*n))}}};
let c=document.getElementById("stage");if(!c){c=document.createElement("canvas");document.body.appendChild(c)}
try{for(let made=0;;){if(made>=FRESH){location.reload();return}const todo=await(await say("next")).json();if(!todo.length)return;
for(const [i,t] of todo){c.width=WIDE;c.height=HIGH;const x=c.getContext("2d");x.clearRect(0,0,WIDE,HIGH);render(t,x,WIDE,HIGH);
const f=c.toDataURL("image/png").split(",")[1];if(!f)throw new Error("frame "+i+" is empty");await say("frame/"+i,f);made++}}}
catch(e){await say("error",String(e&&e.message||e))}})</script>"""


class _Desk(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64

    def handle_error(self, request, client_address):
        pass  # an Edge that is closed at the end drops its line


class FilmCrew:
    """``frame(index)`` gives the PNG of that frame, in order; ``close()`` ends every Edge. ``frame`` raises OSError
    when the crew never got going and RuntimeError when the scene breaks or the pictures stop coming."""

    def __init__(self, html, times, size, workers=WORKERS):
        self.times, self.size = [float(t) for t in times], (int(size[0]), int(size[1]))
        self.lock, self.got = threading.Condition(), {}
        self.asked = self.taken = 0
        self.begun = self.over = False
        self.error = ""
        self.edges, self.folders, self.desk = [], [], None
        harness = _HARNESS.replace("FRESH", str(FRESH)).replace("WIDE", str(self.size[0])).replace("HIGH", str(self.size[1]))
        self.page = ('<!doctype html><meta charset="utf-8"><body style="margin:0">' + str(html) + harness).encode("utf-8")
        self.workers = min(workers, max(1, len(self.times) // AT_A_TIME))

    def _start(self):
        try:
            runtime = export_canvas.edge_runtime()
        except ValueError as exc:
            raise OSError(str(exc))
        door = "/" + secrets.token_urlsafe(18) + "/"
        crew = self

        class Answer(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def reply(self, body, kind="application/json", code=200):
                self.send_response(code)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Content-Security-Policy", CSP)
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path == door:
                    return self.reply(crew.page, "text/html; charset=utf-8")
                if self.path == door + "next":
                    return self.reply(json.dumps(crew._next()).encode("ascii"))
                self.reply(b"", code=404)

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                if not self.path.startswith(door):
                    return self.reply(b"", code=404)
                crew._take(self.path[len(door):], body)
                self.reply(b"{}")

        self.desk = _Desk(("127.0.0.1", 0), Answer)
        threading.Thread(target=self.desk.serve_forever, name="imk-film-crew", daemon=True).start()
        env = {k: v for k, v in os.environ.items() if k.upper() != "__COMPAT_LAYER"}  # see export_canvas._run
        quiet = dict(creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS) if sys.platform == "win32" else dict(start_new_session=True)
        for _ in range(self.workers):
            self.folders.append(tempfile.TemporaryDirectory(prefix="imk-film-", ignore_cleanup_errors=True))
            self.edges.append(subprocess.Popen(
                [str(runtime), "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-background-networking",
                 "--disable-component-update", "--disable-extensions", "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
                 "--user-data-dir=" + self.folders[-1].name, "http://127.0.0.1:%d%s" % (self.desk.server_port, door)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env, **quiet))

    def _next(self):
        with self.lock:
            while self.asked - self.taken > AHEAD and not self.over:
                self.lock.wait(1)
            if self.over:
                return []
            first = self.asked
            self.asked = min(first + AT_A_TIME, len(self.times))
            return [[i, self.times[i]] for i in range(first, self.asked)]

    def _take(self, what, body):
        with self.lock:
            if what == "error":
                self.error = body.decode("utf-8", "replace")[:200] or "unknown"
            elif what.startswith("frame/") and what[6:].isdigit():
                try:
                    self.got[int(what[6:])] = base64.b64decode(body, validate=True)
                except ValueError:
                    self.error = "a picture arrived broken"
            self.lock.notify_all()

    def frame(self, index):
        if not self.edges:
            self._start()
        until = time.monotonic() + (NEXT if self.begun else FIRST)
        with self.lock:
            while index not in self.got:
                if self.error:
                    raise RuntimeError("The motion scene failed to draw: " + self.error)
                left = until - time.monotonic()
                if left <= 0 or all(e.poll() is not None for e in self.edges):
                    raise (RuntimeError if self.begun else OSError)("The hidden Edges stopped drawing at frame %d." % index)
                self.lock.wait(min(left, 1))
            self.begun = True
            self.taken = index + 1
            self.lock.notify_all()
            return self.got.pop(index)

    def close(self):
        with self.lock:
            if self.over:
                return
            self.over = True
            self.got.clear()
            self.lock.notify_all()
        for edge in self.edges:
            try:
                if sys.platform == "win32":
                    subprocess.run(["taskkill", "/T", "/F", "/PID", str(edge.pid)], capture_output=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
                else:
                    os.killpg(edge.pid, signal.SIGKILL)
                edge.wait(10)
            except (OSError, subprocess.SubprocessError):
                pass
        if self.desk:
            self.desk.shutdown()
            self.desk.server_close()
        for folder in self.folders:
            folder.cleanup()
