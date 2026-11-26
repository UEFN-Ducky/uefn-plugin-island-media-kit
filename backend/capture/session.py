"""Running ffmpeg captures: a recording to one file, or a replay buffer (ring of segments)."""
from __future__ import annotations
import os
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path

from . import command, wayland

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
STARTUP_SECONDS = 1.5


def root():
    if sys.platform.startswith("linux"):
        xdg = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
        return Path(xdg) / "UEFN-Ducky" / "imk-recordings"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "UEFN-Ducky" / "imk-recordings"
    base = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
    return Path(base) / "UEFN-Ducky" / "imk-recordings"


def ffmpeg_path():
    from backend.agent.video import ffmpeg_install
    return ffmpeg_install.ensure_installed()[0]


def pick_encoder(ffmpeg):
    """First H.264 encoder that really encodes here (trial-encode probe, cached per ffmpeg)."""
    from ..stream.engine import pick_encoder as pick
    return pick(str(ffmpeg))


_devices = {}


def device_text(ffmpeg):
    if "text" not in _devices:
        try:
            run = subprocess.run([str(ffmpeg), "-hide_banner", "-devices"], capture_output=True, text=True,
                                 timeout=15, creationflags=_NO_WINDOW)
            _devices["text"] = (run.stdout or "") + (run.stderr or "")
        except (OSError, subprocess.TimeoutExpired):
            _devices["text"] = ""
    return _devices["text"]


LIVE = set()  # started Sessions not yet stopped (even if ffmpeg died on its own), for shutdown()


def shutdown():
    """Stop every capture (plugin unload): recordings are finished cleanly, then ffmpeg is gone."""
    running = list(LIVE)
    for s in running:
        s.stop()
    return len(running)


class Session:
    def __init__(self, mode, target, title, fps, audio, label="", seconds=30, max_seconds=3600, base=None):
        self.id = uuid.uuid4().hex[:10]
        self.mode, self.target, self.title, self.label = mode, target, title, label
        self.fps, self.audio, self.seconds, self.max_seconds = fps, audio, seconds, max_seconds
        self.folder = Path(base or root()) / self.id
        self.started = time.time()
        self.proc = None
        self.feed = None  # Wayland: the portal + GStreamer feed ffmpeg reads the screen from
        self.backend = ""
        self.has_audio = False
        self.output = None
        self.log = None
        self.lock = threading.Lock()

    def _command(self, ffmpeg, inputs, has_audio):
        encoder = pick_encoder(ffmpeg)
        if self.mode == "replay":
            return command.replay_command(ffmpeg, inputs, has_audio, self.folder / "seg%03d.ts", self.seconds, encoder)
        self.output = self.folder / "recording.mp4"
        return command.record_command(ffmpeg, inputs, has_audio, self.output, self.max_seconds, encoder)

    def start(self):
        """Try each capture backend until one stays up past the startup window."""
        ffmpeg = ffmpeg_path()
        self.folder.mkdir(parents=True, exist_ok=True)
        wanted = command.audio_input(self.audio, device_text(ffmpeg))
        last = ""
        for inputs, has_audio in command.candidates(self.target, self.title, self.fps, wanted):
            log = open(self.folder / "ffmpeg.log", "wb")
            try:
                proc, feed = wayland.popen(self._command(ffmpeg, inputs, has_audio), stdin=subprocess.PIPE,
                                           stdout=subprocess.DEVNULL, stderr=log, creationflags=_NO_WINDOW)
            except wayland.PortalUnavailable as exc:
                log.close()
                raise ValueError(str(exc)) from None
            except OSError as exc:
                log.close()
                raise ValueError("ffmpeg could not start: " + str(exc)[:120]) from None
            try:
                proc.wait(timeout=STARTUP_SECONDS)
            except subprocess.TimeoutExpired:
                self.proc, self.has_audio, self.log, self.feed = proc, has_audio, log, feed
                self.backend = next((b for b in ("ddagrab", "x11grab") if any(b in a for a in inputs)),
                                    "pipewire" if feed else "gdigrab")
                LIVE.add(self)
                return self
            log.close()
            proc.stdin.close()
            if feed:
                feed.close()
            last = self._tail()
        raise ValueError("Capture could not start" + (": " + last if last else "."))

    def _tail(self):
        try:
            lines = (self.folder / "ffmpeg.log").read_text("utf-8", "replace").strip().splitlines()
            return lines[-1][:200] if lines else ""
        except OSError:
            return ""

    @property
    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def segments(self):
        return [(p, p.stat().st_mtime) for p in self.folder.glob("seg*.ts") if p.stat().st_size > 0]

    def save_replay(self, seconds=None, name=None):
        """Join the newest segments into an mp4 (stream copy). The buffer keeps running."""
        if self.mode != "replay":
            raise ValueError("Only a replay buffer can save a replay.")
        picked = command.pick_segments(self.segments(), float(seconds or self.seconds))
        if not picked:
            raise ValueError("The replay buffer has nothing yet; wait a few seconds.")
        listing = self.folder / ("list-" + uuid.uuid4().hex[:6] + ".txt")
        listing.write_text(command.concat_list(picked), "utf-8")
        out = self.folder / (name or "replay-%d.mp4" % int(time.time()))
        run = subprocess.run([str(ffmpeg_path()), "-hide_banner", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
                              "-c", "copy", "-movflags", "+faststart", str(out)],
                             capture_output=True, timeout=120, creationflags=_NO_WINDOW)
        listing.unlink(missing_ok=True)
        if run.returncode != 0 or not out.exists():
            raise ValueError("The replay could not be saved.")
        return out

    def stop(self, kill=False):
        """Finish cleanly: ffmpeg reads q on stdin and closes the file (kill=True: end it at once)."""
        with self.lock:
            LIVE.discard(self)
            if self.proc is None:
                return
            if self.proc.poll() is None:
                try:
                    if kill:
                        raise OSError("cancel")
                    self.proc.stdin.write(b"q\n")
                    self.proc.stdin.flush()
                    self.proc.wait(timeout=10)
                except (OSError, ValueError, subprocess.TimeoutExpired):
                    self.proc.kill()
                    self.proc.wait(timeout=5)
            for handle in (self.proc.stdin, self.log):
                try:
                    handle.close()
                except (OSError, AttributeError):
                    pass
            if self.feed:
                self.feed.close()
                self.feed = None

    def cancel(self):
        """Throw the capture away: ffmpeg is killed, nothing is saved."""
        self.stop(kill=True)

    def info(self):
        size = self.output.stat().st_size if self.output and self.output.exists() else 0
        return dict(id=self.id, mode=self.mode, target=self.target, label=self.label, running=self.running,
                    backend=self.backend, audio=self.has_audio, fps=self.fps, seconds=round(time.time() - self.started, 1),
                    file=str(self.output) if self.output else "", bytes=size, folder=str(self.folder))
