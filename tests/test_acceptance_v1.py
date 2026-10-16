"""Offline independent acceptance assertions; root invokes, never plugin registration.

Run source/contract tests with unittest. Backend scenarios require a root-supplied
adapter built from actual contract-v1 modules. Missing adapter is a failure, not
a skip or a PASS. No provider, install, network, or host tests run here.
"""
from __future__ import annotations
import hashlib
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MATRIX = ROOT / "tests" / "assets" / "qa" / "parity-matrix-v1.json"

def decoded_source(path):
    outer = Path(path).expanduser().read_text(encoding="utf-8")
    match = re.search(r'<script type="__bundler/template">([\s\S]*?)</script>', outer)
    if not match:
        raise AssertionError("Missing supplied reference template")
    return json.loads(match.group(1))

def binding_inventory(source):
    html = source[:source.index('<script type="text/x-dc"')]
    pairs = re.findall(r'(sc-camel-on-[\w-]+)="\{\{\s*([^}]+?)\s*\}\}"', html)
    return pairs, set(pairs)

class ReferenceInventory(unittest.TestCase):
    def test_actual_reference_bindings_and_outputs(self):
        matrix = json.loads(MATRIX.read_text(encoding="utf-8"))
        source = decoded_source(matrix["source"]["path"])
        self.assertEqual(len(source), 250045)
        occurrences, actual = binding_inventory(source)
        self.assertEqual(len(occurrences), 123)
        self.assertEqual(len(actual), 91)
        declared = {(r["event"], r["expression"]) for r in matrix["bindings"]}
        self.assertEqual(actual, declared, "Every actual binding pair must be tracked")
        for row in matrix["bindings"]:
            self.assertIn(row["event"], source[row["offset"]:row["offset"] + 120])
        # Derived independently from canvas calls, not a test of matrix constants alone.
        expected = {
            "landArt": (1920, 1080), "landLogo": (1920, 1080),
            "portArt": (1440, 1920), "portLogo": (1440, 1920),
            "logo": (1440, 608), "lobby": (2048, 1024)}
        self.assertEqual({r["id"]: (r["width"], r["height"]) for r in matrix["outputs"]}, expected)
        for width, height in set(expected.values()):
            self.assertRegex(source, rf"(?:mk|compose)\([^\n]*?{width},{height}")
        self.assertEqual(len(matrix["outputs"]), 6)
        self.assertIn("const M5=5*1048576", source)
        self.assertIn("10*1048576", source)

    def test_evidence_never_promoted_by_inventory(self):
        matrix = json.loads(MATRIX.read_text(encoding="utf-8"))
        for row in matrix["bindings"] + matrix["outputs"]:
            if row["status"] == "passed":
                self.assertTrue(row["evidence"], row)
        # Full binding/method inventory must survive later additions.
        self.assertEqual(len({r["name"] for r in matrix["source_methods"]}),
                         len(matrix["source_methods"]))

def assert_asset(test, manifest, chunks):
    """Verify actual transported bytes, ordered chunk metadata, and whole digest."""
    test.assertIsInstance(manifest, dict)
    test.assertGreater(manifest["size"], 0)
    test.assertEqual(len(manifest["chunks"]), len(chunks))
    for meta, data in zip(manifest["chunks"], chunks):
        test.assertIsInstance(data, bytes)
        test.assertLessEqual(len(data), 8 * 1024 * 1024)
        test.assertEqual(meta["size"], len(data))
        test.assertEqual(meta["sha256"], hashlib.sha256(data).hexdigest())
    data = b"".join(chunks)
    test.assertEqual(manifest["size"], len(data))
    test.assertEqual(manifest["sha256"], hashlib.sha256(data).hexdigest())
    return data

