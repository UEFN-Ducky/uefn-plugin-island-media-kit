"""Live RTMP(S) out through one ffmpeg: presets, tee multistream, overlay, reconnect, stats.

Imports only the stdlib, so tests can run it against a local ffmpeg RTMP listener.
"""
from __future__ import annotations

import os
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

PRESETS = {
    "720p30": dict(width=1280, height=720, fps=30, bitrate=4500),
    "1080p30": dict(width=1920, height=1080, fps=30, bitrate=6000),
    "1080p60": dict(width=1920, height=1080, fps=60, bitrate=9000),
}
AUDIO_KBPS = 160
_SLAVE_FAILED = re.compile(r"Slave muxer #(\d+) failed")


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
        return ["-re", "-stream_loop", "-1", "-i", path]
    if kind == "screen":
        # ponytail: whole desktop via gdigrab with silent audio; the Record tab can hand over a window title.
        title = str(source.get("window") or "")
        if sys.platform.startswith("linux") and wayland.is_wayland():
            return wayland.video_input(fps) + ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
        if sys.platform == "darwin":
            return capture_command.mac_screen_input(fps) + [
                "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
        if sys.platform.startswith("linux"):
            return ["-f", "x11grab", "-framerate", str(fps), "-i", os.environ.get("DISPLAY") or ":0",
                    "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
        return ["-f", "gdigrab", "-framerate", str(fps), "-i", f"title={title}" if title else "desktop",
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


def tee_spec(urls: list[str]) -> str:
    """One tee output; onfail=ignore lets the other targets keep going when one drops."""
    def esc(url):
        return url.replace("\\", "\\\\").replace("|", "\\|").replace("[", "\\[").replace("]", "\\]")
    return "|".join(f"[f=flv:onfail=ignore]{esc(u)}" for u in urls)


def build_command(ffmpeg: str, urls: list[str], preset: str = "1080p30", source: dict | None = None,
                  overlay: dict | None = None, encoder: str = "libopenh264") -> list[str]:
    if preset not in PRESETS:
        raise ValueError("Preset must be one of " + ", ".join(PRESETS) + ".")
    if not urls:
        raise ValueError("Pick at least one target with a stream key.")
    p = PRESETS[preset]
    src = source_args(source, p["fps"])
    n_src = src.count("-i")
    ov = overlay_args(overlay)
    scale = f"scale={p['width']}:{p['height']}:force_original_aspect_ratio=decrease,pad={p['width']}:{p['height']}:(ow-iw)/2:(oh-ih)/2,fps={p['fps']}"
    if ov:
        x, y = int((overlay or {}).get("x", 0)), int((overlay or {}).get("y", 0))
        graph = f"[0:v]{scale}[base];[base][{n_src}:v]overlay={x}:{y}:shortest=0,format=yuv420p[v]"
    else:
        graph = f"[0:v]{scale},format=yuv420p[v]"
    audio = "1:a" if n_src > 1 else "0:a?"
    rate = f"{p['bitrate']}k"
    if encoder == "libx264":
        enc = ["-preset", "veryfast", "-tune", "zerolatency"]
    elif encoder == "h264_nvenc":
        enc = ["-preset", "p4", "-tune", "ll"]
    else:
        enc = []
    return ([ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "warning", "-progress", "pipe:1", "-stats_period", "1"]
            + src + ov
            + ["-filter_complex", graph, "-map", "[v]", "-map", audio,
               "-c:v", encoder, *enc, "-b:v", rate, "-maxrate", rate, "-bufsize", f"{p['bitrate'] * 2}k",
               "-g", str(p["fps"] * 2), "-keyint_min", str(p["fps"] * 2),
               "-c:a", "aac", "-b:a", f"{AUDIO_KBPS}k", "-ar", "48000", "-ac", "2",
               "-f", "tee", tee_spec(urls)])


LIVE: set = set()  # running Streamers, so shutdown() can end them all


def shutdown(timeout: float = 10.0) -> int:
    """Stop every running stream (plugin unload). Returns how many were stopped."""
    running = list(LIVE)
    for streamer in running:
        streamer.stop(timeout)
    return len(running)


class Streamer:
    """Runs ffmpeg and restarts it with backoff when it exits (auto-reconnect) until stop()."""

    def __init__(self, command: list[str], names: list[str], scrub, log=None,
                 max_backoff: float = 30.0, max_reconnects: int = 50, rejoin_after: float = 60.0,
                 target_kbps: int | None = None):
        self.target_kbps = target_kbps
        self.command, self.names, self.scrub, self.log = command, list(names), scrub, log or (lambda _m: None)
        self.max_backoff, self.max_reconnects, self.rejoin_after = max_backoff, max_reconnects, rejoin_after
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._proc = None
        self.started_at = time.time()
        self.reconnects = 0
        self.state = "starting"
        self.progress: dict = {}
        self.dropped: dict[int, float] = {}  # tee slave index -> when it dropped
        self.errors: list[str] = []
        self._thread = threading.Thread(target=self._run, name="imk-stream", daemon=True)

    def start(self):
        LIVE.add(self)
        self._thread.start()
        return self

    def stop(self, timeout: float = 10.0):
        """End the stream: ffmpeg is killed, the supervisor and reader threads have exited on return."""
        self._stop.set()
        with self._lock:
            proc = self._proc
        if proc and proc.poll() is None:
            proc.terminate()
        self._thread.join(timeout)
        if proc and proc.poll() is None:  # ponytail: terminate is TerminateProcess on Windows; belt and braces
            proc.kill()
            proc.wait(5)
        self.state = "stopped"
        LIVE.discard(self)

    @property
    def alive(self) -> bool:
        return self._thread.is_alive()

    def _note(self, line: str):
        line = self.scrub(line.strip())
        if not line:
            return
        m = _SLAVE_FAILED.search(line)
        if m:
            self.dropped.setdefault(int(m.group(1)), time.time())
        self.errors = (self.errors + [line])[-20:]
        self.log("stream: " + line)

    def _read_progress(self, proc):
        block = {}
        for raw in proc.stdout:
            key, _, value = raw.strip().partition("=")
            if not key:
                continue
            block[key] = value
            if key == "progress":
                self.progress = block
                if self.state != "live":
                    self.state = "live"
                block = {}

    def _read_errors(self, proc):
        for raw in proc.stderr:
            self._note(raw)

    def _run(self):
        try:
            self._supervise()
        finally:
            LIVE.discard(self)  # stopped, gave up or failed to start: nothing of it keeps running

    def _supervise(self):
        backoff = 1.0
        while not self._stop.is_set():
            began = time.time()
            self.dropped = {}
            try:
                proc, feed = wayland.popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                           stderr=subprocess.PIPE, text=True, errors="replace",
                                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except wayland.PortalUnavailable as exc:
                self._note(str(exc))
                self.state = "failed"
                return
            except OSError as exc:
                self._note(f"ffmpeg did not start: {type(exc).__name__}")
                self.state = "failed"
                return
            with self._lock:
                self._proc = proc
            readers = [threading.Thread(target=f, args=(proc,), daemon=True, name="imk-stream-reader")
                       for f in (self._read_progress, self._read_errors)]
            for t in readers:
                t.start()
            while True:
                try:
                    code = proc.wait(1)
                    break
                except subprocess.TimeoutExpired:
                    if self._stop.is_set():  # also covers a stop() that raced this Popen
                        proc.kill()
                    # tee never re-adds a dropped slave: after rejoin_after, restart so it comes back.
                    # ponytail: costs the healthy targets a ~2 s blip; per-target relays if that matters.
                    elif (self.dropped and len(self.dropped) < len(self.names)
                            and time.time() - min(self.dropped.values()) >= self.rejoin_after):
                        self._note("Restarting to bring dropped targets back.")
                        proc.terminate()
            for t in readers:
                t.join(5)
            for pipe in (proc.stdin, proc.stdout, proc.stderr):
                try:
                    pipe.close()
                except OSError:
                    pass
            if feed:  # a reconnect opens a fresh one (the restore token keeps it silent)
                feed.close()
            if self._stop.is_set():
                break
            if time.time() - began > 60:
                backoff = 1.0  # a long healthy run starts the backoff over
            if self.reconnects >= self.max_reconnects:
                self.state = "failed"
                self._note(f"Gave up after {self.reconnects} reconnects.")
                return
            self.reconnects += 1
            self.state = "reconnecting"
            self._note(f"ffmpeg exited ({code}); reconnecting in {backoff:.0f}s.")
            if self._stop.wait(backoff):
                break
            backoff = min(backoff * 2, self.max_backoff)
        self.state = "stopped"

    def stats(self) -> dict:
        p = self.progress
        def num(key, cast=float):
            try:
                return cast(p.get(key, "").replace("kbits/s", "").replace("x", "").strip())
            except ValueError:
                return None
        out_us = num("out_time_us", int) or num("out_time_ms", int)
        speed = num("speed")
        if self.state != "live":
            health = self.state
        elif self.dropped:
            health = "degraded"  # some targets are down, the rest are live
        elif speed is not None and speed < 0.9:
            health = "slow"  # the encoder can't keep up: pick a lower preset
        else:
            health = "good"
        return dict(
            state=self.state, health=health, uptime_s=round(time.time() - self.started_at, 1),
            reconnects=self.reconnects, fps=num("fps"), frames=num("frame", int),
            # tee reports bitrate=N/A; the encoder runs CBR at the preset's rate, so that is shown instead.
            bitrate_kbps=num("bitrate") or self.target_kbps,
            dropped_frames=num("drop_frames", int), duplicated_frames=num("dup_frames", int),
            speed=speed, out_time_s=round(out_us / 1e6, 1) if out_us else None,
            targets=[dict(name=n, state="dropped" if i in self.dropped else self.state)
                     for i, n in enumerate(self.names)],
            recent_errors=list(self.errors[-5:]),
        )
