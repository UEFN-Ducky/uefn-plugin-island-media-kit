"""Undoing a media removal in the panel puts the row back; its retired asset returns with it."""
import base64
import copy
import hashlib
import importlib
from pathlib import Path
import struct
import sys
import types
import unittest
import zlib

pkg = types.ModuleType("undo_checks")
pkg.__path__ = [str(Path(__file__).resolve().parents[2] / "backend")]
sys.modules["undo_checks"] = pkg
contracts = importlib.import_module("undo_checks.contracts")
media = importlib.import_module("undo_checks.media")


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


def png(w=2, h=2):
    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xffffffff)
    raw = b"".join(b"\x00" + b"\xff\x00\x00" * w for _ in range(h))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


class MediaUndo(unittest.TestCase):
    def test_removed_media_comes_back_with_its_asset(self):
        data = Data()
        api = types.SimpleNamespace(data=data, plugin_id="fixture", changeset=types.SimpleNamespace(record=lambda **kw: None))
        core = contracts.Core(api)
        projects = contracts.build(api, core)
        actions = media.build(api, core)
        pid = projects["imk_project_create"]("Undo")["item"]["id"]
        raw = png()
        begun = actions["imk_asset_begin"](pid, "still.png", "image/png", len(raw), hashlib.sha256(raw).hexdigest())
        self.assertTrue(begun["ok"], begun)
        aid = begun["item"]["id"]
        self.assertTrue(actions["imk_asset_putchunk"](aid, 0, base64.b64encode(raw).decode(), hashlib.sha256(raw).hexdigest())["ok"])
        self.assertTrue(actions["imk_asset_commit"](aid)["ok"])
        rev = lambda: core.get_project(pid)["revision"]
        fields = dict(asset_ref=aid, name="still.png", kind="image", w=2, h=2, duration=5)
        self.assertTrue(actions["imk_media_put"](pid, "m1", fields, rev())["ok"])
        removed = actions["imk_media_remove"](pid, "m1", rev())
        self.assertTrue(removed["ok"], removed)
        self.assertEqual(data.get("asset." + aid)["status"], "deleted")
        back = actions["imk_media_put"](pid, "m1", fields, rev())
        self.assertTrue(back["ok"], back)
        self.assertEqual(data.get("asset." + aid)["status"], "ready")
        self.assertEqual([m["id"] for m in core.get_project(pid)["video"]["media"]], ["m1"])


if __name__ == "__main__":
    unittest.main()
