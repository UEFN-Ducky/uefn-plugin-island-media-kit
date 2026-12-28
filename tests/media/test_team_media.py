import sys as _sys, types as _types
from pathlib import Path as _Path
if "imk_runtime" not in _sys.modules:
    _pkg = _types.ModuleType("imk_runtime")
    _pkg.__path__ = [str(_Path(__file__).resolve().parents[2] / "backend")]
    _sys.modules["imk_runtime"] = _pkg
"""Linked media on a team copy: a teammate's PC rebuilds the original and proxy from the
team's chunks, checked against the asset's hash; the linker's own file is used as before."""
import copy
import hashlib
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from imk_runtime.media import linked, read_chunk_bytes


class Data:
    """api.data on a teammate's PC: no private link record, the team's chunk files."""
    def __init__(self):
        self.docs, self.files = {}, {}
    def get(self, key, default=None, sensitive=False):
        return copy.deepcopy(self.docs.get(key, default))
    def put(self, key, value, sensitive=False):
        self.docs[key] = copy.deepcopy(value)
    def get_file(self, path):
        return self.files.get(path)
    def put_file(self, path, raw):
        self.files[path] = raw
    def scope(self):
        return dict(kind="shared", spaceId="team", readOnly=False)


class TeamMediaTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        def local_dir(name):
            (root / name).mkdir(exist_ok=True)
            return str(root / name)
        linked._LOCAL_DIR[0] = local_dir
        self.addCleanup(lambda: linked._LOCAL_DIR.__setitem__(0, None))
        self.addCleanup(self.rebuilt)  # before the folder goes: the rebuild may still write in it
        self.data = Data()
        self.parts = [b"a" * linked.CHUNK, b"tail bytes"]
        whole = b"".join(self.parts)
        rows = []
        for i, raw in enumerate(self.parts):
            digest = hashlib.sha256(raw).hexdigest()
            path = "original/asset1/%d-%s.bin" % (i, digest)
            self.data.files[path] = raw
            rows.append(dict(index=i, path=path, size=len(raw), sha256=digest))
        self.asset = dict(id="asset1", name="clip.mp4", storage="linked", linked_source_id="asset1", status="ready",
                          size=len(whole), sha256=hashlib.sha256(whole).hexdigest(), team_chunks=rows,
                          source_stat=dict(size=len(whole), mtime_ns=1, device=2, inode=3))
        self.whole = whole

    def rebuilt(self):
        """Wait for the rebuild in the background."""
        end = time.monotonic() + 60
        while linked._ASSEMBLING:
            self.assertLess(time.monotonic(), end, "the original is still being rebuilt")
            time.sleep(.02)

    def test_a_teammate_rebuilds_the_original_once_and_reads_it_like_the_linker(self):
        with self.assertRaisesRegex(ValueError, "on its way"):
            linked.resolve_linked_source(self.data, self.asset)  # rebuilt in the background
        self.rebuilt()
        path = linked.resolve_linked_source(self.data, self.asset)
        self.assertEqual(path.read_bytes(), self.whole)
        self.assertEqual(path.suffix, ".mp4")
        adapter, manifest = linked.linked_input(self.data, self.asset)
        self.assertEqual([r["path"] for r in manifest["chunks"]], ["linked/0", "linked/1"])
        self.assertEqual(adapter.get_file("linked/1"), b"tail bytes")

    def test_a_corrupt_or_missing_chunk_is_never_used(self):
        self.data.files[self.asset["team_chunks"][1]["path"]] = b"tail bytez"
        with self.assertRaisesRegex(ValueError, "on its way"):
            linked.resolve_linked_source(self.data, self.asset, wait=True)
        del self.data.files[self.asset["team_chunks"][1]["path"]]
        with self.assertRaisesRegex(ValueError, "on its way"):
            linked.resolve_linked_source(self.data, self.asset, wait=True)
        folder = Path(linked._LOCAL_DIR[0]("team-originals"))
        self.assertEqual([p.name for p in folder.iterdir()], [])  # no half file left behind

    def test_not_shared_with_the_team_says_so(self):
        asset = dict(self.asset, team_chunks=[])
        with self.assertRaisesRegex(ValueError, "link identity is unavailable"):
            linked.resolve_linked_source(self.data, asset, wait=True)

    def test_the_original_media_url_waits_quietly_while_the_original_comes(self):
        api = SimpleNamespace(data=self.data, media_url=lambda path: "http://media/" + Path(path).name)
        got = linked.original_media_url(api, self.asset)
        self.assertEqual(got["code"], "original_pending")
        linked.resolve_linked_source(self.data, self.asset, wait=True)
        got = linked.original_media_url(api, self.asset)
        self.assertTrue(got["ok"] and got["url"].endswith("asset1.mp4"), got)

    def test_a_proxy_row_whose_local_file_is_on_another_pc_reads_the_teams_chunk(self):
        row = dict(index=0, path="media/p/0-x.bin", size=4, sha256="x", local_path="C:/not/on/this/pc.mp4", offset=0)
        self.data.files["media/p/0-x.bin"] = b"prox"
        self.assertEqual(read_chunk_bytes(self.data, row), b"prox")


if __name__ == "__main__":
    unittest.main()
