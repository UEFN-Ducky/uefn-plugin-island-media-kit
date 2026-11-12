import sys as _sys, types as _types
from pathlib import Path as _Path
if "imk_runtime" not in _sys.modules:
    _pkg = _types.ModuleType("imk_runtime")
    _pkg.__path__ = [str(_Path(__file__).resolve().parents[2] / "backend")]
    _sys.modules["imk_runtime"] = _pkg
"""Asset undo records stay on each PC, and only the newest 100 are kept."""
import copy
import json
import unittest

from imk_runtime.media import undo_log

ROOT = _Path(__file__).resolve().parents[2]


class Data:
    def __init__(self):
        self.docs = {}
        self.deleted = []

    def get(self, key, **kw): return copy.deepcopy(self.docs.get(key))
    def put(self, key, value, **kw): self.docs[key] = copy.deepcopy(value)
    def keys(self, prefix=""): return sorted(k for k in self.docs if k.startswith(prefix))

    def delete(self, key):
        self.deleted.append(key)
        self.docs.pop(key, None)


class UndoLog(unittest.TestCase):
    def test_150_records_leave_the_newest_100(self):
        data = Data()
        made = [undo_log.put(data, "a%d" % n, {"n": n}) for n in range(150)]
        kept = data.keys(undo_log.PREFIX)
        self.assertEqual(len(kept), 100)
        self.assertEqual(kept, [undo_log.PREFIX + i for i in sorted(made)[-100:]])
        self.assertEqual({data.get(k)["before"]["n"] for k in kept}, set(range(50, 150)), "the newest ones")
        self.assertEqual(data.get(undo_log.PREFIX + made[-1]), {"asset_id": "a149", "before": {"n": 149}})

    def test_records_from_before_go_first_whatever_their_ids(self):
        data = Data()
        # Ids made before records were ordered: plain uuid hex, any first digit.
        old = ["%x%s" % (n % 16, "ab12" * 7 + "%03d" % n) for n in range(120)]
        for i in old:
            data.put(undo_log.PREFIX + i, {"asset_id": "x", "before": None})
        new = [undo_log.put(data, "a", {"n": n}) for n in range(30)]
        kept = data.keys(undo_log.PREFIX)
        self.assertEqual(len(kept), 100)
        self.assertTrue(all(undo_log.PREFIX + i in kept for i in new), "a new record never goes before an old one")
        self.assertEqual(sum(1 for k in kept if k[len(undo_log.PREFIX):] in old), 70)

    def test_a_pc_with_thousands_is_trimmed_a_step_a_write(self):
        data = Data()
        for n in range(1300):
            data.put(undo_log.PREFIX + "%032x" % n, {"asset_id": "x", "before": None})
        undo_log.put(data, "a", None)
        self.assertEqual(len(data.deleted), undo_log.TRIM_STEP, "one write never deletes thousands")
        undo_log.put(data, "a", None)
        undo_log.put(data, "a", None)
        self.assertEqual(len(data.keys(undo_log.PREFIX)), 100)

    def test_an_id_is_one_the_plugin_takes_and_sorts_by_time(self):
        first, second = undo_log.new_id(), undo_log.new_id()
        self.assertRegex(first, r"^u[0-9a-f]{31}$")
        self.assertLessEqual(first[:13], second[:13])
        self.assertGreater(first, "f" * 32, "after every id made before")

    def test_a_store_that_cannot_list_loses_nothing(self):
        class Broken(Data):
            def keys(self, prefix=""): raise RuntimeError("read-only")
        data = Broken()
        undo_id = undo_log.put(data, "a", {"n": 1})
        self.assertEqual(data.get(undo_log.PREFIX + undo_id)["before"], {"n": 1})

    def test_the_manifest_keeps_undo_history_on_each_pc(self):
        manifest = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
        self.assertTrue({"assetundo.", "jobundo.", "export.", "qa."} <= set(manifest["data_local"]))
        self.assertNotIn("assetundo.", manifest["data_locks"], "a key that never reaches the team needs no lock rule")


if __name__ == "__main__":
    unittest.main()
