"""Running ffmpeg captures: a recording, or a replay buffer (ring of segments), and the takes they leave.

Every capture has a take record on disk (``<root>/takes/<id>.json``), written before ffmpeg starts.
However a capture ends (stop, time limit, full disk, a crashed ffmpeg or a crashed app) ``finalize``
turns what is on disk into the finished file and adds it to its project once.

Take states: starting, recording, recorded (ended, not finished yet), finalizing, ready (finished,
not in a project), imported, failed (nothing usable), discarded.
"""
from __future__ import annotations
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from . import command, wayland

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
STARTUP_SECONDS = 1.5
OPEN_STATES = ("starting", "recording", "recorded", "finalizing")
KEEP_FREE = 512 * 1024 * 1024   # a recording ends by itself while this much disk is still free
FRAGMENTED = "+frag_keyframe+empty_moov+default_base_moof"
RAW = re.compile(r"recording(-\d{3,})?\.mp4")  # finished files are "<label> <id>.mp4"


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


# ---- settings on the ffmpeg command -------------------------------------------------------------

QUALITY = {"low": 30, "standard": 23, "high": 18, "max": 13}      # crf / cq
MBITS = {"low": 4, "standard": 8, "high": 16, "max": 40}          # encoders without a quality scale
_trials = {}


def encoder_works(ffmpeg, name):
    """True when this ffmpeg really encodes a frame with ``name`` on this PC."""
    key = (str(ffmpeg), name)
    if key not in _trials:
        try:
            _trials[key] = subprocess.run(
                [str(ffmpeg), "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=size=256x256",
                 "-frames:v", "1", "-c:v", name, "-f", "null", "-"],
                capture_output=True, timeout=30, creationflags=_NO_WINDOW).returncode == 0
        except (OSError, subprocess.SubprocessError):
            _trials[key] = False
    return _trials[key]


def split_seconds(settings):
    """Seconds per file, or 0. A size is held by capping the bitrate, so it becomes a length."""
    wanted = []
    if settings.get("split_minutes"):
        wanted.append(float(settings["split_minutes"]) * 60)
    if settings.get("split_mb"):
        bits = float(settings["split_mb"]) * 1024 * 1024 * 8 * .9
        wanted.append(bits / ((MBITS[settings.get("quality") or "standard"] + .4) * 1e6))
    return max(2, int(min(wanted))) if wanted else 0


def hide_cursor(inputs):
    """The same inputs without the mouse pointer (Wayland's portal has no such choice)."""
    out, device = [], ""
    for text in map(str, inputs):
        if out and out[-1] == "-f":
            device = text
        if text == "-i" and device in ("gdigrab", "x11grab"):
            out += ["-draw_mouse", "0"]
        if "ddagrab=" in text:
            text = text.replace("ddagrab=", "ddagrab=draw_mouse=0:", 1)
        if "gfxcapture=" in text:
            text = text.replace("gfxcapture=", "gfxcapture=capture_cursor=0:", 1)
        if out and out[-1] == "-capture_cursor":
            text = "0"
        out.append(text)
    return out


def tune(cmd, mode, settings, max_bytes=0):
    """Lay the recording settings over a finished ffmpeg command (its last argument is the output)."""
    cmd = [str(a) for a in cmd]
    head = max(i for i, a in enumerate(cmd) if a == "-i") + 2
    pre, args, out = cmd[:head], cmd[head:-1], cmd[-1]

    def put(flag, value):
        if flag in args:
            args[args.index(flag) + 1] = str(value)
        else:
            args.extend([flag, str(value)])

    height = int(settings.get("height") or 0)
    if height:
        if "-vf" in args:
            put("-vf", args[args.index("-vf") + 1] + ",scale=-2:min(ih\\,%d)" % height)
        else:  # a filter graph of its own: scale what comes out of it
            put("-s", "%dx%d" % (round(height * 16 / 9 / 2) * 2, height))
    quality = settings.get("quality") or "standard"
    if quality != "standard":
        for flag in ("-crf", "-cq"):
            if flag in args:
                put(flag, QUALITY[quality])
        if "-b:v" in args:
            put("-b:v", "%dM" % MBITS[quality])
    if mode == "replay":
        return pre + args + [out]
    if settings.get("max_seconds") == 0 and "-t" in args:
        at = args.index("-t")
        del args[at:at + 2]
    if "-g" not in args:  # a killed recorder loses at most the last fragment, one key frame long
        args.extend(["-g", str(2 * int(settings.get("fps") or 30))])
    each = split_seconds(settings)
    if each:
        if settings.get("split_mb") and "-b:v" not in args:
            args.extend(["-maxrate", "%dM" % MBITS[quality], "-bufsize", "%dM" % MBITS[quality]])
        if "-movflags" in args:
            at = args.index("-movflags")
            del args[at:at + 2]
        args.extend(["-force_key_frames", "expr:gte(t,n_forced*%d)" % each, "-f", "segment", "-segment_time", str(each),
                     "-segment_format", "mp4", "-segment_format_options", "movflags=" + FRAGMENTED,
                     "-reset_timestamps", "1"])
        path = Path(out)
        return pre + args + [str(path.with_name(path.stem + "-%03d" + path.suffix))]
    args.extend(["-flush_packets", "1"])
    if max_bytes:
        args.extend(["-fs", str(int(max_bytes))])
    return pre + args + [out]


