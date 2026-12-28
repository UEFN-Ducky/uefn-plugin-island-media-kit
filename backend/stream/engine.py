"""Live out: the program encoded by ffmpeg, then sent to each service over its own connection.

Stdlib (and numpy in ``program``) only, so tests can run it against a local ffmpeg RTMP listener.
"""
from __future__ import annotations

import collections
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time

try:
    from ..capture import command as capture_command, wayland  # stdlib only, like this module
except ImportError:  # imported as the top-level ``stream`` package (its tests)
    from capture import command as capture_command, wayland

from . import hotkey, program, rtmp
from .profiles import PRESETS  # noqa: F401  (the panel and tests read them here)

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
ENCODERS = ("h264_videotoolbox", "h264_nvenc", "h264_amf", "h264_qsv", "libx264", "libopenh264", "h264_mf")
_encoder_cache: dict[str, str] = {}


def find_ffmpeg() -> str:
    """The app's managed ffmpeg when running inside Ducky, else IMK_FFMPEG, the installed app's copy or PATH."""
    try:
        from backend.agent.video import ffmpeg_install
        return str(ffmpeg_install.ensure_installed()[0])
    except Exception:
        pass
    bundled = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "UEFN Ducky", "_internal",
                           "tools", "ffmpeg", "ffmpeg.exe")
    for path in (os.environ.get("IMK_FFMPEG", ""), bundled, shutil.which("ffmpeg") or ""):
        if path and os.path.isfile(path):
            return path
    raise RuntimeError("ffmpeg is not installed.")


def pick_encoder(ffmpeg: str) -> str:
    """First H.264 encoder that really encodes a frame here (a listed GPU encoder may lack the GPU).

    The app's bundled ffmpeg has no libx264, so libopenh264 is the software fallback.
    """
    if ffmpeg not in _encoder_cache:
        flags = dict(capture_output=True, text=True, timeout=30, check=False,
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            listed = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], **flags).stdout
        except (OSError, subprocess.SubprocessError):
            listed = ""
        chosen = "libopenh264"
        for name in ENCODERS:
            if re.search(rf"^\s*V\S*\s+{name}\s", listed, re.M):
                trial = [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=size=256x256",
                         "-frames:v", "1", "-c:v", name, "-f", "null", "-"]
                try:
                    if subprocess.run(trial, **flags).returncode == 0:
                        chosen = name
                        break
                except (OSError, subprocess.SubprocessError):
                    continue
        _encoder_cache[ffmpeg] = chosen
    return _encoder_cache[ffmpeg]


