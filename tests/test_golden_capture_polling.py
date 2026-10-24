"""Golden polling recovery: expired admission cannot obstruct a fresh capture."""
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parent / "automation"))
from test_qa_admission import Data  # noqa: E402  (also sets up the imk_runtime package)
from imk_runtime.automation.golden import build  # noqa: E402


class GoldenPollingRecoveryTests(unittest.TestCase):
    def test_expired_claim_then_fresh_capture(self):
        data = Data()
        rpc = {}
        api = SimpleNamespace(
            data=data,
            register_panel_rpc=lambda name, fn: rpc.update({name: fn}),
            changeset=SimpleNamespace(record=lambda **kwargs: None),
        )
        actions = build(api, SimpleNamespace())
        old = dict(id="old", time=int(time.time() * 1000) - 120001,
                   project_id="fixture", sequence_id="sequence", action="frames",
                   times=[1.5], width=1280, height=720)
        data.put("qa.golden.request", old)
        data.put("qa.golden.request.old", old)
        self.assertEqual(rpc["imk_golden_claim"]("old", "panel")["code"], "expired")
        expired = actions["imk_golden_get"]("old")
        self.assertEqual(expired["status"], "expired")
        self.assertTrue(expired["terminal"])
        self.assertEqual(expired["lifecycle"]["code"], "admission_timeout")
        self.assertIsNone(expired["item"])
        self.assertEqual(data.get("qa.golden.request.old"), old)

        fresh = actions["imk_golden_request"](
            project_id="fixture", sequence_id="sequence",
            times=[1.5], width=1280, height=720)
        self.assertTrue(fresh["ok"])
        ident = fresh["request_id"]
        self.assertNotEqual(ident, "old")
        self.assertTrue(rpc["imk_golden_claim"](ident, "panel")["claimed"])
        self.assertFalse(rpc["imk_golden_claim"](ident, "other-panel")["claimed"])
        result = dict(ok=True, request_id=ident, panel_instance="panel", frames=[])
        data.put("qa.golden.result." + ident, result)
        finished = rpc["imk_golden_finish"](ident, "panel", "completed")
        self.assertTrue(finished["item"]["terminal"])
        readback = actions["imk_golden_get"](ident)
        self.assertEqual(readback["status"], "completed")
        self.assertEqual(readback["item"], result)
        self.assertEqual(actions["imk_golden_get"]("old"), expired)


if __name__ == "__main__":
    unittest.main()
