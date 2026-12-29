"""End-to-end host harness: the real plugin registered on an in-memory host, with the app's ffmpeg.

The plugin loads under its own package name so ``backend.*`` means the Ducky app (its managed
ffmpeg), exactly as inside the app. A thread stands in for the panel and draws motion frames
(flat colour per frame index) through the real imk_motion_frame_claim / imk_motion_frame_put.
"""
from __future__ import annotations

import base64
import copy
import importlib
import json
import subprocess
import sys
import tempfile
import threading
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = Path.home() / "Documents/GitHub/UEFN-Ducky-Release/ducky_app"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))
import backend  # noqa: E402
# One pytest run shares one `backend`: the app's or the plugin's, whichever loaded first. The plugin's
# runtime imports backend.agent.* from the app, and other suites import the plugin's backend.*, so both
# folders serve the name.
for _folder in (APP / "backend", ROOT / "backend"):
    if str(_folder) not in backend.__path__:
        backend.__path__.append(str(_folder))
# Asking the app for its AI services loads every plugin installed on this PC, with its threads and
# the person's real data. A test run has no plugins.
from backend.uefn_plugins.plugin_host import boot as _boot  # noqa: E402
_boot.get_enabled_plugin_ids = list
_boot._LOADED = True
# Nor does it tell the Ducky that is open on this PC about the projects it makes.
sys.modules["frontend.ui_web.verse_editor.panel_events"] = types.SimpleNamespace(push_agent_event=lambda event: None)


def ffmpeg_pair():
    """The app's managed (ffmpeg, ffprobe); a dev Python finds the installed app's copy."""
    from backend.agent.video.ffmpeg_install import binaries
    pair = binaries()
    if pair is None:
        from frontend.install_info import _read_uninstall_entry
        entry = _read_uninstall_entry()
        location = Path(entry[0]["InstallLocation"]) if entry else None
        for candidate in ((location / "_internal", location) if location else ()):
            if (candidate / "tools/ffmpeg/ffmpeg.exe").is_file():
                sys._MEIPASS = str(candidate)
                pair = binaries()
                break
    if pair is None:
        raise RuntimeError("The Ducky app's managed ffmpeg is required.")
    return tuple(map(str, pair))


FFMPEG, FFPROBE = ffmpeg_pair()


def plugin():
    if "imk_e2e" not in sys.modules:
        pkg = types.ModuleType("imk_e2e")
        pkg.__path__ = [str(ROOT)]
        sys.modules["imk_e2e"] = pkg
    return importlib.import_module("imk_e2e.backend")


class MemoryData:
    def __init__(self):
        self.docs, self.files = {}, {}

    def scope(self):
        return dict(kind="personal", teamId="e2e", label="e2e", readOnly=False)

    def get(self, key, **_):
        return copy.deepcopy(self.docs.get(key))

    def items(self, prefix=""):
        return copy.deepcopy({k: v for k, v in self.docs.items() if k.startswith(prefix)})

    def keys(self, prefix=""):
        return [k for k in self.docs if k.startswith(prefix)]

    def put(self, key, value, **_):
        self.docs[key] = copy.deepcopy(value)

    def delete(self, key):
        self.docs.pop(key, None)

    def put_file(self, path, raw):
        self.files[path] = bytes(raw)

    def get_file(self, path):
        return self.files.get(path)

    def delete_file(self, path):
        self.files.pop(path, None)


