"""imk_media_frames saves frames of a video as image files an agent can look at."""
import base64
import copy
import hashlib
import importlib
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import types
import unittest
import zlib
from unittest.mock import patch

pkg = types.ModuleType("frame_checks")
pkg.__path__ = [str(Path(__file__).resolve().parents[2] / "backend")]
sys.modules["frame_checks"] = pkg
contracts = importlib.import_module("frame_checks.contracts")
media = importlib.import_module("frame_checks.media")
runtime = importlib.import_module("frame_checks.render.runtime")


def find_ffmpeg():
    """Ducky's managed FFmpeg when the host is importable, else one on PATH or in the installed app."""
    try:
        return str(runtime._helper()[0]()[0])
    except Exception:
        pass
    installed = Path(os.environ.get("LOCALAPPDATA") or "") / "Programs" / "UEFN Ducky" / "_internal" / "tools" / "ffmpeg" / "ffmpeg.exe"
    return shutil.which("ffmpeg") or (str(installed) if installed.is_file() else "")


class Data:
    def __init__(self):
        self.docs, self.files = {}, {}
    def scope(self): return dict(kind="local", readOnly=False)
    def get(self, key, **kw): return copy.deepcopy(self.docs.get(key))
    def put(self, key, value, **kw): self.docs[key] = copy.deepcopy(value)
    def items(self, prefix=""): return {k: copy.deepcopy(v) for k, v in self.docs.items() if k.startswith(prefix)}
    def delete(self, key): self.docs.pop(key, None)
    def put_file(self, path, raw): self.files[path] = bytes(raw)
    def get_file(self, path): return self.files.get(path)


def png(width=4, height=3):
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xffffffff)
    rows = b"".join(bytes([0]) + bytes([16, 128, 240]) * width for _ in range(height))
    return bytes([137]) + b"PNG" + bytes([13, 10, 26, 10]) + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def fixture(tmp):
    data = Data()
    api = types.SimpleNamespace(data=data, plugin_id="fixture", changeset=types.SimpleNamespace(record=lambda **kw: None),
                                local_dir=lambda name: str(Path(tmp) / name))
    core = contracts.Core(api)
    pid = contracts.build(api, core)["imk_project_create"]("Pictures")["item"]["id"]
    return api, core, pid, media.build(api, core)


class Pictures(unittest.TestCase):
    def test_the_newest_picture_the_agent_made_becomes_project_media(self):
        with tempfile.TemporaryDirectory() as tmp:
            api, core, pid, actions = fixture(tmp)
            made = Path(tmp) / "codex" / "generated_images" / "thread-1"
            made.mkdir(parents=True)
            (made / "old.png").write_bytes(png(2, 2))
            os.utime(made / "old.png", (1, 1))
            (made / "new.png").write_bytes(png(8, 6))
            with patch.dict(os.environ, {"CODEX_HOME": str(Path(tmp) / "codex")}):
                out = actions["imk_media_add_picture"](project_id=pid, name="End card picture")
            self.assertTrue(out["ok"], out)
            self.assertTrue(out["path"].endswith("new.png"))
            row = next(m for m in core.get_project(pid)["video"]["media"] if m["id"] == out["item"]["id"])
            self.assertEqual((row["name"], row["kind"], row["w"], row["h"]), ("End card picture", "image", 8, 6))

    def test_a_picture_by_path_or_stored_asset(self):
        with tempfile.TemporaryDirectory() as tmp:
            api, core, pid, actions = fixture(tmp)
            file = Path(tmp) / "art.png"
            file.write_bytes(png(5, 5))
            by_path = actions["imk_media_add_picture"](project_id=pid, path=str(file))
            self.assertTrue(by_path["ok"], by_path)
            self.assertEqual(by_path["item"]["name"], "art")
            from frame_checks.artwork.assets import persist_image
            ref = persist_image(api, core, pid, "gateway.png", png(3, 2))
            stored = actions["imk_media_add_picture"](project_id=pid, asset_ref=ref["asset_ref"], name="End card picture")
            self.assertTrue(stored["ok"], stored)
            self.assertEqual((stored["item"]["w"], stored["item"]["h"]), (3, 2))
            self.assertEqual(len(core.get_project(pid)["video"]["media"]), 2)

    def test_nothing_made_says_so(self):
        with tempfile.TemporaryDirectory() as tmp:
            api, core, pid, actions = fixture(tmp)
            with patch.dict(os.environ, {"CODEX_HOME": str(Path(tmp) / "none")}), \
                 patch.object(importlib.import_module("frame_checks.media.frames"), "made_pictures", return_value=[]):
                out = actions["imk_media_add_picture"](project_id=pid)
            self.assertFalse(out["ok"])
            self.assertIn("Make one first", out["error"])
            self.assertFalse(actions["imk_media_add_picture"](project_id=pid, path=str(Path(tmp) / "missing.png"))["ok"])


class Frames(unittest.TestCase):
    def test_frames_of_a_stored_video_are_jpeg_files(self):
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            self.skipTest("no FFmpeg on this PC")
        with tempfile.TemporaryDirectory() as tmp, patch.object(runtime, "_helper", return_value=(lambda: (Path(ffmpeg), None), None)):
            clip = Path(tmp) / "clip.mp4"
            made = subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=30:duration=2",
                                   "-pix_fmt", "yuv420p", str(clip)], capture_output=True, timeout=60)
            if made.returncode != 0:
                self.skipTest("ffmpeg could not make a test clip")
            raw = clip.read_bytes()
            data = Data()
            api = types.SimpleNamespace(data=data, plugin_id="fixture", changeset=types.SimpleNamespace(record=lambda **kw: None),
                                        local_dir=lambda name: str(Path(tmp) / name))
            core = contracts.Core(api)
            pid = contracts.build(api, core)["imk_project_create"]("Frames")["item"]["id"]
            actions = media.build(api, core)
            aid = actions["imk_asset_begin"](pid, "clip.mp4", "video/mp4", len(raw), hashlib.sha256(raw).hexdigest())["item"]["id"]
            self.assertTrue(actions["imk_asset_putchunk"](aid, 0, base64.b64encode(raw).decode(), hashlib.sha256(raw).hexdigest())["ok"])
            self.assertTrue(actions["imk_asset_commit"](aid)["ok"])
            rev = core.get_project(pid)["revision"]
            self.assertTrue(actions["imk_media_put"](pid, "v1", dict(asset_ref=aid, name="clip.mp4", kind="video", w=320, h=180, duration=2), rev)["ok"])
            out = actions["imk_media_frames"](project_id=pid, media_id="v1", count=3, width=160)
            self.assertTrue(out["ok"], out)
            self.assertEqual(len(out["frames"]), 3)
            for frame in out["frames"]:
                self.assertTrue(Path(frame["path"]).read_bytes().startswith(b"\xff\xd8"), "a JPEG file")
            at = actions["imk_media_frames"](project_id=pid, media_id="v1", times=[1.5])
            self.assertEqual([f["time"] for f in at["frames"]], [1.5])
            as_text = actions["imk_media_frames"](project_id=pid, media_id="v1", times="[0.5, 1.25]")
            self.assertEqual([f["time"] for f in as_text["frames"]], [0.5, 1.25])
            self.assertFalse(actions["imk_media_frames"](project_id=pid, media_id="nope")["ok"])


if __name__ == "__main__":
    unittest.main()
