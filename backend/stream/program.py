"""The program: what viewers see and hear, mixed here one frame at a time.

Each scene is drawn by its own ffmpeg into raw frames. This clock picks the frame that goes out, so a
scene can change, fade or fail while the stream keeps running, and a privacy stop shows the slate on
the very next frame. Sound comes from the scene and from any number of inputs, mixed with meters.

A scene spec is a dict: ``inputs`` (ffmpeg input args), ``graph`` (a filter graph ending in [v], yuv420p
at the program's size and rate), ``audio`` (a map such as "1:a", or None), and optionally ``name``,
``watch`` (a function that is False once a bound window is gone), ``exclusive`` (devices only one ffmpeg
can hold, such as a camera), ``levels`` ({input id: {gain_db, mute}}), ``close`` (a clean-up function) and
``remake`` (a function that gives the same spec anew, to come back to the scene after a privacy stop).
"""
from __future__ import annotations

import base64
import collections
import math
import socket
import subprocess
import threading
import time

try:
    from ..capture import wayland
except ImportError:
    from capture import wayland

RATE = 48000
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# Live pictures and sound go ahead of background work: a busy PC drops frames otherwise.
LIVE_FLAGS = NO_WINDOW | getattr(subprocess, "ABOVE_NORMAL_PRIORITY_CLASS", 0)
SILENT_AFTER = 5.0
FEED_RETRIES = 5
STUCK_AFTER = 5.0  # seconds without a new frame before a scene counts as ended

MAIN = None       # the Program the panel and the stream share
RUNNING: set = set()


def shutdown() -> int:
    running = list(RUNNING)
    for program in running:
        program.stop()
    return len(running)


def current():
    return MAIN if MAIN is not None and MAIN.running else None


def set_main(program):
    global MAIN
    MAIN = program
    return program


def _numpy():
    import numpy
    return numpy


def listen():
    """A loopback socket for one ffmpeg connection, and its address."""
    sock = socket.create_server(("127.0.0.1", 0), backlog=1)
    return sock, "tcp://127.0.0.1:%d" % sock.getsockname()[1]


def accept(sock, alive, timeout=20.0):
    """The connection ffmpeg makes, or None when it ended first. The listener is closed either way."""
    sock.settimeout(0.2)
    end = time.monotonic() + timeout
    try:
        while alive() and time.monotonic() < end:
            try:
                conn = sock.accept()[0]
                conn.settimeout(None)
                return conn
            except TimeoutError:
                continue
            except OSError:
                return None
        return None
    finally:
        sock.close()


