"""The picture of one window and its sound, handed to ffmpeg on one clock, with a privacy stop.

ffmpeg reads a window named ``imk-window:<binding id>`` and sound named ``imk-sound:<spec>`` (audio.py).
``wayland.popen`` sends such a command here every time ffmpeg starts, so a first start and a reconnect
both check that it is still the same window. A lost window turns into a grey slate and every sound,
microphones too, goes silent. That stays so until :meth:`Feed.rebind` names a window again.

The window comes from its own small ffmpeg (``gfxcapture``, Windows Graphics Capture by handle). It only
sends a picture when the window draws, so the last one is repeated here to keep a stream moving.
"""
from __future__ import annotations

import ctypes
import json
import os
import subprocess
import threading
import time
import uuid
from array import array

from . import audio, wayland, windows

WINDOW = "imk-window:"
NO_CURSOR = "capture_cursor=0:"  # the recording settings write the same in (session.hide_cursor)
FRAME = 4  # bytes of one stereo 16-bit sample
READY, FULL = int(0.04 * audio.RATE) * FRAME, int(0.4 * audio.RATE) * FRAME
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class SourceGone(wayland.PortalUnavailable):
    """The source can't be opened now; starting again by itself would not help."""


def window_input(binding, fps, width=0, height=0, cursor=True) -> list:
    """ffmpeg input args for a bound window. The picture keeps this size even when the window changes."""
    _hwnd, own_w, own_h = windows.check(binding.id)
    width, height = (width or own_w) // 2 * 2, (height or own_h) // 2 * 2
    return ["-thread_queue_size", "16", "-f", "rawvideo", "-pixel_format", "nv12", "-video_size", "%dx%d" % (width, height),
            "-framerate", str(int(fps)), "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709",
            "-color_trc", "bt709", "-i", "%s%s?gfxcapture=%s%d:%d:%d" % (
                WINDOW, binding.id, "" if cursor else NO_CURSOR, width, height, int(fps))]


def needed(cmd) -> bool:
    return any(str(a).startswith((WINDOW, audio.PREFIX)) for a in cmd)


class Pipe:
    """One named pipe with a random name and room for one client on this computer."""

    def __init__(self, read=False, size=1 << 20):
        from ctypes import wintypes as w
        self.name = r"\\.\pipe\imk-" + uuid.uuid4().hex
        self._kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        make = self._kernel.CreateNamedPipeW
        make.argtypes = [w.LPCWSTR] + [w.DWORD] * 6 + [w.LPVOID]
        make.restype = w.HANDLE
        self._kernel.ConnectNamedPipe.argtypes = [w.HANDLE, w.LPVOID]
        self._kernel.SetNamedPipeHandleState.argtypes = [w.HANDLE, w.LPVOID, w.LPVOID, w.LPVOID]
        # first instance only, no remote clients, not blocking until somebody is connected
        # (both ways for reading too: a read-only end is not allowed to switch to blocking)
        self._handle = make(self.name, (3 if read else 2) | 0x80000, 0x8 | 0x1, 1, size, size, 0, None)
        if self._handle in (None, ctypes.c_void_p(-1).value):
            raise SourceGone("The capture could not be connected to ffmpeg.")
        import msvcrt
        self.fd = msvcrt.open_osfhandle(self._handle, os.O_BINARY | (os.O_RDONLY if read else 0))

    def connect(self, stop) -> bool:
        while not stop.is_set():
            self._kernel.ConnectNamedPipe(self._handle, None)
            if ctypes.get_last_error() == 535:  # ERROR_PIPE_CONNECTED
                mode = ctypes.c_uint32(0)
                return bool(self._kernel.SetNamedPipeHandleState(self._handle, ctypes.byref(mode), None, None))
            stop.wait(0.002)
        return False

    def write(self, data):
        view = memoryview(data)
        while view:
            view = view[os.write(self.fd, view):]

    def close(self):
        fd, self.fd = self.fd, None
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass


