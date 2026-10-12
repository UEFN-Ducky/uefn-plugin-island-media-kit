import sys as _sys, types as _types
from pathlib import Path as _Path
if "imk_runtime" not in _sys.modules:
    _pkg = _types.ModuleType("imk_runtime")
    _pkg.__path__ = [str(_Path(__file__).resolve().parents[2] / "backend")]
    _sys.modules["imk_runtime"] = _pkg
"""Admission lifecycle regressions using isolated data."""
import unittest
import time
from types import SimpleNamespace
from imk_runtime.automation.qa import build

class Data:
    def __init__(self): self.docs={}
    def get(self,k): return self.docs.get(k)
    def put(self,k,v): self.docs[k]=v
    def items(self,p): return {k:v for k,v in self.docs.items() if k.startswith(p)}
    def scope(self): return {}

class AdmissionTests(unittest.TestCase):
    def setup_case(self, disposition=None, running=False, age=1000):
        data=Data(); now=int(time.time()*1000)
        prior=dict(id="old",time=now-age,stage="non-native")
        data.put("qa.request",prior);data.put("qa.request.old",prior)
        if disposition:
            data.put("qa.panel.one",dict(observed_at=now,qa_protocol=2,visible=True,
                request_id="old",request_running=running,
                qa_transport=dict(last=dict(request_id="old",request_time=prior["time"],
                    running=running,disposition=disposition))))
        api=SimpleNamespace(data=data,register_panel_rpc=lambda *a:None,changeset=SimpleNamespace(record=lambda **k:None))
        return data,build(api,SimpleNamespace(emit=lambda *a:None))
    def test_remount_rejection_terminal_without_fake_report(self):
        data,actions=self.setup_case("predates-mount")
        self.assertTrue(actions["imk_qa_request"](stage="non-native")["ok"])
        result=actions["imk_qa_get"](request_id="old")
        self.assertEqual(result["status"],"rejected")
        self.assertTrue(result["terminal"]);self.assertEqual(result["reports"],[])
    def test_get_acknowledges_remount_rejection(self):
        data,actions=self.setup_case("predates-mount")
        result=actions["imk_qa_get"](request_id="old")
        self.assertTrue(result["terminal"])
        self.assertEqual(result["status"],"rejected")
        self.assertEqual(result["reports"],[])
    def test_get_acknowledges_cancellation(self):
        data,actions=self.setup_case("cancelled")
        self.assertEqual(actions["imk_qa_get"](request_id="old")["status"],"cancelled")
    def test_running_receipt_keeps_slot(self):
        data,actions=self.setup_case("predates-mount",True)
        self.assertEqual(actions["imk_qa_request"](stage="non-native")["code"],"request_pending")
        self.assertIsNone(data.get("qa.lifecycle.old"))
    def test_timeout_terminal(self):
        data,actions=self.setup_case(age=900001)
        self.assertTrue(actions["imk_qa_request"](stage="non-native")["ok"])
        self.assertEqual(actions["imk_qa_get"](request_id="old")["status"],"expired")
    def test_unobserved_pending_keeps_slot(self):
        data,actions=self.setup_case()
        self.assertEqual(actions["imk_qa_request"](stage="non-native")["code"],"request_pending")
if __name__=="__main__": unittest.main()
