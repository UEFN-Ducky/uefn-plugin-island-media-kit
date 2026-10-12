import sys as _sys, types as _types
from pathlib import Path as _Path
if "imk_runtime" not in _sys.modules:
    _pkg = _types.ModuleType("imk_runtime")
    _pkg.__path__ = [str(_Path(__file__).resolve().parents[2] / "backend")]
    _sys.modules["imk_runtime"] = _pkg
"""Lossless source-stat transport regression; no host/plugin state."""
import json
import unittest

from imk_runtime import contracts


class IdentityTransportTests(unittest.TestCase):
    def test_exact_large_ids_json_roundtrip(self):
        exact = dict(size=12765124, mtime_ns=1791766534202914843,
                     device=9256038997414537017, inode=134263563891032141)
        wire = contracts.lossless_source_stat(exact)
        self.assertTrue(all(type(v) is str for v in wire.values()))
        self.assertEqual({k:int(v) for k,v in json.loads(json.dumps(wire)).items()}, exact)
        self.assertEqual(contracts.lossless_source_stat(wire), wire)

    def test_refuses_float_and_noncanonical_identity(self):
        for bad in (1.0, True, "01", "+1", "1e3", " 1", None):
            value = dict(size=1, mtime_ns=1, device=1, inode=bad)
            with self.assertRaises(ValueError):
                contracts.lossless_source_stat(value)

    def test_missing_or_extra_fields_refused(self):
        for value in ({}, dict(size=1,mtime_ns=1,device=1,inode=1,other=1)):
            with self.assertRaises(ValueError):
                contracts.lossless_source_stat(value)


if __name__ == "__main__":
    unittest.main()
