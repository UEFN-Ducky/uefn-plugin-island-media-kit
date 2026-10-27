import sys as _sys, types as _types
from pathlib import Path as _Path
if "imk_runtime" not in _sys.modules:
    _pkg = _types.ModuleType("imk_runtime")
    _pkg.__path__ = [str(_Path(__file__).resolve().parents[2] / "backend")]
    _sys.modules["imk_runtime"] = _pkg
"""A saved export gets its own named doc (ducky_find finds the file by name), and every
export record stays on this PC: a path never syncs to a team (plugin.json data_local)."""
import json
import tempfile
import unittest
from pathlib import Path
from imk_runtime.render.background import build


class _Data:
    def __init__(self):
        self.docs = {}

    def get(self, key, default=None):
        return self.docs.get(key, default)

    def put(self, key, value):
        self.docs[key] = value

    def scope(self):
        return {"kind": "local", "readOnly": False}


class ExportSaveFindableTests(unittest.TestCase):
    def test_saved_export_is_a_named_local_doc(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "render.mp4"
            cache.write_bytes(b"x" * 20)
            data = _Data()
            data.docs["asset.a"] = {"local_output_path": str(cache), "size": 20}
            job = {"id": "j1", "project_id": "p", "sequence_id": "s", "status": "succeeded",
                   "outputs": [{"asset_ref": "a"}],
                   "request": {"output": {"container": "mp4", "width": 1920, "height": 1080}}}
            api = _types.SimpleNamespace(data=data)
            core = _types.SimpleNamespace(get_project=lambda pid: {
                "name": "UEFN Ducky Promo", "video": {"seqs": [{"id": "s", "name": "Trailer 1"}]}})
            actions = {"imk_render_get": lambda job_id="": {"ok": True, "item": job}}
            save = build(api, core, actions)["imk_export_save"]

            out = save(job_id="j1", folder=str(Path(tmp) / "out"))
            self.assertTrue(out["ok"], out)
            doc = data.docs["export.file.j1"]
            self.assertEqual(doc["name"], "UEFN Ducky Promo - Trailer 1 - 1080p.mp4")
            self.assertEqual(doc["path"], out["path"])
            self.assertEqual((doc["project_id"], doc["sequence_id"], doc["size"]), ("p", "s", 20))

    def test_export_records_never_sync_to_a_team(self):
        manifest = json.loads((Path(__file__).resolve().parents[2] / "plugin.json").read_text(encoding="utf-8"))
        self.assertIn("export.", manifest["data_local"])


if __name__ == "__main__":
    unittest.main()
