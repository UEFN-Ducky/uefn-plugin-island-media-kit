import sys as _sys, types as _types
from pathlib import Path as _Path
if "imk_runtime" not in _sys.modules:
    _pkg = _types.ModuleType("imk_runtime")
    _pkg.__path__ = [str(_Path(__file__).resolve().parents[2] / "backend")]
    _sys.modules["imk_runtime"] = _pkg
"""Focused real-image transport checks in isolated temporary local storage."""
import copy
import hashlib
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from test_export_variants import fixture, Core
from imk_runtime.media.artwork_materialize import build

class MaterializeTests(unittest.TestCase):
    def setUp(self):
        self.project, self.data = fixture()
        for value in self.data.docs.values():
            if "chunks" in value:
                value["project_id"] = "p"
        self.scope = dict(kind="local", readOnly=False)
        self.data.scope = lambda: copy.deepcopy(self.scope)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.calls = []
        self.core = Core()
        self.core._lock = lambda pid: threading.RLock()
        self.core.get_project = lambda pid: copy.deepcopy(self.project)
        self.api = SimpleNamespace(data=self.data, local_dir=lambda name: self.temp.name)
        def link(project_id, path):
            self.calls.append((project_id, path))
            return dict(ok=True, item=dict(id="linked"), job=dict(id="ingest"))
        self.action = build(self.api, self.core, link)["imk_artwork_materialize"]

    def test_exact_b_bytes_unique_immutable_original_and_a_unchanged(self):
        before = copy.deepcopy((self.project, self.data.docs, self.data.files))
        first = self.action("p", "B", "landArt", 7)
        second = self.action("p", "B", "landArt", 7)
        self.assertTrue(first["ok"]); self.assertTrue(second["ok"])
        self.assertNotEqual(self.calls[0][1], self.calls[1][1])
        raw = Path(self.calls[0][1]).read_bytes()
        self.assertEqual(raw, self.data.files["asset-B"])
        self.assertEqual(hashlib.sha256(raw).hexdigest(), first["artwork"]["sha256"])
        self.assertEqual((self.project, self.data.docs, self.data.files), before)
        self.assertTrue(first["original_checks_preserved"])

    def test_refuses_revision_scope_stale_corrupt_and_foreign_assets_before_link(self):
        original = copy.deepcopy((self.project, self.data.docs, self.data.files))
        for case in ("revision", "scope", "stale", "corrupt", "foreign"):
            self.project, self.data.docs, self.data.files = copy.deepcopy(original)
            self.scope = dict(kind="local", readOnly=False)
            revision = 7
            if case == "revision": revision = 6
            if case == "scope": self.scope["readOnly"] = True  # a read-only copy (a team copy may materialize)
            if case == "stale": self.project["variants"]["B"]["srcName"] = "changed"
            if case == "corrupt": self.data.files["asset-B"] = b"corrupt"
            if case == "foreign": self.data.docs["asset.asset-B"]["project_id"] = "other"
            result = self.action("p", "B", "landArt", revision)
            self.assertFalse(result["ok"], case)
            self.assertEqual(self.calls, [])

    def test_scope_switch_after_write_does_not_link(self):
        def local_dir(name):
            self.scope["label"] = "changed"
            return self.temp.name
        self.api.local_dir = local_dir
        self.assertFalse(self.action("p", "B", "landArt", 7)["ok"])
        self.assertEqual(self.calls, [])

    def test_link_failure_is_propagated(self):
        action = build(self.api, self.core, lambda **kw: dict(ok=False, code="queue_full"))["imk_artwork_materialize"]
        self.assertEqual(action("p", "B", "landArt", 7), dict(ok=False, code="queue_full"))

if __name__ == "__main__":
    unittest.main(verbosity=2)
