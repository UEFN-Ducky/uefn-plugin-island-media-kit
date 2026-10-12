import sys as _sys, types as _types
from pathlib import Path as _Path
if "imk_runtime" not in _sys.modules:
    _pkg = _types.ModuleType("imk_runtime")
    _pkg.__path__ = [str(_Path(__file__).resolve().parents[2] / "backend")]
    _sys.modules["imk_runtime"] = _pkg
"""Lossless verified relink regressions; run as backend.media.test_linked_identity."""
import copy
import hashlib
import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from imk_runtime.media import linked
from imk_runtime.contracts import Core, build, lossless_source_stat
from imk_runtime.render.identity import frozen_stat_matches

class IdentityTests(unittest.TestCase):
    def setUp(self):
        self.raw = b"verified original"
        self.exact = dict(size=len(self.raw), mtime_ns=1791766534202914801,
                          device=9007199254740993, inode=9007199254740995)
        sha = hashlib.sha256(self.raw).hexdigest()
        self.asset = dict(id="asset", storage="linked", linked_source_id="asset",
                          source_stat=copy.deepcopy(self.exact), size=len(self.raw), sha256=sha,
                          status="ready", decode_verified=True, verification="bytes_sha256_linked_stat")
        self.row = dict(id="media", asset_ref="asset", linked_source_id="asset",
                        source_kind="linked", source_stat=dict(self.exact, device=9007199254740992),
                        sha256=sha, metadata_sha256=sha, metadata_verified=True)
        self.private = dict(path="original", source_stat=copy.deepcopy(self.exact), sha256=sha,
                            chunks=[dict(index=0, size=len(self.raw), sha256=sha)])
        self.docs = {"link.asset":self.private}
        self.data = SimpleNamespace(get=lambda key, **kwargs:copy.deepcopy(self.docs.get(key)),
                                    put=lambda key,value:self.docs.update({key:copy.deepcopy(value)}),
                                    scope=lambda:dict(kind="local", readOnly=False))
        self.path = SimpleNamespace(open=lambda mode:io.BytesIO(self.raw))
        self.patches = [patch.object(linked, "Path", return_value=self.path),
                        patch.object(linked, "_identity", side_effect=lambda path:copy.deepcopy(self.exact))]
        for p in self.patches: p.start(); self.addCleanup(p.stop)

    def test_relink_and_supported_save_keep_neighbor_ids_exact(self):
        repaired = linked.verified_relink_row(self.data, self.row, self.asset)
        self.assertEqual(repaired["source_stat"]["device"], "9007199254740993")
        self.assertEqual(repaired["source_stat"]["inode"], "9007199254740995")
        core = Core(SimpleNamespace(data=self.data, plugin_id="fixture",
                    changeset=SimpleNamespace(record=lambda **kwargs:None)))
        actions = build(core.api, core)
        result = actions["imk_project_create"]("identity fixture", dict(video=dict(media=[repaired],seqs=[])))
        self.assertTrue(result["ok"], result)
        pid = result["item"]["id"]
        # JSON text is the panel boundary: identity is already strings before parse.
        browser = json.loads(json.dumps(result["item"]))
        saved = actions["imk_project_save"](pid, browser, result["revision"])
        self.assertTrue(saved["ok"], saved)
        self.assertEqual(saved["item"]["video"]["media"][0]["source_stat"], lossless_source_stat(self.exact))
        readback = core.get_project(pid)["video"]["media"][0]["source_stat"]
        self.assertEqual(readback, lossless_source_stat(self.exact))
        self.assertTrue(frozen_stat_matches(readback, self.exact))
        for field in ("device", "inode"):
            rounded = dict(readback, **{field: str(int(float(self.exact[field])))})
            self.assertFalse(frozen_stat_matches(rounded, self.exact))

    def test_private_changed_neighbor_ids_reject(self):
        for field in ("device", "inode"):
            for delta in (-1, 1):
                with self.subTest(field=field,delta=delta):
                    original = self.exact[field]
                    self.exact[field] += delta
                    try:
                        with self.assertRaises(ValueError):
                            linked.resolve_linked_source(self.data, self.asset)
                    finally: self.exact[field] = original

    def test_asset_link_sha_proxy_mismatch_reject(self):
        for field,value in (("asset_ref","proxy"),("linked_source_id","other"),
                            ("sha256","0"*64),("metadata_sha256","0"*64),("source_kind","proxy")):
            with self.subTest(field=field):
                row = dict(self.row, **{field:value})
                with self.assertRaises(ValueError): linked.verified_relink_row(self.data,row,self.asset)
        asset = dict(self.asset,storage="chunks")
        with self.assertRaises(ValueError): linked.verified_relink_row(self.data,self.row,asset)

    def test_changed_bytes_same_stat_reject(self):
        self.raw = b"changed original!"
        with self.assertRaises(ValueError): linked.verified_relink_row(self.data,self.row,self.asset)

    def test_float_and_noncanonical_transport_reject(self):
        for value in (float(9007199254740993), "09007199254740993", True):
            with self.assertRaises(ValueError):
                lossless_source_stat(dict(self.exact,device=value))

if __name__ == "__main__": unittest.main()