# ---- take records -------------------------------------------------------------------------------

_io = threading.RLock()       # short: one read-change-write of a take record
_locks = {}                   # take id -> lock held while it is finished
HELD = set()                  # take ids this process is recording or finishing


def takes_dir():
    return Path(root()) / "takes"


def take_path(ident):
    ident = str(ident)
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", ident):
        raise ValueError("No recording with that id.")
    return takes_dir() / (ident + ".json")


def save_take(take):
    path = take_path(take["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name("%s.%s.part" % (path.name, uuid.uuid4().hex[:6]))
    with _io:
        part.write_text(json.dumps(take, indent=1), "utf-8")
        for left in range(8, -1, -1):
            try:
                os.replace(part, path)
                break
            except PermissionError:  # Windows: another program is reading it right now
                if not left:
                    part.unlink(missing_ok=True)
                    raise
                time.sleep(.05)
    return take


def load_take(ident):
    try:
        take = json.loads(take_path(ident).read_text("utf-8"))
        return take if isinstance(take, dict) and take.get("id") else None
    except (OSError, ValueError):
        return None


def update_take(ident, **fields):
    with _io:
        take = load_take(ident)
        if take is None:
            return None
        take.update(fields)
        return save_take(take)


def all_takes():
    """Every take on this PC, newest first."""
    try:
        rows = [load_take(p.stem) for p in takes_dir().glob("*.json")]
    except OSError:
        rows = []
    return sorted((t for t in rows if t), key=lambda t: t.get("started") or 0, reverse=True)


def process_ref(pid):
    """A process as (pid, start time): a pid alone is used again by other programs."""
    try:
        import psutil
        return dict(pid=pid, start=round(psutil.Process(pid).create_time(), 2))
    except Exception:
        return dict(pid=pid, start=0)


def alive(ref):
    if not isinstance(ref, dict) or not ref.get("pid"):
        return False
    try:
        import psutil
        found = psutil.Process(ref["pid"])
        return abs(found.create_time() - ref.get("start", 0)) < 1 and found.status() != psutil.STATUS_ZOMBIE
    except Exception:
        return False


def in_use(take):
    """True while a running app still records or finishes this take."""
    owner = take.get("owner") or {}
    if owner.get("pid") == os.getpid():
        return take["id"] in HELD
    return alive(owner)


def end_orphan(take):
    """The app is gone but its ffmpeg may still run: end it, and only it."""
    ref = take.get("recorder")
    if alive(ref):
        try:
            import psutil
            found = psutil.Process(ref["pid"])
            found.kill()
            found.wait(10)
        except Exception:
            pass


@contextmanager
def finishing(ident):
    """One finisher per take, over all threads and all running apps. Yields False when another app has it."""
    with _io:
        lock = _locks.setdefault(ident, threading.RLock())
    with lock:
        path = take_path(ident).with_suffix(".lock")
        path.parent.mkdir(parents=True, exist_ok=True)
        mine = False
        for _attempt in range(2):
            try:
                handle = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except (FileExistsError, PermissionError):
                try:
                    holder = json.loads(path.read_text("utf-8"))
                    if holder.get("pid") != os.getpid() and alive(holder):
                        break
                except (OSError, ValueError):
                    try:  # being written this moment
                        if time.time() - path.stat().st_mtime < 5:
                            break
                    except OSError:
                        continue
                path.unlink(missing_ok=True)  # left by an app that is gone
                continue
            with os.fdopen(handle, "w") as out:
                json.dump(process_ref(os.getpid()), out)
            mine = True
            break
        try:
            yield mine
        finally:
            if mine:
                path.unlink(missing_ok=True)


# ---- the finalizer ------------------------------------------------------------------------------

def probe(path):
    """Length, size and sound of a media file, read by ffmpeg; None when it can't be played."""
    run = subprocess.run([str(ffmpeg_path()), "-hide_banner", "-i", str(path)], capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=120, creationflags=_NO_WINDOW)
    text = run.stderr or ""
    video = re.search(r"Stream #.*Video:.*?\b(\d{2,5})x(\d{2,5})\b", text)
    if not video:
        return None
    length = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", text)
    seconds = int(length[1]) * 3600 + int(length[2]) * 60 + float(length[3]) if length else 0.
    return dict(seconds=round(seconds, 2), width=int(video[1]), height=int(video[2]),
                audio=len(re.findall(r"Stream #.*Audio:", text)), bytes=Path(path).stat().st_size)


COPYING = set()  # ffmpeg copies in progress; shutdown() ends them


def _copy(args, out):
    """Stream copy into ``out``; False when ffmpeg refused. Never leaves a half file under that name."""
    part = out.with_name(out.stem + ".part" + out.suffix)
    proc = subprocess.Popen([str(ffmpeg_path()), "-hide_banner", "-loglevel", "error", "-y", *args, "-map", "0", "-c", "copy",
                             "-movflags", "+faststart", str(part)], stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=_NO_WINDOW)
    COPYING.add(proc)
    try:
        code = proc.wait(timeout=3600)
        if proc not in COPYING:
            raise ValueError("Finishing was interrupted; it goes on at the next start.")
        if code != 0 or not part.exists() or not part.stat().st_size:
            return False
        os.replace(part, out)
        return True
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        return False
    finally:
        COPYING.discard(proc)
        part.unlink(missing_ok=True)


def segments(folder):
    return [(p, p.stat().st_mtime) for p in Path(folder).glob("seg*.ts") if p.stat().st_size > 0]


def join_replay(folder, seconds, out):
    """The newest ``seconds`` of a ring as one mp4 (stream copy, so it starts on a key frame)."""
    picked = command.pick_segments(segments(folder), float(seconds))
    if not picked:
        raise ValueError("The replay buffer has nothing yet; wait a few seconds.")
    tag = uuid.uuid4().hex[:6]
    listing, whole = folder / ("list-%s.txt" % tag), folder / ("join-%s.mp4" % tag)
    try:
        listing.write_text(command.concat_list(picked), "utf-8")
        if not _copy(["-f", "concat", "-safe", "0", "-i", str(listing)], whole):
            raise ValueError("The replay could not be saved.")
        extra = ((probe(whole) or {}).get("seconds") or 0) - float(seconds)
        if extra <= .5 or not _copy(["-ss", "%.3f" % extra, "-i", str(whole)], out):
            os.replace(whole, out)
    finally:
        listing.unlink(missing_ok=True)
        whole.unlink(missing_ok=True)
    return out


def file_name(take, number=0, kind="Recording"):
    label = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", str(take.get("label") or "")).strip(" .")
    return "%s %s%s.mp4" % (label or kind, take["id"], "-%d" % number if number else "")


def _finish_files(take):
    """(files, raw) of an ended capture: playable files under their last name, and what they came from."""
    folder = Path(take["folder"])
    if take["mode"] == "replay":
        ring = [p for p, _ in segments(folder)]
        if not ring:
            return [], []
        out = join_replay(folder, take["seconds"], folder / file_name(take, kind="Replay"))
        return [dict(file=str(out), **(probe(out) or dict(bytes=out.stat().st_size)))], ring
    raws = sorted(p for p in folder.glob("*.mp4") if RAW.fullmatch(p.name) and p.stat().st_size > 0) if folder.is_dir() else []
    files, used = [], []
    for index, raw in enumerate(raws):
        out = folder / file_name(take, index + 1 if len(raws) > 1 else 0)
        info = probe(out) if _copy(["-i", str(raw)], out) else None
        # The recorder's own file is only let go once its copy is whole.
        if info and info["seconds"] > 0 and info["bytes"] > raw.stat().st_size * .8:
            files.append(dict(file=str(out), **info))
            used.append(raw)
            continue
        out.unlink(missing_ok=True)
        info = probe(raw)
        if info:
            files.append(dict(file=str(raw), **info))
    return files, used


def _tail(folder):
    try:
        lines = (Path(folder) / "ffmpeg.log").read_text("utf-8", "replace").strip().splitlines()
        return lines[-1][:200] if lines else ""
    except OSError:
        return ""


def finalize(ident, importer=None, project_id="", ended_by=""):
    """The one way a capture ends. Finishes the files, then adds each to the take's project once.
    Safe to call again: it goes on where the last call stopped, and an imported take stays as it is.

    ``importer(project_id, path, name)`` returns the media row, or raises ValueError with the reason."""
    with finishing(ident) as mine:
        take = load_take(ident)
        if take is None:
            raise ValueError("No recording with that id.")
        if not mine or take["state"] in ("imported", "discarded"):
            return take
        held = ident in HELD
        HELD.add(ident)
        try:
            fields = dict(state="finalizing", owner=process_ref(os.getpid()), ended=take.get("ended") or time.time(),
                          ended_by=take.get("ended_by") or ended_by or "crash", error="")
            if project_id and not any(f.get("media_id") for f in take.get("files") or []):
                fields["project_id"] = project_id
            take = update_take(ident, **fields)
            if not take.get("files"):
                try:
                    files, raw = _finish_files(take)
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    return update_take(ident, state="recorded", error=str(exc)[:200] or "The recording could not be finished.")
                if not files:
                    return update_take(ident, state="failed", error=_tail(take["folder"]) or "Nothing was recorded.")
                take = update_take(ident, files=files, copied=[p.name for p in raw])
                for path in raw:
                    try:
                        path.unlink(missing_ok=True)
                    except OSError:
                        pass  # a cleanup takes it later
            error = ""
            if importer and take.get("project_id"):
                for index, row in enumerate(take["files"]):
                    if row.get("media_id"):
                        continue
                    try:
                        media = importer(take["project_id"], row["file"], Path(row["file"]).name)
                    except ValueError as exc:
                        error = str(exc)
                        break
                    row.update(media_id=str((media or {}).get("id") or "added"))
                    take = update_take(ident, files=take["files"])
            done = all(row.get("media_id") for row in take["files"])
            return update_take(ident, state="imported" if done else "ready", error=error)
        finally:
            if not held:
                HELD.discard(ident)


# ---- running captures ---------------------------------------------------------------------------

LIVE = set()  # started Sessions not yet stopped (even if ffmpeg died on its own), for shutdown()
WATCHERS = set()  # threads that wait for an ffmpeg to end and finish its take


def shutdown():
    """Stop every capture (plugin unload): ffmpeg is gone on return. A recording is closed cleanly and
    finished at the next start; a replay buffer nobody saved is let go."""
    running, watchers = list(LIVE), list(WATCHERS)
    for s in running:
        s.leaving = True
    for proc in list(COPYING):
        COPYING.discard(proc)
        proc.kill()
    for s in running:
        s.stop()
        update_take(s.id, state="discarded" if s.mode == "replay" else "recorded", ended_by="shutdown", ended=time.time())
        if s.mode == "replay":
            for path, _ in segments(s.folder):
                path.unlink(missing_ok=True)
        HELD.discard(s.id)
    for thread in watchers:
        thread.join(30)
    return len(running)


class Session:
    def __init__(self, mode, target, title, fps, audio, label="", seconds=30, max_seconds=3600, base=None,
                 settings=None, project_id="", on_end=None):
        self.id = uuid.uuid4().hex[:10]
        self.mode, self.target, self.title, self.label = mode, target, title, label
        self.fps, self.audio, self.seconds, self.max_seconds = fps, audio, seconds, max_seconds
        self.settings = dict(settings or {}, fps=fps, max_seconds=max_seconds)
        self.project_id = project_id
        self.on_end = on_end      # called once, from a thread of its own, when ffmpeg has ended
        self.kept = base is None  # a capture into a folder of the caller's own leaves no take record
        self.folder = Path(base or self.settings.get("folder") or root()) / self.id
        self.started = time.time()
        self.starts_at = 0.       # while a countdown runs
        self.cancelled = threading.Event()
        self.proc = None
        self.feed = None  # Wayland: the portal + GStreamer feed ffmpeg reads the screen from
        self.backend = ""
        self.has_audio = False
        self.output = None
        self.log = None
        self.lock = threading.Lock()
        self.saving = threading.Lock()
        self.saves = 0
        self.stopping = False
        self.leaving = False
        self.watcher = None
        self.max_bytes = 0

    def _command(self, ffmpeg, inputs, has_audio):
        encoder = self.settings.get("encoder") or "auto"
        if encoder == "auto":
            encoder = pick_encoder(ffmpeg)
        elif not encoder_works(ffmpeg, encoder):
            raise ValueError("%s does not work on this PC; choose another encoder or auto." % encoder)
        if self.settings.get("cursor") is False:
            inputs = hide_cursor(inputs)
        if self.mode == "replay":
            cmd = command.replay_command(ffmpeg, inputs, has_audio, self.folder / "seg%03d.ts", self.seconds, encoder)
        else:
            self.output = self.folder / "recording.mp4"
            cmd = command.record_command(ffmpeg, inputs, has_audio, self.output, self.max_seconds, encoder)
        return tune(cmd, self.mode, self.settings, self.max_bytes)

    def take(self):
        return dict(id=self.id, mode=self.mode, target=self.target, title=self.title, label=self.label,
                    project_id=self.project_id, state="starting", started=self.started, ended=0, ended_by="",
                    seconds=self.seconds, max_seconds=self.max_seconds, folder=str(self.folder), files=[], markers=[],
                    pinned=False, error="", owner=process_ref(os.getpid()), recorder={}, settings=self.settings)

    def count_down(self, seconds):
        """Wait before the capture starts; False when it was stopped meanwhile."""
        self.starts_at = time.time() + seconds
        LIVE.add(self)
        stopped = self.cancelled.wait(seconds)
        self.starts_at = 0.
        if stopped:
            LIVE.discard(self)
        return not stopped

    def start(self):
        """Try each capture backend until one stays up past the startup window."""
        ffmpeg = ffmpeg_path()
        self.folder.mkdir(parents=True, exist_ok=True)
        if self.mode == "record":
            free = shutil.disk_usage(self.folder).free
            if free < 2 * KEEP_FREE:
                self._drop()
                raise ValueError("The disk is almost full; free some space or choose another folder.")
            self.max_bytes = free - KEEP_FREE
        self.started = time.time()
        if self.kept:
            HELD.add(self.id)
            save_take(self.take())
        try:
            return self._start(ffmpeg)
        except BaseException:
            LIVE.discard(self)
            HELD.discard(self.id)
            self._drop()
            raise

    def _drop(self):
        """A capture that never ran leaves nothing behind."""
        take_path(self.id).unlink(missing_ok=True)
        shutil.rmtree(self.folder, ignore_errors=True)

    def _start(self, ffmpeg):
        wanted = command.audio_input(self.audio, device_text(ffmpeg))
        last = ""
        for inputs, has_audio in command.candidates(self.target, self.title, self.fps, wanted):
            argv = self._command(ffmpeg, inputs, has_audio)
            log = open(self.folder / "ffmpeg.log", "wb")
            try:
                proc, feed = wayland.popen(argv, stdin=subprocess.PIPE,
                                           stdout=subprocess.DEVNULL, stderr=log, creationflags=_NO_WINDOW)
            except wayland.PortalUnavailable as exc:
                log.close()
                raise ValueError(str(exc)) from None
            except OSError as exc:
                log.close()
                raise ValueError("ffmpeg could not start: " + str(exc)[:120]) from None
            update_take(self.id, state="recording", recorder=process_ref(proc.pid))
            try:
                proc.wait(timeout=STARTUP_SECONDS)
            except subprocess.TimeoutExpired:
                pass
            # A limit of a second or two is over before the startup window is.
            if proc.poll() is None or (proc.returncode == 0 and self.mode == "record" and self._recorded()):
                self.proc, self.has_audio, self.log, self.feed = proc, has_audio, log, feed
                self.backend = next((b for b in ("ddagrab", "x11grab") if any(b in str(a) for a in inputs)),
                                    "pipewire" if feed else "gdigrab")
                LIVE.add(self)
                if self.on_end:
                    self.watcher = threading.Thread(target=self._watch, name="imk-take-" + self.id, daemon=True)
                    WATCHERS.add(self.watcher)
                    self.watcher.start()
                if self.cancelled.is_set():
                    self.cancel()
                    raise ValueError("The recording was cancelled.")
                return self
            log.close()
            proc.stdin.close()
            if feed:
                feed.close()
            last = self._tail()
        raise ValueError("Capture could not start" + (": " + last if last else "."))

    def _recorded(self):
        return any(RAW.fullmatch(p.name) and p.stat().st_size > 0 for p in self.folder.glob("*.mp4"))

    def _watch(self):
        """ffmpeg ended, by stop() or by itself: close up and hand the take to the finalizer."""
        try:
            self.proc.wait()
            if self.leaving or self.stopping or self.cancelled.is_set():
                return
            by = self.end_reason()
            self.stop()
            self.on_end(self, by)
        finally:
            WATCHERS.discard(threading.current_thread())

    def end_reason(self):
        if self.stopping:
            return "stop"
        if self.proc is None or self.proc.returncode != 0:
            return "crash"
        if self.mode == "record" and self.max_seconds and time.time() - self.started >= self.max_seconds - 1:
            return "time_limit"
        size = sum(p.stat().st_size for p in self.folder.glob("recording*.mp4"))
        return "disk_full" if self.max_bytes and size > self.max_bytes * .95 else "source_ended"

    def join(self):
        if self.watcher and self.watcher is not threading.current_thread():
            self.watcher.join(30)

    def _tail(self):
        return _tail(self.folder)

    @property
    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def segments(self):
        return segments(self.folder)

    def save_replay(self, seconds=None, name=None):
        """Join the newest segments into an mp4 (stream copy). The buffer keeps running."""
        if self.mode != "replay":
            raise ValueError("Only a replay buffer can save a replay.")
        with self.saving:  # quick presses wait their turn, and each gets its own file
            if name is None:
                self.saves += 1
                name = file_name(dict(id=self.id, label=self.label), self.saves, "Replay")
            return join_replay(self.folder, float(seconds or self.seconds), self.folder / name)

    def stop(self, kill=False):
        """Finish cleanly: ffmpeg reads q on stdin and closes the file (kill=True: end it at once)."""
        with self.lock:
            LIVE.discard(self)
            if self.proc is None:
                self.cancelled.set()  # still counting down
                return
            if self.proc.poll() is None:
                self.stopping = True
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
        self.cancelled.set()
        self.stop(kill=True)
        self.join()
        update_take(self.id, state="discarded", ended_by="cancel", ended=time.time())
        HELD.discard(self.id)

    def info(self):
        take = load_take(self.id) or {}
        files = take.get("files") or []
        paths = [Path(f["file"]) for f in files] or [p for p in self.folder.glob("*.mp4") if RAW.fullmatch(p.name)]
        size = sum(p.stat().st_size for p in paths if p.exists()) if self.mode == "record" or files else 0
        end = take.get("ended") or time.time()
        path = str(paths[0]) if files else str(self.output or "")
        return dict(id=self.id, mode=self.mode, target=self.target, label=self.label, running=self.running,
                    state="countdown" if self.starts_at else take.get("state") or "starting",
                    starts_in=round(max(0., self.starts_at - time.time()), 1), ended_by=take.get("ended_by", ""),
                    project_id=take.get("project_id") or self.project_id, error=take.get("error", ""),
                    media_ids=[f["media_id"] for f in files if f.get("media_id")], markers=take.get("markers") or [],
                    backend=self.backend, audio=self.has_audio, fps=self.fps,
                    seconds=round(0. if self.starts_at else end - self.started, 1),
                    max_seconds=self.max_seconds, file=path, files=[f["file"] for f in files],
                    bytes=size, folder=str(self.folder))