class _Grabber:
    """The small ffmpeg that reads one window by handle; keeps its newest picture."""

    def __init__(self, ffmpeg, hwnd, width, height, fps, cursor):
        self.stop, self.first, self.ended = threading.Event(), threading.Event(), threading.Event()
        self.bytes, self.said = width * height * 3 // 2, ""
        self._spare = [bytearray(self.bytes) for _ in range(3)]
        self._newest = self._used = None
        self._lock = threading.Lock()
        self.pipe = Pipe(read=True, size=min(self.bytes * 2, 1 << 24))
        graph = ("gfxcapture=hwnd=%d:max_framerate=%d:width=%d:height=%d:resize_mode=scale_aspect:capture_cursor=%d,"
                 "hwdownload,format=bgra,scale=out_color_matrix=bt709:out_range=tv,format=nv12"
                 % (hwnd, fps, width, height, cursor))
        try:
            self.proc = subprocess.Popen(
                [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-f", "lavfi", "-i", graph,
                 # one thread: with more, ffmpeg holds a still window's last picture back until the next one
                 "-fps_mode", "passthrough", "-c:v", "rawvideo", "-threads", "1", "-flush_packets", "1",
                 "-f", "rawvideo", self.pipe.name],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=_NO_WINDOW)
        except OSError as exc:
            self.pipe.close()
            raise SourceGone("ffmpeg could not start.") from exc
        threading.Thread(target=self._read, name="imk-window-reader", daemon=True).start()
        threading.Thread(target=self._wait, name="imk-window-end", daemon=True).start()

    def _wait(self):
        self.said = self.proc.stderr.read()[-400:].decode("utf-8", "replace").strip()  # until it ends
        self.proc.stderr.close()
        self.proc.wait()
        self.stop.set()
        self.ended.set()

    def _read(self):
        try:
            if not self.pipe.connect(self.stop):
                return
            with open(self.pipe.fd, "rb", buffering=0, closefd=False) as source:
                while True:
                    with self._lock:
                        back = next(b for b in self._spare if b is not self._newest and b is not self._used)
                    view = memoryview(back)
                    while view:
                        got = source.readinto(view)
                        if not got:
                            return
                        view = view[got:]
                    with self._lock:
                        self._newest = back
                    self.first.set()
        except (OSError, ValueError):
            pass
        finally:
            self.ended.set()
            self.pipe.close()

    def picture(self):
        """The newest picture, safe to read until the next call."""
        with self._lock:
            self._used = self._newest
            return self._used

    def close(self):
        self.stop.set()
        self.ended.set()
        if self.proc.poll() is None:
            self.proc.kill()  # not waited for: a privacy stop must not hang on it (the end thread reaps it)


class _Source:
    """One sound source: what was heard but not yet sent."""

    def __init__(self, track):
        self.track, self.label = track, track["label"]
        self.muted, self.peak = False, 0
        self.listener = None
        self._held, self._going, self._lock = bytearray(), False, threading.Lock()

    def push(self, data):
        with self._lock:
            self._held += data
            if len(self._held) > FULL:  # the clocks drifted, or nobody reads: keep only the newest
                del self._held[:len(self._held) - READY]

    def clear(self):
        with self._lock:
            self._held.clear()
            self._going = False

    def take(self, count) -> bytes:
        """``count`` bytes, silence where nothing was heard."""
        with self._lock:
            if not self._going and len(self._held) < max(READY, count):
                return bytes(count)
            data = bytes(self._held[:count])
            del self._held[:count]
            self._going = len(data) == count
        return data.ljust(count, b"\0")