class BackendAcceptance:
    """Adapter methods below are QA-only seams, NOT invented public imk APIs.

    Root constructs adapter from actual modules: seed(sequence)->handle,
    operate(handle, operation, payload)->dict; read(handle)->sequence,
    checks(handle)->{automatic_ok,ready,manual}; storage_roundtrip(bytes)->(manifest,chunks);
    corrupt_chunk(manifest,index,bytes)->dict; registry()->mapping;
    invalidation_case()->{ready_before,ready_after}; access_case()->{before,after,result};
    provenance_case()->{ready,reason}; safe_defaults()->list of result dicts.
    operate maps semantic operation to real registered API; fixture isolation is mandatory.
    """
    def __init__(self, adapter):
        if adapter is None:
            raise AssertionError("Root must supply real backend adapter")
        self.a = adapter
        self.t = unittest.TestCase()

    def run(self):
        results = []
        for name in ("speed_and_split", "locked_mutations", "asset_integrity",
                     "manual_and_boundaries", "registry_parity", "stale_access_provenance"):
            getattr(self, name)()
            results.append({"case": name, "status": "passed"})
        return results

    def speed_and_split(self):
        seq = {"clips": [{"id": "c1", "mediaId": "m1", "track": "V1",
                          "start": 2, "in": 4, "out": 12, "speed": 2}],
               "lanes": [{"id": "V1", "main": True, "lock": False}]}
        h = self.a.seed(seq)
        result = self.a.operate(h, "split", {"clip_ids": ["c1"], "time": 4})
        self.t.assertTrue(result["ok"], result)
        clips = sorted(self.a.read(h)["clips"], key=lambda c: c["start"])
        self.t.assertEqual(len(clips), 2)
        self.t.assertEqual([(c["start"], c["in"], c["out"]) for c in clips],
                           [(2, 4, 8), (4, 8, 12)])
        self.t.assertEqual(sum((c["out"]-c["in"])/c["speed"] for c in clips), 4)
        for time in (2, 2.03, 5.97, 6):
            h = self.a.seed(seq)
            before = self.a.read(h)
            self.a.operate(h, "split", {"clip_ids": ["c1"], "time": time})
            self.t.assertEqual(self.a.read(h), before, ("edge split", time))

    def locked_mutations(self):
        seq = {"clips": [{"id": "locked", "mediaId": "m1", "track": "V1",
                          "start": 0, "in": 0, "out": 20, "speed": 1}],
               "lanes": [{"id": "V1", "main": True, "lock": True}]}
        for operation, payload in (
            ("move", {"clip_ids": ["locked"], "delta": 3}),
            ("trim", {"clip_id": "locked", "side": "right", "time": 10}),
            ("split", {"clip_ids": ["locked"], "time": 10}),
            ("delete", {"clip_ids": ["locked"], "ripple": True}),
            ("duplicate", {"clip_ids": ["locked"]}),
            ("set_clip", {"clip_id": "locked", "patch": {"speed": 2}})):
            h = self.a.seed(seq)
            before = self.a.read(h)
            self.a.operate(h, operation, payload)
            self.t.assertEqual(self.a.read(h), before, operation)

    def asset_integrity(self):
        # Incompressible enough that a test cannot substitute empty/repeated chunks.
        data = b"".join(hashlib.sha256(str(i).encode()).digest() for i in range(270000))
        manifest, chunks = self.a.storage_roundtrip(data)
        self.t.assertEqual(assert_asset(self.t, manifest, chunks), data)
        altered = bytes([chunks[0][0] ^ 1]) + chunks[0][1:]
        bad = self.a.corrupt_chunk(manifest, 0, altered)
        self.t.assertFalse(bad["ok"], "Corrupt chunk cannot be accepted")

    def manual_and_boundaries(self):
        for duration, expected in ((14.999, False), (15, True), (30, True), (30.001, False)):
            h = self.a.gameplay_fixture(duration=duration, source_aspect=16/9,
                                         capture_in=0, attestations=False)
            before = self.a.checks(h)
            self.t.assertFalse(before["ready"], "No automatic manual attestations")
            self.t.assertFalse(any(before["manual"].values()))
            self.a.attest_all(h)
            self.t.assertEqual(self.a.checks(h)["ready"], expected, duration)
        for capture_in, expected in ((.999, True), (1, False)):
            h = self.a.gameplay_fixture(duration=20, source_aspect=16/9,
                                         capture_in=capture_in, attestations=True)
            self.t.assertEqual(self.a.checks(h)["ready"], expected)
        # Provenance and muted/hidden/range handling have dedicated adapter scenarios.
        for error, expected in ((.019, True), (.021, False)):
            h = self.a.gameplay_fixture(duration=20, source_aspect=16/9 + error,
                                         capture_in=0, attestations=True)
            self.t.assertEqual(self.a.checks(h)["ready"], expected)

    def registry_parity(self):
        rows = self.a.registry()
        self.t.assertTrue(rows, "Empty scaffold registry is not acceptance")
        for name, row in rows.items():
            self.t.assertTrue(name.startswith("imk_"), name)
            for channel in ("rpc", "tool", "node"):
                self.t.assertTrue(callable(row[channel]), (name, channel))
            self.t.assertTrue(row["template"], name)
            self.t.assertFalse(row["listener"], name)
            payload = row["safe_sample"]
            values = [row[channel](**payload) for channel in ("rpc", "tool")]
            values.append(row["node"]({"inputs": payload, "config": {}}))
            for value in values:
                self.t.assertIsInstance(value, dict)
            self.t.assertEqual(values[0], values[1])
            self.t.assertEqual(values[0], values[2])

    def stale_access_provenance(self):
        stale = self.a.invalidation_case()
        self.t.assertTrue(stale["ready_before"])
        self.t.assertFalse(stale["ready_after"], "Edits invalidate export readiness")
        access = self.a.access_case()
        self.t.assertFalse(access["result"]["ok"])
        self.t.assertEqual(access["before"], access["after"])
        provenance = self.a.provenance_case()
        self.t.assertFalse(provenance["ready"])
        self.t.assertTrue(provenance["reason"])
        for result in self.a.safe_defaults():
            self.t.assertIsInstance(result, dict)
            self.t.assertFalse(result.get("spent", False))
            self.t.assertFalse(result.get("external_effect", False))

if __name__ == "__main__":
    unittest.main()
