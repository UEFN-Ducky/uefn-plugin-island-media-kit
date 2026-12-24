"""Every byte a panel moves fits Ducky's launcher limit: one message is at most 1 MiB."""
import base64
import copy
import hashlib
import importlib
import json
from pathlib import Path
import sys
import types
import unittest

pkg = types.ModuleType("limit_checks")
pkg.__path__ = [str(Path(__file__).resolve().parents[2] / "backend")]
sys.modules["limit_checks"] = pkg
contracts = importlib.import_module("limit_checks.contracts")
media = importlib.import_module("limit_checks.media")

PART = 524288
LIMIT = 1048576
SIGNATURE = b"\x89PNG\r\n\x1a\n"


class Data:
    def __init__(self):
        self.docs, self.files = {}, {}
    def scope(self): return dict(kind="local", readOnly=False)
    def get(self, key, **kw): return copy.deepcopy(self.docs.get(key))
    def put(self, key, value, **kw): self.docs[key] = copy.deepcopy(value)
    def items(self, prefix=""): return {k: copy.deepcopy(v) for k, v in self.docs.items() if k.startswith(prefix)}
    def delete(self, key): self.docs.pop(key, None)
    def put_file(self, path, raw): self.files[path] = bytes(raw)
    def get_file(self, path): return self.files.get(path)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class PanelMessageLimit(unittest.TestCase):
    def setUp(self):
        self.data = Data()
        api = types.SimpleNamespace(data=self.data, plugin_id="fixture", changeset=types.SimpleNamespace(record=lambda **kw: None))
        core = contracts.Core(api)
        self.pid = contracts.build(api, core)["imk_project_create"]("Limit")["item"]["id"]
        self.actions = media.build(api, core)

    def store(self, raw, chunk_bytes=PART):
        begun = self.actions["imk_asset_begin"](self.pid, "big.png", "image/png", len(raw), sha(raw), chunk_bytes)
        self.assertTrue(begun["ok"], begun)
        item = begun["item"]
        for index in range(item["chunk_count"]):
            part = raw[index * chunk_bytes:(index + 1) * chunk_bytes]
            put = self.actions["imk_asset_putchunk"](item["id"], index, base64.b64encode(part).decode(), sha(part))
            self.assertTrue(put["ok"], put)
            if chunk_bytes == PART:
                self.assertLess(len(json.dumps(dict(args=[item["id"], index, base64.b64encode(part).decode(), sha(part)]))), LIMIT)
        self.assertTrue(self.actions["imk_asset_commit"](item["id"])["ok"])
        return item["id"]

    def test_uploads_and_slices_round_trip_under_the_limit(self):
        raw = SIGNATURE + bytes(1500000)
        aid = self.store(raw)
        back = bytearray()
        for index in range(self.actions["imk_asset_get"](aid)["item"]["chunk_count"]):
            offset, end = 0, 1
            while offset < end:
                reply = self.actions["imk_asset_get"](aid, index, offset, PART)
                self.assertLess(len(json.dumps(reply)), LIMIT)
                part = base64.b64decode(reply["b64"])
                self.assertEqual((len(part), sha(part)), (reply["size"], reply["sha256"]))
                back += part
                offset, end = offset + len(part), reply["chunk_size"]
        self.assertEqual(bytes(back), raw)

    def test_an_old_8mib_chunk_still_reads_in_slices(self):
        raw = SIGNATURE + bytes(3000000)
        aid = self.store(raw, chunk_bytes=0 or media.CHUNK_BYTES)
        reply = self.actions["imk_asset_get"](aid, 0, PART, PART)
        self.assertLess(len(json.dumps(reply)), LIMIT)
        self.assertEqual(base64.b64decode(reply["b64"]), raw[PART:2 * PART])

    def test_a_small_bundle_budget_never_sends_a_bigger_image(self):
        big = self.store(SIGNATURE + bytes(900000))
        small = self.store(SIGNATURE + bytes(1000))
        reply = self.actions["imk_asset_bundle"]([big, small], PART)
        self.assertEqual([row["id"] for row in reply["items"]], [small])
        self.assertEqual(reply["skipped"], [big])
        self.assertLess(len(json.dumps(reply)), LIMIT)

    def test_a_missing_or_damaged_file_never_costs_the_bundle_its_other_images(self):
        kept, missing, damaged = (self.store(SIGNATURE + bytes([n]) * 100) for n in (1, 2, 3))
        paths = [self.data.docs["asset." + aid]["chunks"][0]["path"] for aid in (missing, damaged)]
        del self.data.files[paths[0]]
        self.data.files[paths[1]] = b"x" * 108
        reply = self.actions["imk_asset_bundle"]([missing, damaged, kept], PART)
        self.assertTrue(reply["ok"], reply)
        self.assertEqual([row["id"] for row in reply["items"]], [kept])
        self.assertEqual(reply["skipped"], [missing, damaged])
        self.assertEqual(self.actions["imk_asset_get"](missing, 0)["code"], "invalid_or_unavailable")


if __name__ == "__main__":
    unittest.main()
