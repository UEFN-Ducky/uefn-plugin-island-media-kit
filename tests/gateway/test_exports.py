import sys as _sys, types as _types
from pathlib import Path as _Path
if "imk_runtime" not in _sys.modules:
    _pkg = _types.ModuleType("imk_runtime")
    _pkg.__path__ = [str(_Path(__file__).resolve().parents[2] / "backend")]
    _sys.modules["imk_runtime"] = _pkg
"""Regression checks for the shared export boundary; isolated storage only."""
import copy
import unittest
from imk_runtime import contracts, edit, media, render
from imk_runtime.contracts.export_acceptance import run
from imk_runtime.gateway.exports import wrap_export_actions
from imk_runtime.render.spec import digest


class ExportBoundaryTests(unittest.TestCase):
    def test_real_job_lifecycle_across_adapters(self):
        self.assertTrue(run(contracts, edit, media, render)["ok"])

    def test_rejected_context_never_calls_domain(self):
        calls = []
        def create(project_id="", sequence_id="", kind="webm",
                   expected_revision=None, origin_id="", render_context=None):
            calls.append(render_context)
            return {"ok": True}
        action = wrap_export_actions({"imk_render_create": create})["imk_render_create"]
        for context in ('{"bad": NaN}', "[]", {"bad": float("inf")},
                        {"large": "x" * 65536}):
            with self.subTest(context_type=type(context).__name__):
                self.assertFalse(action(render_context=context)["ok"])
        self.assertFalse(action(unexpected=True)["ok"])
        self.assertEqual(calls, [])

    def test_snapshot_integrity_and_detachment(self):
        request = {"source": {"project_id": "p", "sequence_id": "s", "revision": 3}}
        request["sha256"] = digest(request)
        persisted = {"ok": True, "item": {"project_id": "p", "sequence_id": "s",
                     "source_revision": 3, "request": request}}
        def get(job_id=""):
            return persisted
        action = wrap_export_actions({"imk_render_get": get})["imk_render_get"]
        observed = action(job_id="j")
        self.assertTrue(observed["ok"])
        observed["item"]["request"]["source"]["revision"] = 4
        self.assertEqual(persisted["item"]["source_revision"], 3)
        self.assertEqual(persisted["item"]["request"]["source"]["revision"], 3)
        persisted["item"]["source_revision"] = 4
        self.assertEqual(action(job_id="j")["code"], "snapshot_mismatch")
        persisted["item"]["source_revision"] = 3
        request["source"]["revision"] = 4
        self.assertEqual(action(job_id="j")["code"], "snapshot_mismatch")

    def test_context_is_copied_before_domain_mutation(self):
        value = {"colors": {"bg": [1, 2, 3, 1]}}
        before = copy.deepcopy(value)
        def config(project_id="", sequence_id="", kind="webm", render_context=None):
            render_context["colors"]["bg"][0] = 255
            return {"ok": True}
        action = wrap_export_actions({"imk_render_config": config})["imk_render_config"]
        self.assertTrue(action(render_context=value)["ok"])
        self.assertEqual(value, before)


if __name__ == "__main__":
    unittest.main()