class Host:
    """register(api) on a fresh in-memory host; ``self.tools`` are the MCP tools."""

    def __init__(self, paint=None):
        # paint(job) -> (r, g, b) for a motion frame; the default shades by frame index.
        self.paint = paint or (lambda job: ((job["index"] * 7) % 256, 255 - (job["index"] * 7) % 256, 90))
        self.tools, self.logs = {}, []
        self.tmp = Path(tempfile.mkdtemp(prefix="imk-e2e-"))
        host = self

        class API:
            plugin_id = "island-media-kit"
            data = MemoryData()
            changeset = types.SimpleNamespace(record=lambda **kw: None)

            def tool(self, fn=None, **kw):
                def keep(f):
                    host.tools[kw.get("name", f.__name__)] = f
                    return f
                return keep(fn) if fn else keep

            def register_panel_rpc(self, name, fn):
                pass

            def register_pipeline_node(self, name):
                return lambda fn: fn

            def panel_state(self):
                return dict(open=True, visible=True)

            def is_enabled(self):
                return True

            def log(self, message):
                host.logs.append(str(message))

            def local_dir(self, name=""):
                path = host.tmp / (name or "local")
                path.mkdir(parents=True, exist_ok=True)
                return path

        self.api = API()
        plugin().register(self.api, agent_jobs=False)
        # The panel observes the managed runtime on load; probes refuse without a fresh observation.
        self.tools["imk_render_runtime_status"]()
        self._stop = threading.Event()
        self._panel = threading.Thread(target=self._draw, daemon=True)
        self._panel.start()

    def _draw(self):
        """Like the panel: claim a batch, put each frame back as a PNG."""
        claim, put = self.tools["imk_motion_frame_claim"], self.tools["imk_motion_frame_put"]
        while not self._stop.is_set():
            job = claim().get("job")
            if not job:
                self._stop.wait(.002)
                continue
            for frame in job.get("frames") or [dict(id=job["id"], index=job["index"], t=job["t"])]:
                rgb = tuple(self.paint(dict(job, index=frame["index"], t=frame["t"])))
                png = flat_png(job["w"], job["h"], rgb)
                put(job_id=frame["id"], rgba_b64=base64.b64encode(png).decode("ascii"))

    def close(self):
        import shutil
        self._stop.set()
        self._panel.join(2)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def call(self, tool, **kw):
        out = self.tools[tool](**kw)
        if not isinstance(out, dict) or out.get("ok") is False:
            raise AssertionError("%s failed: %s" % (tool, json.dumps(out, default=str)[:600]))
        return out

    def revision(self, pid):
        return self.call("imk_project_get", project_id=pid)["item"]["revision"]

    def export(self, pid, sequence_id, kind="mp4", resolution=480):
        """Export the sequence in the backend and write the verified file; returns its path."""
        job, out = "", None
        for _ in range(24):
            out = self.tools["imk_export_sequence"](project_id=pid, sequence_id=sequence_id, kind=kind, job_id=job,
                                                    expected_revision=None if job else self.revision(pid),
                                                    wait_seconds=100, resolution=resolution)
            if out.get("status") not in ("queued", "running"):
                break
            job = out["job_id"]
        if not out or out.get("status") != "succeeded":
            raise AssertionError("export failed: %s" % json.dumps(out, default=str)[:1500])
        ref = out["files"][0]["asset_ref"]
        manifest = self.call("imk_asset_get", asset_id=ref)["item"]
        raw = b"".join(base64.b64decode(self.call("imk_asset_get", asset_id=ref, index=i)["b64"])
                       for i in range(manifest["chunk_count"]))
        path = self.tmp / ("export." + kind)
        path.write_bytes(raw)
        return path


    def wait(self, tool, done, seconds=180, **kw):
        """Poll a status tool until done(result) is true."""
        import time
        deadline = time.monotonic() + seconds
        while True:
            out = self.call(tool, **kw)
            if done(out):
                return out
            if time.monotonic() > deadline:
                raise AssertionError("%s never finished: %s" % (tool, json.dumps(out, default=str)[:600]))
            time.sleep(.25)


_PNGS = {}


def flat_png(w, h, rgb):
    """A w x h RGBA PNG of one colour (cached; a browser's canvas.toBlob stands here)."""
    import struct
    import zlib
    key = (w, h, rgb)
    if key not in _PNGS:
        def chunk(kind, body):
            return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xffffffff)
        row = b"\x00" + bytes([*rgb, 255]) * w
        _PNGS[key] = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
                      + chunk(b"IDAT", zlib.compress(row * h, 6)) + chunk(b"IEND", b""))
    return _PNGS[key]


def probe(path):
    """ffprobe streams + container duration."""
    out = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "stream=codec_type,codec_name,duration:format=duration",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    data = json.loads(out)
    return dict(duration=float(data["format"]["duration"]), streams=[s["codec_type"] for s in data["streams"]],
                codecs=[s["codec_name"] for s in data["streams"]])


def frame_rgb(path, at):
    """Mean RGB of one decoded frame at ``at`` seconds (1x1 scale)."""
    raw = subprocess.run([FFMPEG, "-v", "error", "-ss", str(at), "-i", str(path), "-frames:v", "1", "-vf", "scale=1:1",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    return tuple(raw[:3])


def tone_wav(seconds=2.0, hz=440, rate=48000):
    """A short sine WAV to stand in for a recorded voice take."""
    import io
    import math
    import struct
    import wave
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(9000 * math.sin(2 * math.pi * hz * i / rate)))
                               for i in range(int(seconds * rate))))
    return buf.getvalue()