def source_args(source: dict | None, fps: int) -> list[str]:
    """ffmpeg input args for the picture: test pattern, a looping file or the desktop."""
    source = source or {"kind": "screen"}
    kind = source.get("kind")
    if kind == "test":
        return ["-re", "-f", "lavfi", "-i", f"testsrc2=size=1280x720:rate={fps}",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000"]
    if kind == "file":
        path = str(source.get("path") or "")
        if not path:
            raise ValueError("A file source needs a path.")
        return ["-thread_type", "slice", "-re", "-readrate_initial_burst", "0.05", "-stream_loop", "-1", "-i", path]
    if kind == "screen":
        if "window" in source:  # a window choice, even an empty one, must never widen to the desktop
            raise ValueError("Pick the window to stream.")
        if sys.platform.startswith("linux") and wayland.is_wayland():
            return wayland.video_input(fps) + ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
        if sys.platform == "darwin":
            return capture_command.mac_screen_input(fps) + [
                "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
        if sys.platform.startswith("linux"):
            return ["-f", "x11grab", "-framerate", str(fps), "-i", os.environ.get("DISPLAY") or ":0",
                    "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
        return ["-f", "gdigrab", "-framerate", str(fps), "-i", "desktop",
                "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
    raise ValueError("Source kind must be test, file or screen.")


def overlay_args(overlay: dict | None) -> list[str]:
    """Input args for a rendered motion scene (alpha .webm / .mov / .png), looped."""
    if not overlay:
        return []
    path = str(overlay.get("path") or "")
    if not path:
        raise ValueError("An overlay needs the rendered motion scene's path.")
    pre = ["-c:v", "libvpx-vp9"] if path.lower().endswith(".webm") else []  # keeps VP9 alpha
    loop = ["-loop", "1"] if path.lower().endswith(".png") else ["-stream_loop", "-1"]
    return pre + loop + ["-i", path]


def picture(width: int, height: int, fps: int) -> str:
    """Filters that fit any picture into the program: same size, rate and colours for every scene."""
    return (f"scale={width}:{height}:force_original_aspect_ratio=decrease:out_color_matrix=bt709:out_range=tv,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},format=yuv420p")


def simple_scene(source: dict | None, width: int, height: int, fps: int, overlay: dict | None = None) -> dict:
    """The scene for one source (test, file or screen) with an optional overlay on top."""
    src, ov = source_args(source, fps), overlay_args(overlay)
    n_src, fit = src.count("-i"), picture(width, height, fps)
    if ov:
        x, y = int((overlay or {}).get("x", 0)), int((overlay or {}).get("y", 0))
        graph = f"[0:v]{fit}[base];[base][{n_src}:v]overlay={x}:{y}:shortest=0,format=yuv420p[v]"
    else:
        graph = f"[0:v]{fit}[v]"
    kind = (source or {}).get("kind") or "screen"
    audio = "1:a" if kind == "test" else "0:a:0" if kind == "file" and _has_sound(source.get("path")) else None
    return dict(name=str((source or {}).get("label") or kind), inputs=src + ov, graph=graph, audio=audio)


def _has_sound(path) -> bool:
    try:
        found = subprocess.run([find_ffmpeg(), "-hide_banner", "-i", str(path)], capture_output=True, text=True,
                               errors="replace", timeout=30, creationflags=NO_WINDOW).stderr
    except (OSError, RuntimeError, subprocess.SubprocessError):
        return False
    return bool(re.search(r"Stream #\S+.*: Audio:", found))


def encode_args(settings: dict, encoder: str) -> list[str]:
    """Encoder args that hold a constant rate and put a keyframe where the service wants it."""
    rate, gop = "%dk" % settings["video_kbps"], str(settings["fps"] * settings["keyframe_s"])
    extra = {
        "libx264": ["-preset", "veryfast", "-tune", "zerolatency", "-x264-params", "nal-hrd=cbr:scenecut=0"],
        "h264_nvenc": ["-preset", "p4", "-tune", "ll", "-rc", "cbr", "-no-scenecut", "1", "-forced-idr", "1"],
        "h264_amf": ["-rc", "cbr"],
        "h264_mf": ["-rate_control", "cbr"],
        "libopenh264": ["-rc_mode", "bitrate"],
    }.get(encoder, [])
    return ["-c:v", encoder, *extra, "-pix_fmt", "yuv420p", "-b:v", rate, "-maxrate", rate, "-bufsize", rate, "-g", gop,
            "-c:a", "aac", "-b:a", "%dk" % settings["audio_kbps"], "-ar", "48000", "-ac", "2"]


def encoder_command(ffmpeg: str, encodes: list[dict], encoder: str, sound: str, outs: list[str]) -> list[str]:
    """Raw program frames (stdin) and sound in, one FLV per encode out. No service address, no key."""
    s = encodes[0]["settings"]
    n = len(encodes)
    tags = "setparams=range=tv:colorspace=bt709:color_primaries=bt709:color_trc=bt709"
    graph = f"[0:v]{tags}" + ("[v0]" if n == 1 else f",split={n}" + "".join(f"[v{i}]" for i in range(n)))
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "warning", "-progress", "pipe:1", "-stats_period", "1",
           "-probesize", "32", "-analyzeduration", "0", "-f", "rawvideo", "-pix_fmt", "yuv420p",
           "-s", f"{s['width']}x{s['height']}", "-r", str(s["fps"]), "-i", "pipe:0",
           "-probesize", "32", "-analyzeduration", "0", "-f", "s16le", "-ar", "48000", "-ac", "2", "-i", sound,
           "-filter_complex", graph]
    for i, (e, out) in enumerate(zip(encodes, outs)):
        cmd += ["-map", f"[v{i}]", "-map", "1:a", *encode_args(e["settings"], encoder),
                "-flvflags", "no_duration_filesize", "-flush_packets", "1", "-f", "flv", out]
    return cmd


class Encoder:
    """One ffmpeg that encodes the program, once per different setting. Hands out FLV tags."""

    def __init__(self, ffmpeg, encodes, encoder, on_tag, note):
        self.on_tag, self.note = on_tag, note
        self.progress: dict = {}
        self.skipped = 0  # frames the encoder had no time for
        self.stopping = threading.Event()
        door, sound = program.listen()
        doors = [program.listen() for _ in encodes]
        cmd = encoder_command(ffmpeg, encodes, encoder, sound, [address for _, address in doors])
        self.pictures: queue.Queue = queue.Queue(maxsize=max(8, encodes[0]["settings"]["fps"] // 2))
        self.sound: queue.Queue = queue.Queue(maxsize=self.pictures.maxsize + 8)
        try:
            self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                         bufsize=0, creationflags=program.LIVE_FLAGS)
        except OSError:
            for d in [door] + [d for d, _ in doors]:
                d.close()
            raise
        jobs = [(self._write_pictures, ()), (self._write_sound, (door,)), (self._read_progress, ()),
                (self._read_errors, ())] + [(self._read_out, (i, d)) for i, (d, _) in enumerate(doors)]
        self.threads = [threading.Thread(target=f, args=a, daemon=True, name="imk-stream-encoder") for f, a in jobs]
        for t in self.threads:
            t.start()

    @property
    def alive(self) -> bool:
        return self.proc.poll() is None

    def put(self, frame, pcm):
        """Called by the program's clock; never waits. A skipped moment loses picture and sound alike."""
        if self.pictures.full() or self.sound.full():
            self.skipped += bool(self.progress)  # while it starts up nothing is lost: the stream begins after
            return
        self.pictures.put_nowait(frame)
        self.sound.put_nowait(pcm)

    def _next(self, box):
        while not self.stopping.is_set() and self.alive:
            try:
                return box.get(timeout=0.2)
            except queue.Empty:
                continue
        return None

    def _write_pictures(self):
        try:
            while (frame := self._next(self.pictures)) is not None:
                view = memoryview(frame)
                while view:
                    view = view[self.proc.stdin.write(view):]
        except (OSError, ValueError):
            pass

    def _write_sound(self, door):
        conn = program.accept(door, lambda: self.alive and not self.stopping.is_set())
        if conn is None:
            return
        with conn:
            try:
                while (pcm := self._next(self.sound)) is not None:
                    conn.sendall(pcm)
            except OSError:
                pass

    def _read_out(self, index, door):
        conn = program.accept(door, lambda: self.alive and not self.stopping.is_set())
        if conn is None:
            return
        with conn, conn.makefile("rb") as stream:
            try:
                rtmp.read_flv(stream.read, lambda kind, ts, data: self.on_tag(index, kind, ts, data))
            except (OSError, ValueError):
                pass

    def _read_progress(self):
        block = {}
        try:
            for raw in self.proc.stdout:
                key, _, value = raw.decode("ascii", "replace").strip().partition("=")
                if key:
                    block[key] = value
                if key == "progress":
                    self.progress, block = block, {}
        except (OSError, ValueError):
            pass

    def _read_errors(self):
        try:
            for raw in self.proc.stderr:
                self.note(raw.decode("utf-8", "replace"))
        except (OSError, ValueError):
            pass

    def stop(self):
        self.stopping.set()
        program.end(self.proc)
        for t in self.threads:
            t.join(5)


class Destination:
    """One service: its own connection, queue and retries. Nothing it does can hold up another one."""

    MOST_MS = 4000   # a slower connection than this loses pictures up to the next keyframe
    HANG_UPS = 3     # hang-ups while starting before the key is taken to be wrong
    WAS_LIVE = 10    # more patience when it worked before: services keep the lost session for a while

    def __init__(self, name, server, key, settings, scrub, note, held, max_backoff, max_reconnects):
        self.name, self.server, self.key, self.settings = name, server, key, settings
        self.scrub, self.note, self.held = scrub, note, held
        self.max_backoff, self.max_reconnects = max_backoff, max_reconnects
        self.state, self.error = "connecting", ""
        self.reconnects = self.dropped = self.sent = 0
        self.live_since, self.was_live = None, False
        self.lost_at = None  # when pictures were last left out
        self.rates = collections.deque()
        self.box, self.ready = collections.deque(), threading.Condition()
        self.waiting = True  # for a keyframe
        self.setup: dict = {}
        self.stopping = threading.Event()
        self.thread = threading.Thread(target=self._run, name="imk-stream-" + name, daemon=True)

    def put(self, kind, ts, data):
        setup, start = rtmp.is_setup(kind, data), rtmp.is_keyframe(kind, data)
        with self.ready:
            if setup:
                self.setup[kind] = data
            if self.state != "live":
                return
            if self.waiting:
                if not start:
                    return
                self.waiting = False
            if self.box and ts - self.box[0][1] > self.MOST_MS:
                self.dropped += sum(1 for k, _, _ in self.box if k == rtmp.VIDEO) + (kind == rtmp.VIDEO)
                self.box.clear()
                self.waiting, self.lost_at = True, time.monotonic()
                return
            self.box.append((kind, ts, data))
            self.ready.notify()

    def _run(self):
        backoff, hang_ups = 1.0, 0
        while not self.stopping.is_set():
            if self.held():
                self.state = "held"  # a privacy stop: no new connection until a scene is picked again
                self.stopping.wait(0.2)
                continue
            self.state = "connecting" if not self.reconnects else "reconnecting"
            conn, began = rtmp.Connection(self.server, self.key, self.stopping), None
            try:
                conn.open()
                began = self.live_since = time.time()
                hang_ups = 0
                with self.ready:
                    self.box.clear()
                    self.waiting, self.state, self.error, self.was_live = True, "live", "", True
                self.note(f"{self.name}: live.")
                self._send(conn)
            except rtmp.Stopped:
                break
            except rtmp.Refused as exc:
                hang_ups += 1
                self._failed(exc)
                if (exc.certain and not self.was_live) or hang_ups >= (self.WAS_LIVE if self.was_live else self.HANG_UPS):
                    self.state = "failed"
                    self.note(f"{self.name}: refused, not trying again: {self.error}")
                    return
            except OSError as exc:
                self._failed(exc)
            finally:
                conn.close()
                self.live_since = None
            if self.stopping.is_set():
                break
            if began and time.time() - began > 60:
                backoff = 1.0  # a long healthy run starts the backoff over
            if self.reconnects >= self.max_reconnects:
                self.state = "failed"
                self.note(f"{self.name}: gave up after {self.reconnects} reconnects.")
                return
            self.reconnects += 1
            self.state = "reconnecting"
            self.note(f"{self.name}: {self.error} Trying again in {backoff:.0f}s.")
            self.stopping.wait(backoff)
            backoff = min(backoff * 2, self.max_backoff)
        self.state = "stopped"

    def _failed(self, exc):
        with self.ready:
            self.state = "reconnecting"
            self.box.clear()
        self.error = self.scrub(str(exc) or type(exc).__name__)[:200]

    def _send(self, conn):
        base, last = None, conn.sent
        while not self.stopping.is_set():
            with self.ready:
                if not self.box:
                    self.ready.wait(0.2)
                item = self.box.popleft() if self.box else None
                setup = dict(self.setup)
            if item is None:
                conn.pump()
                continue
            kind, ts, data = item
            if base is None:  # the first keyframe: stream info and codec setup go ahead of it
                base = ts
                if rtmp.DATA in setup:
                    conn.send(rtmp.DATA, 0, rtmp.amf("@setDataFrame") + setup[rtmp.DATA])
                for k in (rtmp.VIDEO, rtmp.AUDIO):
                    if k in setup:
                        conn.send(k, 0, setup[k])
            if kind != rtmp.DATA:
                conn.send(kind, max(0, ts - base), data)
            now = time.monotonic()
            self.rates.append((now, conn.sent - last))
            self.sent += conn.sent - last
            last = conn.sent
            while self.rates and now - self.rates[0][0] > 5:
                self.rates.popleft()

    def stop(self):
        self.stopping.set()
        with self.ready:
            self.ready.notify_all()

    def info(self) -> dict:
        rates, box = list(self.rates), list(self.box)
        span = rates[-1][0] - rates[0][0] if len(rates) > 1 else 0
        live = self.state == "live"
        behind = box[-1][1] - box[0][1] if len(box) > 1 else 0
        lost = self.lost_at is not None and time.monotonic() - self.lost_at < 10
        health, reason = "good", ""
        if self.state in ("failed", "reconnecting"):
            health, reason = "bad", self.error or "No connection."
        elif self.state == "held":
            health, reason = "weak", "Waits until the picture is shown again."
        elif self.state == "connecting":
            health, reason = "weak", "Connecting."
        elif live and lost:
            health, reason = "bad", "The upload is too slow: pictures were left out."
        elif live and behind > 1000:
            health, reason = "weak", "The upload is %.1f s behind." % (behind / 1000)
        kbps = round(sum(b for _, b in rates) * 8 / 1000 / span) if live and span > 0.5 else 0
        return dict(name=self.name, state=self.state, error="" if live else self.error, health=health, reason=reason,
                    video_kbps=self.settings["video_kbps"], bitrate_kbps=kbps, buffer_ms=behind,
                    reconnects=self.reconnects, dropped=self.dropped,
                    live_s=round(time.time() - self.live_since, 1) if live and self.live_since else 0)


LIVE: set = set()  # running Streamers, so shutdown() can end them all


def shutdown(timeout: float = 10.0) -> int:
    """Stop every running stream and program (plugin unload). Returns how many streams were stopped."""
    running = list(LIVE)
    for streamer in running:
        streamer.stop(timeout)
    program.shutdown()
    return len(running)


class Streamer:
    """The program, encoded and sent to every target until stop().

    ``targets``: [{name, server, key}]; ``plan``: profiles.plan() for those names. The encoder is started
    again when it ends; each target connects, retries and gives up on its own.
    """

    ENCODER_TRIES = 5

    def __init__(self, show, targets: list[dict], plan: dict, ffmpeg: str, encoder: str, scrub=lambda s: s, log=None,
                 max_backoff: float = 30.0, max_reconnects: int = 50):
        self.show, self.plan, self.ffmpeg, self.encoder_name = show, plan, ffmpeg, encoder
        self.scrub, self.log = scrub, log or (lambda _m: None)
        self.errors: list[str] = []
        self.started_at, self.ended = time.time(), None
        self.encoder = None
        self.restarts = self.skipped = 0
        self.frames = 0
        self.offset, self.last_ts = 0, 0
        self.hide_key = hotkey.HideKey(lambda: show.hide("Hidden by you."), self._note)  # as the button does
        rows = {r["service"]: r for r in plan["services"]}
        self.targets = [Destination(t["name"], t["server"], t["key"], rows[t["name"]], scrub, self._note,
                                    lambda: bool(show.privacy), max_backoff, max_reconnects) for t in targets]
        self.groups = [[t for t in self.targets if rows[t.name]["encode"] == i] for i in range(len(plan["encodes"]))]
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="imk-stream", daemon=True)

    def start(self):
        LIVE.add(self)
        self._thread.start()
        return self

    def stop(self, timeout: float = 10.0):
        """End the stream: no ffmpeg and no thread of it is left on return."""
        self._stop.set()
        for t in self.targets:
            t.stop()
        self._thread.join(timeout)
        self.ended = "stopped"
        LIVE.discard(self)

    @property
    def alive(self) -> bool:
        return self._thread.is_alive()

    @property
    def state(self) -> str:
        if self.ended:
            return self.ended
        states = [t.state for t in self.targets]
        if "live" in states:
            return "live"
        if any(t.was_live or t.reconnects for t in self.targets):
            return "reconnecting"
        return "starting"

    def wait_connected(self, timeout: float) -> bool:
        """Until every target is live or has failed for good; True when at least one is live."""
        end = time.monotonic() + timeout
        while time.monotonic() < end and self.alive and any(t.state in ("connecting", "held") for t in self.targets):
            time.sleep(0.05)
        return self.state == "live"

    def _note(self, line: str):
        line = self.scrub(str(line).strip())
        if line:
            self.errors = (self.errors + [line])[-20:]
            self.log("stream: " + line)

    def _tag(self, encode, kind, ts, data):
        ts += self.offset  # an encoder that was started again begins at 0; services want time to go on
        self.last_ts = max(self.last_ts, ts)
        for t in self.groups[encode]:
            t.put(kind, ts, data)

    def _encode(self) -> bool:
        self.offset = self.last_ts + 40 if self.last_ts else 0
        try:
            self.encoder = Encoder(self.ffmpeg, self.plan["encodes"], self.encoder_name, self._tag, self._note)
        except OSError as exc:
            self._note(f"ffmpeg did not start: {type(exc).__name__}")
            return False
        self.show.sinks.append(self.encoder)
        return True

    def _drop_encoder(self):
        encoder, self.encoder = self.encoder, None
        if encoder:
            if encoder in self.show.sinks:
                self.show.sinks.remove(encoder)
            encoder.stop()
            self.skipped += encoder.skipped

    def _run(self):
        try:
            self.hide_key.start()
            self._supervise()
        except Exception as exc:  # whatever went wrong, nothing of the stream may keep running
            self._note(f"The stream ended: {type(exc).__name__}")
            self.ended = "failed"
        finally:
            self.hide_key.stop()
            for t in self.targets:
                t.stop()
            self._drop_encoder()
            for t in self.targets:
                if t.thread.ident:
                    t.thread.join(5)
            self.show.stop()
            LIVE.discard(self)

    def _supervise(self):
        if not self._encode():
            self.ended = "failed"
            return
        for t in self.targets:
            t.thread.start()
        quick, began = 0, time.monotonic()
        while not self._stop.wait(0.2):
            if all(t.state == "failed" for t in self.targets):
                self.ended = "failed"
                return
            if not self.show.running:
                self._note("The program ended.")
                self.ended = "failed"
                return
            if self.encoder.alive:
                continue
            quick = 0 if time.monotonic() - began > 60 else quick + 1
            self._note("The encoder stopped (%s); starting it again." % self.encoder.proc.returncode)
            self._drop_encoder()
            if quick >= self.ENCODER_TRIES or self._stop.wait(min(2 ** quick, 10) / 2):
                self.ended = None if self._stop.is_set() else "failed"
                return
            began, self.restarts = time.monotonic(), self.restarts + 1
            if not self._encode():
                self.ended = "failed"
                return
        self.ended = "stopped"

    def stats(self) -> dict:
        encoder, state = self.encoder, self.state
        p = encoder.progress if encoder else {}

        def num(key, cast=float):
            try:
                return cast(p.get(key, "").replace("x", "").strip())
            except ValueError:
                return None
        rows = [t.info() for t in self.targets]
        live = [r for r in rows if r["state"] == "live"]
        speed, fps = num("speed"), num("fps")
        behind = encoder.pictures.qsize() >= encoder.pictures.maxsize - 2 if encoder else False
        if state != "live":
            health = state
        elif len(live) < len(rows):
            health = "degraded"  # some targets are down, the rest are live
        elif behind or (speed is not None and speed < 0.9 and time.time() - self.started_at > 15):
            health = "slow"  # the encoder can't keep up: pick a lower preset
        elif any(r["health"] != "good" for r in live):
            health = "congested"  # the upload can't keep up
        else:
            health = "good"
        out_us = num("out_time_us", int)
        return dict(
            state=state, health=health, uptime_s=round(time.time() - self.started_at, 1),
            reconnects=sum(r["reconnects"] for r in rows), fps=fps, frames=num("frame", int),
            bitrate_kbps=sum(r["bitrate_kbps"] for r in rows), upload_kbps=sum(r["bitrate_kbps"] for r in rows),
            dropped_frames=sum(r["dropped"] for r in rows),
            skipped_frames=self.skipped + (encoder.skipped if encoder else 0) + self.show.late,
            encoder=self.encoder_name, encoder_restarts=self.restarts, encodes=len(self.plan["encodes"]),
            upload_needed_kbps=self.plan["upload_needed_kbps"], speed=speed,
            out_time_s=round(out_us / 1e6, 1) if out_us else None, services=rows, targets=rows,
            recent_errors=list(self.errors[-5:]), hide_key=self.hide_key.info(), program=self.show.info(),
        )