class Feed:
    """Feeds one ffmpeg run. state: live, or lost once the window went away (slate and silence)."""

    listen = staticmethod(audio.Listener)  # tests put their own sound source here

    def __init__(self, cmd):
        self.ffmpeg, self.argv = str(cmd[0]), [str(a) for a in cmd]
        self.state, self.message, self.notes = "live", "", []
        self._stop, self._change = threading.Event(), threading.Lock()
        self._threads, self._pipes, self.sources = [], [], []
        self.bound, self._grabber, self._began = "", None, None
        try:
            self._open()
        except BaseException:
            self.close()
            raise

    def _open(self):
        for at, arg in enumerate(self.argv):
            if arg.startswith(WINDOW):
                self.bound, _, rest = arg[len(WINDOW):].partition("?")
                rest = rest.partition("=")[2]
                self._size = (*(int(x) for x in rest.replace(NO_CURSOR, "").split(":")), int(NO_CURSOR not in rest))
                self._grabber = self._grab()
                self._plug(at, self._send_picture, self._size[0] * self._size[1] * 3)
            elif arg.startswith(audio.PREFIX):
                spec = json.loads(arg[len(audio.PREFIX):])
                self.bound = self.bound or spec["bind"]
                self.sources = [_Source(t) for t in spec["tracks"]]
                for source in self.sources:
                    self._hear(source)
                self._plug(at, self._send_sound, audio.RATE * FRAME * len(self.sources) // 5)
        if self.bound:
            self._thread(self._watch)

    def _grab(self):
        width, height, fps, cursor = self._size
        try:
            hwnd, _w, _h = windows.check(self.bound)
        except windows.SourceUnavailable as exc:
            raise SourceGone(str(exc)) from None
        grabber = _Grabber(self.ffmpeg, hwnd, width, height, fps, cursor)
        until = time.monotonic() + 15  # a loaded PC needs several seconds to start it
        while not grabber.ended.is_set() and not self._stop.is_set() and time.monotonic() < until:
            if grabber.first.wait(0.05):
                return grabber
        grabber.close()
        raise SourceGone(("Windows gave no picture of the chosen window. Nothing else was captured instead. "
                          + grabber.said[-160:]).strip())

    def _hear(self, source):
        track = source.track
        key = windows.parse(self.bound)
        if track["src"] == "app" and not key:
            raise SourceGone("App sound needs a chosen window.")
        source.listener = self.listen(track["src"], track["id"], key[1] if key else 0, source.push)
        if not source.listener.wait_ready():
            text = "%s sound is not available: %s." % (source.label, source.listener.error or "no answer")
            if not track.get("optional"):
                raise SourceGone(text)
            self.notes.append(text)

    def _plug(self, at, send, size):
        pipe = Pipe(size=min(size, 1 << 24))
        self._pipes.append(pipe)
        self.argv[at] = pipe.name
        self._thread(self._serve, pipe, send)

    def _thread(self, target, *args):
        thread = threading.Thread(target=target, args=args, name="imk-feed", daemon=True)
        self._threads.append(thread)
        thread.start()

    def _serve(self, pipe, send):
        try:
            if pipe.connect(self._stop):
                send(pipe)
        except (OSError, ValueError):
            pass  # ffmpeg ended
        finally:
            pipe.close()

    def _send_picture(self, pipe):
        width, height, fps, _cursor = self._size
        slate = b"\x7e" * (width * height) + b"\x80" * (width * height // 2)  # neutral grey
        self._began = time.monotonic()
        sent = 0
        while not self._stop.wait(max(0.0, self._began + sent / fps - time.monotonic())):
            grabber = self._grabber
            shown = self.state == "live" and grabber and not grabber.ended.is_set()
            pipe.write((grabber.picture() if shown else None) or slate)
            sent += 1

    def _send_sound(self, pipe):
        # The picture was opened first: silence for the time since then puts both on one clock.
        now = time.monotonic()
        began, sent, count = self._began or now, 0, len(self.sources)
        for source in self.sources:
            source.clear()
        pipe.write(bytes(int((now - began) * audio.RATE) * FRAME * count))
        sent = int((now - began) * audio.RATE)
        while not self._stop.wait(0.01):
            due = int((time.monotonic() - began) * audio.RATE)
            size = due - sent
            if size <= 0:
                continue
            block = array("I", bytes(size * FRAME * count))
            for i, source in enumerate(self.sources):
                data = source.take(size * FRAME)
                if source.muted or self.state != "live":
                    continue
                samples = array("h", data)
                source.peak = max(source.peak, max(samples), -min(samples))
                block[i::count] = array("I", data)
            pipe.write(block.tobytes())
            sent = due

    def _watch(self):
        """Privacy stop within a tenth of a second, and a new reader when only the capture broke."""
        retry = 0.0
        while not self._stop.wait(0.1):
            with self._change:
                if self.state != "live":
                    continue
                if not windows.still_there(self.bound):
                    self._lose("The captured window was closed. Pick a window to go on.")
                elif self._grabber and self._grabber.ended.is_set() and time.monotonic() > retry:
                    self._grabber.close()
                    retry = time.monotonic() + 2
                    self.notes = (self.notes + ["The window capture started again. " + self._grabber.said[-160:]])[-5:]
                    try:
                        self._grabber = self._grab()
                    except SourceGone:
                        pass  # the slate stays up; tried again shortly

    def _lose(self, message):
        self.state, self.message = "lost", message
        for source in self.sources:
            source.clear()
        if self._grabber:
            self._grabber.close()
            self._grabber = None

    def stop_private(self, message="Capture was hidden. Pick a window to go on."):
        """Slate and silence now, on request."""
        self.state = "lost"  # at once, also while a new reader is starting
        with self._change:
            self._lose(message)

    def rebind(self, binding):
        """Go on with a window the person picked again. Raises SourceGone and stays hidden when it can't."""
        with self._change:
            self._lose("Waiting for the new window.")
            self.bound = binding.id
            if any(str(a).startswith("-video_size") for a in self.argv):
                self._grabber = self._grab()
            for source in self.sources:
                if source.track["src"] == "app":
                    source.listener.close()
                    self._hear(source)
                source.clear()
            self.state, self.message = "live", ""

    def mute(self, label, on=True):
        for source in self.sources:
            if source.label == label:
                source.muted = bool(on)

    def levels(self) -> dict:
        """{label: loudest sample since the last call, 0 to 1}."""
        out = {}
        for source in self.sources:
            out[source.label], source.peak = round(min(1.0, source.peak / 32767), 4), 0
        return out

    def status(self) -> dict:
        return dict(state=self.state, message=self.message, notes=list(self.notes),
                    muted=[s.label for s in self.sources if s.muted])

    def close(self):
        self._stop.set()
        for source in self.sources:
            if source.listener:
                source.listener.close()
        for thread in self._threads:
            thread.join(2)
        with self._change:
            if self._grabber:
                self._grabber.close()
                self._grabber = None


def popen(cmd, spawn=subprocess.Popen, **kwargs):
    """``(process, feed)`` for a command with a window or sound input. Close the feed after the process."""
    if not windows.WINDOWS:
        raise SourceGone(windows.UNSUPPORTED)
    feed = Feed(cmd)
    try:
        return spawn(feed.argv, **kwargs), feed
    except BaseException:
        feed.close()
        raise
