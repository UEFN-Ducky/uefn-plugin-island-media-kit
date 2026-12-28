"""A web page or HTML file as a scene source: an isolated headless Edge takes its picture again and again.

Without ``network`` the page reaches nothing: every host name is unknown to it and its proxy is a dead end.
"""
from __future__ import annotations

import os
import struct
import subprocess
import threading
import time
import zlib
from pathlib import Path

try:
    from ..edit import export_canvas
    from ..stream import program
except ImportError:
    from backend.edit import export_canvas
    from stream import program

RATE = 4  # pictures per second handed to ffmpeg; the page itself is drawn every refresh_s


def clear_png(w: int, h: int) -> bytes:
    def part(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + part(b"IDAT", zlib.compress(bytes((w * 4 + 1) * h), 1)) + part(b"IEND", b""))


def command(runtime, source, w, h, shot, profile) -> list[str]:
    url = source["url"]
    if os.path.isfile(url):
        url = Path(url).resolve().as_uri()
    cut = [] if source["network"] else ["--host-resolver-rules=MAP * ~NOTFOUND", "--proxy-server=http://127.0.0.1:9",
                                        "--proxy-bypass-list=<-loopback>"]
    return [str(runtime), "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
            "--disable-background-networking", "--disable-component-update", "--disable-extensions", "--mute-audio",
            "--hide-scrollbars", "--default-background-color=00000000", "--force-device-scale-factor=1",
            "--user-data-dir=" + profile, "--window-size=%d,%d" % (w, h), "--virtual-time-budget=3000",
            "--timeout=15000", *cut, "--screenshot=" + shot, url]


class Page:
    def __init__(self, source, w, h, folder):
        self.runtime = export_canvas.edge_runtime()  # ValueError when there is no Edge
        self.source, self.w, self.h = source, w, h
        self.shot, self.profile = os.path.join(folder, source["id"] + ".png"), os.path.join(folder, source["id"] + "-edge")
        self.image, self.proc = clear_png(w, h), None
        self.stopping = threading.Event()
        self.door, self.address = program.listen()
        self.threads = [threading.Thread(target=f, name="imk-stream-page", daemon=True) for f in (self._draw, self._serve)]
        for t in self.threads:
            t.start()

    def args(self) -> list[str]:
        return ["-f", "png_pipe", "-framerate", str(RATE), "-i", self.address]

    def _draw(self):
        env = {k: v for k, v in os.environ.items() if k.upper() != "__COMPAT_LAYER"}
        while not self.stopping.is_set():
            try:
                if os.path.exists(self.shot):
                    os.remove(self.shot)
                self.proc = subprocess.Popen(command(self.runtime, self.source, self.w, self.h, self.shot, self.profile),
                                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                             env=env, creationflags=program.NO_WINDOW)
                end = time.monotonic() + 30
                while self.proc.poll() is None and time.monotonic() < end and not self.stopping.wait(.1):
                    pass
                program.end(self.proc)
                with open(self.shot, "rb") as fh:
                    data = fh.read()
                if data[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", data[16:24]) == (self.w, self.h):
                    self.image = data
            except OSError:
                pass  # keep the last picture
            self.stopping.wait(self.source["refresh_s"])

    def _serve(self):
        conn = program.accept(self.door, lambda: not self.stopping.is_set(), timeout=60)
        if conn is None:
            return
        with conn:
            try:
                while not self.stopping.is_set():
                    conn.sendall(self.image)
                    self.stopping.wait(1 / RATE)
            except OSError:
                pass

    def close(self):
        self.stopping.set()
        program.end(self.proc)
        for t in self.threads:
            t.join(5)
