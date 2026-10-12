import sys as _sys, types as _types
from pathlib import Path as _Path
if "imk_runtime" not in _sys.modules:
    _pkg = _types.ModuleType("imk_runtime")
    _pkg.__path__ = [str(_Path(__file__).resolve().parents[2] / "backend")]
    _sys.modules["imk_runtime"] = _pkg
import unittest
import time
from types import SimpleNamespace
from imk_runtime.automation.admission import install
from test_qa_admission import Data
class ClaimTests(unittest.TestCase):
    def case(self,age=0):
        data=Data();rpc={}
        data.put("qa.request",dict(id="request",time=int(time.time()*1000)-age))
        api=SimpleNamespace(data=data,register_panel_rpc=lambda n,f:rpc.update({n:f}),
            changeset=SimpleNamespace(record=lambda **k:None))
        install(api,"qa",900000,lambda **k:dict(ok=True))
        return data,rpc
    def test_exactly_once_and_owner_finish(self):
        data,rpc=self.case()
        self.assertTrue(rpc["imk_qa_claim"]("request","panel1")["claimed"])
        self.assertFalse(rpc["imk_qa_claim"]("request","panel1")["claimed"])
        self.assertFalse(rpc["imk_qa_claim"]("request","panel2")["claimed"])
        self.assertEqual(rpc["imk_qa_finish"]("request","panel2")["code"],"not_owner")
        self.assertTrue(rpc["imk_qa_finish"]("request","panel1","unavailable","remount")["ok"])
        self.assertEqual(rpc["imk_qa_claim"]("request","panel2")["code"],"terminal")
        self.assertEqual(data.items("qa.acceptance."),{})
    def test_expired_never_claimed(self):
        data,rpc=self.case(900001)
        self.assertEqual(rpc["imk_qa_claim"]("request","panel")["code"],"expired")
    def test_cancelled_never_claimed(self):
        data,rpc=self.case();data.docs["qa.request"]["cancel_requested"]=True
        self.assertEqual(rpc["imk_qa_claim"]("request","panel")["code"],"cancelled")
if __name__=="__main__":unittest.main()
