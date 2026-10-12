"""Exercise actual linked admission at giant stat sizes without reading bytes."""
import copy
import importlib
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

pkg = types.ModuleType("large_checks")
pkg.__path__ = [str(Path(__file__).resolve().parents[2] / "backend")]
sys.modules["large_checks"] = pkg
linked = importlib.import_module("large_checks.media.linked")
contracts = importlib.import_module("large_checks.contracts")
media = importlib.import_module("large_checks.media")

class Data:
    def __init__(self): self.docs = {}
    def scope(self): return dict(kind="local", readOnly=False)
    def get(self, key, **kw): return copy.deepcopy(self.docs.get(key))
    def put(self, key, value, **kw): self.docs[key] = copy.deepcopy(value)
    def items(self, prefix=""): return {k:copy.deepcopy(v) for k,v in self.docs.items() if k.startswith(prefix)}
    def delete(self, key): self.docs.pop(key, None)

class LargeAdmission(unittest.TestCase):
    def test_actual_admission_at_large_stat_boundaries(self):
        for size in (499999999,500000000,7*1024**3+1,32*1024**3+1):
            with self.subTest(size=size):
                data=Data();records=[]
                api=types.SimpleNamespace(data=data,plugin_id="fixture",changeset=types.SimpleNamespace(record=lambda **kw:records.append(kw)))
                core=contracts.Core(api)
                pid=contracts.build(api,core)["imk_project_create"]("Large admission")["item"]["id"]
                path=types.SimpleNamespace(is_absolute=lambda:True,resolve=lambda **kw:path,suffix=".mp4",name="giant.mp4",open=lambda *a:(_ for _ in ()).throw(AssertionError("Admission must not read bytes")))
                identity=dict(size=size,mtime_ns=1,device=2,inode=3)
                with patch.object(linked,"Path",return_value=path),patch.object(linked,"_identity",return_value=identity),patch.object(linked.threading,"Thread") as worker:
                    result=linked.build(api,core)["imk_media_link"](pid,"absolute-source")
                self.assertTrue(result["ok"],result)
                self.assertFalse(result["original_copied"])
                self.assertEqual(result["item"]["size"],size)
                self.assertEqual(result["item"]["source_stat"]["size"],str(size))
                self.assertEqual(result["job"]["status"],"queued")
                worker.return_value.start.assert_called_once()
                self.assertTrue(any(r["command"]=="imk_media_link" for r in records))
    def test_generated_asset_has_no_total_byte_or_scope_ceiling(self):
        data=Data();api=types.SimpleNamespace(data=data,plugin_id="fixture",changeset=types.SimpleNamespace(record=lambda **kw:None))
        core=contracts.Core(api)
        pid=contracts.build(api,core)["imk_project_create"]("Output admission")["item"]["id"]
        data.put("asset.existing",dict(size=64*1024**3,status="ready"))
        result=media.build(api,core)["imk_asset_begin"](pid,"output.webm","video/webm",32*1024**3+1,"a"*64)
        self.assertTrue(result["ok"],result)
        self.assertIsNone(result["limits"]["asset_bytes"])
        self.assertIsNone(result["limits"]["scope_bytes"])

if __name__=="__main__": unittest.main()
