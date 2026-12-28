import sys as _sys, types as _types
from pathlib import Path as _Path
if "imk_runtime" not in _sys.modules:
    _pkg = _types.ModuleType("imk_runtime")
    _pkg.__path__ = [str(_Path(__file__).resolve().parents[2] / "backend")]
    _sys.modules["imk_runtime"] = _pkg
"""Isolated workflow export results and failure boundary regression tests."""
import unittest
import json
from pathlib import Path
from imk_runtime.automation.export import build
from imk_runtime.automation import _node_handler
from imk_runtime.render.spec import digest


class WorkflowExportTests(unittest.TestCase):
    def actions(self, status="succeeded", checksum="a"):
        request = {"source": {"project_id": "p", "sequence_id": "s", "revision": 1}}
        request["sha256"] = digest(request)
        job = dict(id="j", project_id="p", sequence_id="s", source_revision=1,
                   request=request, status=status,
                   outputs=[dict(asset_ref="a", sha256="a")])
        return {
            "imk_render_get": lambda job_id="": dict(ok=True, item=job),
            "imk_asset_get": lambda asset_id="": dict(ok=True, item=dict(
                id="a", name="result.webm", mime="video/webm", size=20, sha256=checksum)),
        }

    def test_completed_export_returns_verified_files(self):
        action = build(None, None, self.actions())["imk_export_sequence"]
        result = action(project_id="p", sequence_id="s", job_id="j")
        self.assertTrue(result["ok"])
        self.assertEqual(result["files"][0]["name"], "result.webm")
        self.assertEqual(result["files"][0]["download_tool"], "imk_asset_get")

    def test_a_chosen_rate_and_bitrate_reach_the_render(self):
        seen = []

        def create(project_id="", sequence_id="", kind="webm", expected_revision=None, origin_id="", render_context=None, resolution=0, fps=0, video_bitrate=0):
            seen.append((fps, video_bitrate))
            return dict(ok=False, code="stop")
        action = build(None, None, dict(self.actions(), imk_render_create=create))["imk_export_sequence"]
        for more in ({}, dict(fps=24, video_bitrate=8000000)):
            self.assertEqual(action(project_id="p", sequence_id="s", kind="mp4", expected_revision=1, **more)["code"], "stop")
        self.assertEqual(seen, [(0, 0), (24, 8000000)])

    def test_node_propagates_completed_files_and_typed_target(self):
        action = build(None, None, self.actions())["imk_export_sequence"]
        node = _node_handler(action)
        result = node({"inputs": {"arguments": {"job_id": "j", "project_id": "wrong"},
                                  "project_id": "p"}})
        self.assertTrue(result["ok"])
        self.assertEqual(result["files"], result["result"]["files"])
        self.assertEqual(result["files"][0]["asset_ref"], "a")
        self.assertEqual(result["result"]["job_id"], "j")
        rejected = node({"inputs": {"arguments": {"job_id": "j"},
                                    "project_id": "wrong"}})
        self.assertEqual(rejected["code"], "job_target_mismatch")

    def test_pending_node_never_returns_artifact_files(self):
        action = build(None, None, self.actions(status="running"))["imk_export_sequence"]
        result = _node_handler(action)({"config": {"arguments": {"job_id": "j"}}})
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "running")
        self.assertEqual(result["files"], [])
        self.assertEqual(result["result"]["files"], [])
        self.assertEqual(result["resume_tool"], "imk_export_sequence")

    def test_empty_template_arguments_never_invoke_domain(self):
        calls = []
        def forbidden(**params):
            calls.append(params)
            raise AssertionError("Empty template invoked a domain action")
        actions = dict(imk_render_create=forbidden, imk_render_get=forbidden)
        action = build(None, None, actions)["imk_export_sequence"]
        result = _node_handler(action)({"inputs": {"arguments": {}}})
        self.assertEqual(result["code"], "missing_arguments")
        self.assertEqual(calls, [])

    def test_bundled_template_wires_explicit_arguments_and_file_outputs(self):
        root = Path(__file__).resolve().parents[2]
        fragment = json.loads((root / "tests/assets/automation/export-sequence-contributions.json").read_text(encoding="utf-8"))
        node = next(n for n in fragment["nodes"] if n["id"] == "island-media-kit.imk_export_sequence")
        self.assertEqual({p["id"] for p in node["inputs"]},
                         {"arguments", "project_id", "sequence_id", "kind", "expected_revision",
                          "render_context", "job_id", "wait_seconds"})
        self.assertEqual({p["id"] for p in node["outputs"]}, {"result", "text", "files"})
        template = next(t for t in fragment["templates"] if t["id"] == "island-media-kit-imk_export_sequence")
        graph = template["graph"]
        action = next(n for n in graph["nodes"] if n["type"] == node["id"])
        source = next(n for n in graph["nodes"] if n["type"] == "input.json")
        value = source["config"]["value"]
        arguments = json.loads(value) if isinstance(value, str) else value
        action_fn = build(None, None, {})["imk_export_sequence"]
        self.assertEqual(_node_handler(action_fn)({"inputs": {"arguments": arguments}})["code"],
                         "missing_arguments")
        self.assertTrue(any(e["source"] == source["id"] and e["target"] == action["id"]
                            and e["kind"] == "data" and e["source_pin"] == "value"
                            and e["target_pin"] == "arguments" for e in graph["edges"]))

    def test_corrupt_artifact_returns_no_files(self):
        action = build(None, None, self.actions(checksum="changed"))["imk_export_sequence"]
        result = action(job_id="j")
        self.assertEqual(result["code"], "artifact_mismatch")
        self.assertEqual(result["files"], [])

    def test_resume_cannot_change_saved_target(self):
        action = build(None, None, self.actions())["imk_export_sequence"]
        self.assertEqual(action(project_id="other", job_id="j")["code"],
                         "job_target_mismatch")

    def test_invalid_wait_and_missing_revision_fail_before_create(self):
        action = build(None, None, {})["imk_export_sequence"]
        for wait in (True, -1, 3601, "1.5"):
            self.assertEqual(action(wait_seconds=wait)["code"], "invalid_arguments")
        self.assertEqual(action()["code"], "missing_arguments")


if __name__ == "__main__":
    unittest.main()