def slate(w: int, h: int) -> bytes:
    """The neutral grey picture shown when there is nothing safe to show."""
    return b"\x2d" * (w * h) + b"\x80" * (w * h // 2)


def end(proc):
    if proc is None:
        return
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(5)
    for pipe in (proc.stdin, proc.stdout, proc.stderr):
        try:
            if pipe:
                pipe.close()
        except OSError:
            pass


class Sound:
    """PCM from one input, kept short so it stays with the picture."""

    HOLD, MOST = 0.06, 0.35  # seconds to have before it starts, and to keep at most

    def __init__(self, id="", label="", gain_db=0.0, mute=False, delay_ms=0, kind="", mic=False):
        self.id, self.label, self.kind, self.mic = id, label or id, kind, mic
        self.gain_db, self.mute, self.delay_ms = float(gain_db or 0), bool(mute), max(0, int(delay_ms or 0))
        self.box, self.lock = bytearray(), threading.Lock()
        self.flowing = False
        self.peak_db, self.heard, self.clipped = -99.0, time.monotonic(), 0.0
        self.error = ""

    def feed(self, data):
        with self.lock:
            self.box += data
            most = int((self.MOST + self.delay_ms / 1000) * RATE) * 4
            if len(self.box) > most:  # behind: drop the oldest, keep whole samples
                keep = int((self.HOLD + self.delay_ms / 1000) * RATE) * 4
                del self.box[:(len(self.box) - keep) // 4 * 4]

    def take(self, samples, at=0.0):
        """The next ``samples`` as int16 stereo, or None for silence. ``at``: when the program plays them."""
        with self.lock:
            if not self.flowing:
                if len(self.box) < int((self.HOLD + self.delay_ms / 1000) * RATE) * 4:
                    return None
                self.flowing = True
            n = min(len(self.box) // 4, samples)
            if not n:
                self.flowing = False
                return None
            data = bytes(self.box[:n * 4])
            del self.box[:n * 4]
        return _numpy().frombuffer(data.ljust(samples * 4, b"\0"), dtype="<i2")

    def set(self, name, value):
        """Change gain_db, mute or delay_ms while it plays."""
        if name == "delay_ms" and value != self.delay_ms:
            self.flowing = False  # collects or drops until the new delay is there
        setattr(self, name, value)

    def meter(self, level):
        now = time.monotonic()
        db = 20 * math.log10(level) if level > 0 else -99.0
        self.peak_db = max(db, self.peak_db - 1.5)  # falls back slowly, like a needle
        if db > -60:
            self.heard = now
        if level >= 0.999:
            self.clipped = now

    def info(self):
        now = time.monotonic()
        return dict(id=self.id, label=self.label, kind=self.kind, mute=self.mute, gain_db=self.gain_db,
                    delay_ms=self.delay_ms, peak_db=round(self.peak_db, 1), silent=now - self.heard > SILENT_AFTER,
                    clipping=now - self.clipped < 2 if self.clipped else False, error=self.error)


class FilmSound(Sound):
    """A scene's own sound, held to its picture.

    Both leave one ffmpeg on one timeline: frame k belongs to sample k * RATE / fps, whenever either of
    them gets here. So what plays follows from the frames, not from when the sound arrived. A small error
    is made up by playing a touch faster or slower, a large one by fading over to the right place.
    """

    PAST = 2.3     # seconds kept after they were played: a longer delay goes back into them
    AHEAD = 3.0    # seconds kept that were not played yet
    LOOK = 2.0     # seconds of frames that tell when the picture's time began
    JUMP = 0.1     # seconds of error that are too much to make up slowly
    PACE = 0.008   # the most it plays faster or slower

    def __init__(self, fps, **kw):
        super().__init__(**kw)
        self.fps = fps
        self.first = 0     # the sample number at the start of the box
        self.place = 0     # the next one to play
        self.fixing = False
        self.arrivals = collections.deque()
        self.origin = None  # when frame 0 was, or would have been, on time

    def frame(self, number, now):
        """A frame arrived. The least delayed one of the last seconds tells the time; late ones do not."""
        with self.lock:
            self.arrivals.append((now, now - number / self.fps))
            while now - self.arrivals[0][0] > self.LOOK:
                self.arrivals.popleft()
            self.origin = min(start for _, start in self.arrivals)

    def set(self, name, value):
        setattr(self, name, value)  # a new delay is an error to make up like any other

    def feed(self, data):
        with self.lock:
            self.box += data
            end = self.first + len(self.box) // 4
            keep = end - int((self.PAST + self.AHEAD) * RATE)
            if self.flowing:
                keep = max(keep, self.place - int(self.PAST * RATE))
            if keep > self.first:
                del self.box[:(keep - self.first) * 4]
                self.first = keep

    def _cut(self, start, count):
        """``count`` samples from ``start`` as floats, or None when they are not all here."""
        at = (start - self.first) * 4
        if at < 0 or at + count * 4 > len(self.box):
            return None
        np = _numpy()
        return np.frombuffer(bytes(self.box[at:at + count * 4]), dtype="<i2").astype(np.float32).reshape(-1, 2)

    def _read(self, length, samples):
        """``length`` samples from the present place, drawn out or pressed to ``samples``."""
        np = _numpy()
        raw = self._cut(self.place, length + 1)
        if raw is None:
            return None
        if length == samples:
            return raw[:samples]
        spots = np.arange(samples) * (length / samples)
        left = spots.astype(np.int64)
        part = (spots - left).astype(np.float32)[:, None]
        return raw[left] * (1 - part) + raw[left + 1] * part

    def take(self, samples, at=0.0):
        np = _numpy()
        with self.lock:
            if self.origin is None:
                return None
            # a frame shows for the first time with the first tick after it came: half a frame later on average
            target = (at - self.origin - 1 / self.fps - 0.01 - self.delay_ms / 1000) * RATE
            fade = np.linspace(0, 1, samples, dtype=np.float32)[:, None]
            if not self.flowing:
                out = self._cut(int(target), samples)
                if out is None:
                    return None
                self.flowing, self.fixing, self.place = True, False, int(target) + samples
                return (out * fade).ravel()
            error = target - self.place
            if abs(error) > self.JUMP * RATE:
                old, new = self._read(samples, samples), self._cut(int(target), samples)
                if new is None and old is None:
                    self.flowing = False
                    return None
                self.flowing, self.fixing = new is not None, False
                self.place = int(target) + samples
                return ((0 if old is None else old * (1 - fade)) + (0 if new is None else new * fade)).ravel()
            self.fixing = abs(error) > (0.002 if self.fixing else 0.01) * RATE
            most = samples * self.PACE
            length = samples + (round(max(-most, min(most, error * 0.1))) if self.fixing else 0)
            out = self._read(length, samples)
            if out is None:  # the sound did not come in time: fade out what is here
                self.flowing = False
                here = min(samples, self.first + len(self.box) // 4 - self.place)
                rest = self._cut(self.place, here) if here > 1 else None
                if rest is None:
                    return None
                out = np.zeros((samples, 2), dtype=np.float32)
                out[:here] = rest * np.linspace(1, 0, here, dtype=np.float32)[:, None]
                return out.ravel()
            self.place += length
            return out.ravel()


class Input(Sound):
    """A sound input with its own reader: ffmpeg args (``args``), or ``listen(push)`` which starts one of
    Capture's listeners. ``there`` is False once the app it listens to is gone."""

    def __init__(self, ffmpeg, args=None, listen=None, there=None, **kw):
        super().__init__(**kw)
        self.ffmpeg, self.args, self.listen, self.there = ffmpeg, list(args or []), listen, there
        self.stopping, self.proc, self.listener = threading.Event(), None, None
        self.missing = ""  # why this PC cannot give this sound
        self.row = None    # what it was made from: the same row keeps the same input
        self.thread = threading.Thread(target=self._run, name="imk-stream-sound", daemon=True)

    def start(self):
        self.error = self.missing
        if self.listen and not self.missing:
            self.listener = self.listen(self.feed)
        elif not self.missing:
            self.thread.start()
        return self

    def check(self):
        """Called a few times a second: stop listening to an app that was closed."""
        listener = self.listener
        if listener is None:
            return
        if self.there and not self.there():
            self.listener = None
            listener.close()
            self.error = "The app was closed."
        else:
            self.error = listener.error

    def _run(self):
        wait = 1.0
        while not self.stopping.is_set():
            began = time.monotonic()
            try:
                self.proc = subprocess.Popen(
                    [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", *self.args, "-vn", "-f", "s16le",
                     "-ar", str(RATE), "-ac", "2", "pipe:1"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL, bufsize=0, creationflags=LIVE_FLAGS)
                read = self.proc.stdout.read
                odd = b""
                while not self.stopping.is_set():
                    data = read(3840)
                    if not data:
                        break
                    data = odd + data
                    whole = len(data) // 4 * 4
                    odd = data[whole:]
                    self.feed(data[:whole])
                    self.error = ""
            except (OSError, ValueError) as exc:
                self.error = str(exc)[:160]
            finally:
                proc, self.proc = self.proc, None
                end(proc)
            if self.stopping.is_set():
                break
            self.error = self.error or "No sound arrives from this input."
            wait = 1.0 if time.monotonic() - began > 10 else min(wait * 2, 10.0)
            self.stopping.wait(wait)

    def stop(self):
        self.stopping.set()
        proc, listener = self.proc, self.listener
        if proc and proc.poll() is None:
            proc.terminate()
        if listener:
            self.listener = None
            listener.close()
        if self.thread.ident:
            self.thread.join(5)


class Feed:
    """One scene running: ffmpeg draws it, a reader keeps only the newest frame."""

    def __init__(self, ffmpeg, spec, w, h, fps, log):
        self.spec, self.size, self.log = spec, w * h * 3 // 2, log
        self.name = str(spec.get("name") or "")
        self.latest, self.ready, self.stopped = None, threading.Event(), False
        self.frames, self.at = 0, time.monotonic()
        self.began, self.lines = time.monotonic(), collections.deque(maxlen=5)
        self.sound = FilmSound(fps, id="scene", label=self.name or "Scene", kind="scene") if spec.get("audio") else None
        cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", *spec["inputs"],
               "-filter_complex", spec["graph"], "-map", "[v]", "-an", "-f", "rawvideo", "-pix_fmt", "yuv420p", "pipe:1"]
        door = None
        if self.sound:
            door, address = listen()
            cmd += ["-map", spec["audio"], "-vn", "-f", "s16le", "-ar", str(RATE), "-ac", "2", address]
        try:
            self.proc, self.portal = wayland.popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                                   stderr=subprocess.PIPE, bufsize=0, creationflags=LIVE_FLAGS)
        except OSError:
            if door:
                door.close()
            raise
        self.threads = [threading.Thread(target=self._read, name="imk-stream-scene", daemon=True),
                        threading.Thread(target=self._errors, name="imk-stream-scene", daemon=True)]
        if door:
            self.threads.append(threading.Thread(target=self._listen, args=(door,), name="imk-stream-scene", daemon=True))
        for t in self.threads:
            t.start()

    @property
    def alive(self):
        return self.proc.poll() is None

    @property
    def stuck(self):
        return self.ready.is_set() and time.monotonic() - self.at > STUCK_AFTER

    def _read(self):
        try:
            while not self.stopped:
                frame = bytearray(self.size)
                view, got = memoryview(frame), 0
                while got < self.size:
                    n = self.proc.stdout.readinto(view[got:])
                    if not n:
                        return
                    got += n
                if self.stopped:  # a privacy stop: this frame must never be seen
                    return
                self.latest, self.at = frame, time.monotonic()
                if self.sound:
                    self.sound.frame(self.frames, self.at)
                self.frames += 1
                self.ready.set()
        except (OSError, ValueError):
            pass

    def _errors(self):
        try:
            for raw in self.proc.stderr:
                line = raw.decode("utf-8", "replace").strip()
                if line:
                    self.lines.append(line)
                    self.log("scene: " + line)
        except (OSError, ValueError):
            pass

    def _listen(self, door):
        conn = accept(door, lambda: self.alive and not self.stopped)
        if conn is None:
            return
        with conn:
            odd = b""
            try:
                while not self.stopped:
                    data = conn.recv(16384)
                    if not data:
                        return
                    data = odd + data
                    whole = len(data) // 4 * 4
                    odd = data[whole:]
                    self.sound.feed(data[:whole])
            except OSError:
                pass

    def stop(self):
        self.stopped = True
        self.latest = None
        end(self.proc)
        if self.portal:
            self.portal.close()
        for t in self.threads:
            if t is not threading.current_thread():
                t.join(3)
        close = self.spec.get("close")
        if close:
            close()


class Program:
    """The clock. ``sinks`` get put(frame, pcm) once per frame, forever, whatever happens to the scenes."""

    def __init__(self, ffmpeg, width, height, fps, log=None):
        self.ffmpeg, self.w, self.h, self.fps = ffmpeg, int(width), int(height), int(fps)
        self.log = log or (lambda _m: None)
        self.sinks: list = []
        self.slate = slate(self.w, self.h)
        self.last = self.slate
        self.sent = None        # the feed the last frame came from
        self.feed = None
        self.fade = None        # (old feed or None, frozen frame, began, seconds)
        self.scene = ""
        self.privacy = ""       # why the picture is hidden, or ""
        self.cover = None       # the privacy scene's feed
        self.cover_spec = None  # a function that makes it
        self.back = None        # makes the scene that was on before a privacy stop
        self.problem = ""
        self.sounds: dict = {}
        self.on_scene = None    # told the spec of every scene that comes on
        self.spec = None        # of the last scene that came on
        self.tuning = threading.Lock()  # one change of sounds at a time
        self.master = Sound(id="master", label="Mix")
        self.levels: dict = {}  # of the mix ("master") and the scenes' own sound ("scene:<name>", "scene")
        self.once: dict = {}    # levels the start call gave: for this program only
        self.sound_on = True
        self.retries = 0
        self.hides = 0          # privacy stops so far: one that lands during a scene change wins
        self.busy = threading.Lock()   # one scene change at a time
        self.lock = threading.Lock()   # guards the fields the clock reads
        self.stopping = threading.Event()
        self.late = 0
        self.threads = [threading.Thread(target=f, name="imk-stream-program", daemon=True)
                        for f in (self._clock, self._watch)]

    def start(self):
        RUNNING.add(self)
        for t in self.threads:
            t.start()
        return self

    @property
    def running(self):
        return not self.stopping.is_set() and self.threads[0].is_alive()

    def stop(self):
        self.stopping.set()
        for t in self.threads:
            if t.is_alive() and t is not threading.current_thread():
                t.join(5)
        with self.busy:
            with self.lock:
                old = [self.feed, self.cover, self.fade[0] if self.fade else None]
                self.feed = self.cover = self.fade = None
            for feed in old:
                if feed:
                    feed.stop()
        self.set_sounds([])
        RUNNING.discard(self)

    # ── scenes ──
    def switch(self, spec, transition="cut", seconds=0.5, timeout=20.0):
        """Show a scene. The old one stays on until the new one has a picture; picking a scene ends privacy."""
        with self.busy:
            if self.stopping.is_set():
                raise RuntimeError("The program has ended.")
            hides, old = self.hides, self.feed
            frozen = None
            shared = set(spec.get("exclusive") or ()) & set((old.spec.get("exclusive") if old else None) or ())
            if shared:  # one ffmpeg per camera: hold the last picture while it changes hands
                with self.lock:
                    frozen = bytes(old.latest) if old.latest and not self.privacy else self.slate
                    self.fade, self.feed = (None, frozen, None, 0.0), None
                old.stop()
                old = None
            try:
                feed = Feed(self.ffmpeg, spec, self.w, self.h, self.fps, self.log)
            except OSError as exc:
                self._after_failed_switch(spec)
                raise RuntimeError("The scene could not start: %s" % str(exc)[:160]) from None
            self._tune(feed)
            until = time.monotonic() + timeout
            while not feed.ready.wait(0.05):
                if not feed.alive or time.monotonic() > until or self.stopping.is_set():
                    feed.stop()
                    self._after_failed_switch(None)
                    raise RuntimeError("The scene has no picture" + (": " + feed.lines[-1][:200] if feed.lines else "."))
            watch = spec.get("watch")
            if watch and not watch():
                feed.stop()
                self._after_failed_switch(None)
                raise RuntimeError("The chosen window is gone. Pick it again.")
            with self.lock:
                lost = self.hides != hides
                if not lost:
                    hidden, cover = bool(self.privacy), self.cover
                    extra = self.fade[0] if self.fade else None
                    span = max(0.0, min(float(seconds or 0), 5.0)) if transition == "fade" and not hidden else 0.0
                    self.fade = (old, frozen, time.monotonic(), span) if span and (old or frozen) else None
                    self.feed, self.scene, self.privacy, self.cover = feed, feed.name, "", None
                    self.problem, self.retries = "", 0
            if lost:
                feed.stop()
                raise RuntimeError("The picture was hidden while the scene changed.")
            for gone in (cover, extra, None if span else old):
                if gone:
                    gone.stop()
            until = time.monotonic() + 2
            while self.sent is not feed and not self.privacy and self.running and time.monotonic() < until:
                time.sleep(.005)  # done means it is going out
            self.spec = spec
            if self.on_scene:
                self.on_scene(spec)
            return self

    def _after_failed_switch(self, _spec):
        with self.lock:
            if self.fade and self.fade[2] is None:  # the old scene is already gone
                self.fade = None

    def hide(self, reason="Privacy"):
        """Privacy stop: the slate goes out from the next frame on, every sound is off, nothing is kept."""
        with self.lock:
            self.hides += 1
            self.privacy = str(reason or "Privacy")
            gone = [self.feed, self.fade[0] if self.fade else None]
            if self.feed:
                self.back = self.feed.spec.get("remake")
            self.feed = self.fade = None
            self.last = self.slate
            for feed in gone:
                if feed:
                    feed.stopped, feed.latest = True, None
            make = self.cover_spec if self.cover is None else None
        for feed in gone:
            if feed:
                feed.stop()
        self.log("program: privacy stop: " + self.privacy)
        if make:
            try:
                spec = make()
                cover = Feed(self.ffmpeg, spec, self.w, self.h, self.fps, self.log) if spec else None
            except (OSError, ValueError) as exc:
                self.log("program: no privacy scene, the grey picture stays: " + str(exc)[:160])
                return
            with self.lock:
                if self.privacy and self.cover is None and not self.stopping.is_set():
                    self.cover, cover = cover, None
            if cover:
                cover.stop()

    # ── sound ──
    def set_sounds(self, inputs):
        """Replace the sound inputs (Input objects, not started yet). One that listens to the same thing as a
        running one is not started: the running one goes on and only takes over levels that changed."""
        levels = ("gain_db", "mute", "delay_ms")

        def what(row):
            return {k: v for k, v in row.items() if k not in levels} if row else None
        with self.tuning:
            old, new = self.sounds, {}
            for sound in inputs:
                before = old.get(sound.id)
                if before is None or not before.row or what(before.row) != what(sound.row) or before.missing:
                    new[sound.id] = sound.start()
                    continue
                for name in levels:
                    if before.row.get(name) != sound.row.get(name):
                        before.set(name, getattr(sound, name))
                before.row = sound.row
                new[sound.id] = before
            self.sounds = new
            for sound in old.values():
                if new.get(sound.id) is not sound:
                    sound.stop()

    def set_levels(self, levels):
        """The levels to use for the mix and for each scene's own sound, now and when a scene comes on."""
        self.levels = levels
        for name, value in (levels.get("master") or {}).items():
            self.master.set(name, value)
        self._tune(self.feed)

    def _tune(self, feed):
        if feed and feed.sound:
            for key in ("scene:" + feed.name, "scene"):
                for name, value in (self.levels.get(key) or {}).items():
                    feed.sound.set(name, value)

    def set_level(self, id, gain_db=None, mute=None, delay_ms=None):
        sound = self.master if id == "master" else self.sounds.get(id)
        if id == "scene" and self.feed:
            sound = self.feed.sound
        if sound is None:
            raise ValueError("No sound input with that id.")
        if gain_db is not None:
            sound.gain_db = max(-60.0, min(24.0, float(gain_db)))
        if mute is not None:
            sound.mute = bool(mute)
        if delay_ms is not None:
            sound.set("delay_ms", max(0, min(2000, int(delay_ms))))
        return sound.info()

    def _mix(self, samples, feed, fade, mixed, at):
        np = _numpy()
        total = np.zeros(samples * 2, dtype=np.float32)
        parts = [(s, 1.0) for s in self.sounds.values()]
        if feed and feed.sound:
            parts.append((feed.sound, mixed))
        if fade and fade[0] and fade[0].sound:
            parts.append((fade[0].sound, 1.0 - mixed))
        levels = (feed.spec.get("levels") if feed else None) or {}
        for sound, share in parts:
            data = sound.take(samples, at)
            if data is None:
                sound.meter(0)
                continue
            rule = levels.get(sound.id) or {}
            gain = 10 ** ((sound.gain_db + float(rule.get("gain_db") or 0)) / 20) * share
            if sound.mute or rule.get("mute") or self.privacy:
                sound.meter(0)
                continue
            data = data.astype(np.float32) * gain
            sound.meter(float(np.abs(data).max()) / 32767)
            total += data
        if self.master.mute or self.privacy:
            total[:] = 0
        total *= 10 ** (self.master.gain_db / 20)
        self.master.meter(min(1.0, float(np.abs(total).max()) / 32767))
        return np.clip(total, -32768, 32767).astype("<i2").tobytes()

    # ── the clock ──
    def _frame(self, now):
        """(frame, feed, fade, share of the new scene) for this moment."""
        with self.lock:
            if self.privacy:
                cover = self.cover
                return (cover and cover.latest) or self.slate, None, None, 1.0
            feed, fade = self.feed, self.fade
            new = feed.latest if feed else None
            if not fade:
                return new or self.slate, feed, None, 1.0
            old, frozen, began, seconds = fade
            if began is None:
                return frozen, feed, None, 1.0
            mixed = min(1.0, (now - began) / seconds)
            before = (old.latest if old else None) or frozen
            if mixed >= 1 or before is None or new is None:
                self.fade = None
                if old:
                    threading.Thread(target=old.stop, name="imk-stream-scene", daemon=True).start()
                return new or self.slate, feed, None, 1.0
        np = _numpy()
        part = int(mixed * 256)
        a, b = (np.frombuffer(x, dtype=np.uint8).astype(np.uint16) for x in (before, new))
        return ((a * (256 - part) + b * part) >> 8).astype(np.uint8).tobytes(), feed, fade, mixed

    def _clock(self):
        samples, n, began = RATE // self.fps, 0, time.monotonic()
        while not self.stopping.is_set():
            now = time.monotonic()
            ahead = began + n / self.fps - now
            if ahead > 0:
                time.sleep(min(ahead, 0.02))
                continue
            if ahead < -1.0:  # the PC slept or stood still: go on from here
                self.late += int(-ahead * self.fps)
                began, n = now, 0
            frame, feed, fade, mixed = self._frame(now)
            pcm = self._mix(samples, feed, fade, mixed, began + n / self.fps)
            with self.lock:
                if self.privacy and feed is not None:  # hidden while this frame was being made
                    frame, pcm = self.slate, bytes(len(pcm))
                self.last, self.sent = frame, feed
            n += 1
            for sink in list(self.sinks):
                sink.put(frame, pcm)

    def _watch(self):
        """Notice a window that is gone (privacy stop) and a scene that ended (start it again)."""
        while not self.stopping.wait(0.2):
            for sound in list(self.sounds.values()):
                sound.check()
            feed = self.feed
            if feed is None or self.privacy:
                continue
            watch = feed.spec.get("watch")
            try:
                gone = bool(watch) and not watch()
            except Exception:
                gone = True  # cannot tell: treat it as gone, never show the wrong thing
            if gone or (watch and not feed.alive):
                self.hide("The shared window was closed.")
            elif not feed.alive or feed.stuck:
                self._again(feed)

    def _again(self, feed):
        if not self.busy.acquire(blocking=False):
            return
        try:
            with self.lock:
                if self.feed is not feed:
                    return
                self.problem = (feed.lines[-1][:200] if feed.lines else "") or "The scene stopped."
                feed.latest = None
                if self.retries >= FEED_RETRIES:
                    return
                self.retries += 1
            if self.stopping.wait(min(self.retries, 5)):
                return
            close, spec = feed.spec.get("close"), feed.spec
            feed.spec = dict(spec, close=None)  # the next feed still needs its files
            feed.stop()
            try:
                new = Feed(self.ffmpeg, dict(spec, close=close), self.w, self.h, self.fps, self.log)
            except OSError:
                return
            self._tune(new)
            with self.lock:
                if self.feed is feed and not self.privacy:
                    self.feed, new = new, None
            if new:
                new.stop()
        finally:
            self.busy.release()

    # ── what the panel shows ──
    def info(self):
        feed = self.feed
        if feed and feed.alive and feed.frames > self.fps * 10:
            self.problem, self.retries = "", 0
        sounds = [s.info() for s in list(self.sounds.values())]
        if feed and feed.sound:
            sounds.insert(0, feed.sound.info())
        return dict(scene=self.scene, privacy=self.privacy, problem=self.problem, width=self.w, height=self.h,
                    fps=self.fps, sounds=sounds, master=self.master.info())

    def picture(self, width=640) -> str:
        """The frame that is going out right now, as a small JPEG data link; "" when it can't be made."""
        width = min(int(width), self.w) // 2 * 2
        try:
            made = subprocess.run(
                [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "yuv420p",
                 "-s", "%dx%d" % (self.w, self.h), "-i", "pipe:0", "-vf",
                 "scale=%d:-2:in_range=tv:out_range=pc:in_color_matrix=bt709:out_color_matrix=bt601,format=yuvj420p" % width,
                 "-frames:v", "1", "-q:v", "3", "-f", "mjpeg", "pipe:1"],
                input=bytes(self.last), capture_output=True, timeout=10, creationflags=NO_WINDOW)
        except (OSError, subprocess.SubprocessError):
            return ""
        return "data:image/jpeg;base64," + base64.b64encode(made.stdout).decode("ascii") if made.stdout else ""
