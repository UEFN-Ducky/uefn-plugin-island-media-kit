"""One chosen window as a scene source, always through the binding Capture resolves: never by title alone.

Windows sends a picture of a window only when it changes. The relay repeats the newest one at the
scene's rate, so a window that stands still does not hold the scene up.
"""
from __future__ import annotations

import subprocess
import threading
import time

try:
    from ..stream import engine, program, sources
except ImportError:
    from stream import engine, program, sources


def resolve(target):
    """The Binding of a picked window: a binding id, uefn, fortnite or a title only one window has."""
    if isinstance(target, dict):
        target = target.get("id") or target.get("window") or target.get("title")
    target = str(target or "").strip()
    if target in ("uefn", "fortnite"):
        return sources.resolve(target)
    return sources.resolve(dict(kind="window", window=target))


def picture(binding, fps) -> list[str]:
    """ffmpeg input args for the window itself, by handle."""
    sources.windows.check(binding.id)  # refuses a minimized one with the reason
    return ["-f", "lavfi", "-i", "gfxcapture=hwnd=%d:max_framerate=%d:resize_mode=scale_aspect,hwdownload,format=bgra"
            % (binding.hwnd, fps)]


class Relay:
    """The window drawn into its box, handed to the scene as a steady stream of raw frames."""

    def __init__(self, target, w, h, fps, fit, clear):
        self.binding = resolve(target)
        args = picture(self.binding, fps)
        self.w, self.h, self.fps = w, h, fps
        self.format = "yuva420p" if clear and fit == "contain" else "yuv420p"
        self.size = w * h * 3 // 2 + (w * h if self.format == "yuva420p" else 0)
        look = {"stretch": "scale=%d:%d" % (w, h),
                "cover": "scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d" % (w, h, w, h)}.get(
            fit, "scale=%d:%d:force_original_aspect_ratio=decrease,format=yuva420p,pad=%d:%d:(ow-iw)/2:(oh-ih)/2:black@%d"
            % (w, h, w, h, 0 if clear else 1))
        self.latest, self.stopping = None, threading.Event()
        self.door, self.address = program.listen()
        try:
            self.proc = subprocess.Popen(
                [engine.find_ffmpeg(), "-hide_banner", "-loglevel", "error", "-nostdin", *args, "-vf",
                 look + ",scale=out_color_matrix=bt709:out_range=tv,format=" + self.format, "-an",
                 # one thread: with more, ffmpeg holds a still window's last picture back until the next one
                 "-fps_mode", "passthrough", "-c:v", "rawvideo", "-threads", "1", "-flush_packets", "1", "-f", "rawvideo", "pipe:1"],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0,
                creationflags=program.LIVE_FLAGS)
        except OSError:
            self.door.close()
            raise ValueError("The window can't be captured.") from None
        self.threads = [threading.Thread(target=f, name="imk-stream-window", daemon=True) for f in (self._read, self._serve)]
        for t in self.threads:
            t.start()

    def args(self) -> list[str]:
        return ["-f", "rawvideo", "-pix_fmt", self.format, "-s", "%dx%d" % (self.w, self.h), "-r", str(self.fps),
                "-i", self.address]

    def ok(self) -> bool:
        """False as soon as the window, or its capture, is gone."""
        return self.proc.poll() is None and sources.still_there(self.binding)

    def _read(self):
        try:
            while not self.stopping.is_set():
                frame = bytearray(self.size)
                view, got = memoryview(frame), 0
                while got < self.size:
                    n = self.proc.stdout.readinto(view[got:])
                    if not n:
                        return
                    got += n
                self.latest = frame
        except (OSError, ValueError):
            pass
        finally:
            self.latest = None  # nothing of a window that is gone is kept

    def _serve(self):
        conn = program.accept(self.door, lambda: not self.stopping.is_set(), timeout=60)
        if conn is None:
            return
        with conn:
            began, n = None, 0
            try:
                while not self.stopping.is_set():
                    frame = self.latest
                    if frame is None:
                        if began is not None:
                            return
                        time.sleep(.005)
                        continue
                    began = began or time.monotonic()
                    conn.sendall(frame)
                    n += 1
                    wait = began + n / self.fps - time.monotonic()
                    if wait > 0:
                        time.sleep(wait)
                    elif wait < -1:
                        began, n = time.monotonic(), 0
            except OSError:
                pass

    def close(self):
        self.stopping.set()
        program.end(self.proc)
        for t in self.threads:
            t.join(5)
