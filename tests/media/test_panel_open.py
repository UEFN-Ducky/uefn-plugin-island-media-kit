"""imk_project_open: one call, a checked plain copy per stored file, and clear answers for what is not here."""
import hashlib
import sys as _sys
import tempfile
import types as _types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

if "imk_runtime" not in _sys.modules:
    _pkg = _types.ModuleType("imk_runtime")
    _pkg.__path__ = [str(Path(__file__).resolve().parents[2] / "backend")]
    _sys.modules["imk_runtime"] = _pkg
from imk_runtime.media import panel_open


class Data:
    def __init__(self):
        self.docs, self.files, self.reads = {}, {}, []

    def scope(self):
        return dict(kind="personal")

    def get(self, key, **_):
        return self.docs.get(key)

    def get_file(self, path):
        self.reads.append(path)
        return self.files.get(path)


class PanelOpen(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        budget = mock.patch.object(panel_open, "BUDGET", 60)  # a busy PC must not turn "right away" into "later"
        budget.start()
        self.addCleanup(budget.stop)
        self.data = Data()
        self.asked = []

        def local_dir(name):
            path = Path(self.tmp.name) / name
            path.mkdir(exist_ok=True)
            return str(path)
        project = dict(id="p", revision=3, thumbs=dict(src=dict(asset_ref="art"), variants=dict(B=dict(src=dict(asset_ref="artb")))),
                       video=dict(media=[dict(id="v", kind="video", source_kind="linked", asset_ref="orig", ingest_job_id="j", frame_refs=["f0", "f1"], wave_ref="w"),
                                         dict(id="i", kind="image", asset_ref="pic"), dict(id="g", kind="image", asset_ref="gone")]))
        self.core = SimpleNamespace(safe_id=str, get_project=lambda pid: project if pid == "p" else None,
                                    ingest_state=lambda job, wait: self.asked.append((job, wait)) or dict(ok=True, item=dict(id=job)))
        for aid in ("art", "artb", "f0", "f1", "w", "pic"):
            self.store(aid, aid.encode() * 50)
        self.store("gone", b"x" * 40)
        self.data.files.pop("gone.0")
        api = SimpleNamespace(data=self.data, local_dir=local_dir, media_url=lambda path: "http://here/" + Path(path).name)
        self.open = panel_open.build(api, self.core, {})

    def store(self, aid, raw):
        cut = len(raw) // 2
        rows = []
        for i, part in enumerate((raw[:cut], raw[cut:])):
            self.data.files["%s.%d" % (aid, i)] = part
            rows.append(dict(index=i, path="%s.%d" % (aid, i), size=len(part), sha256=hashlib.sha256(part).hexdigest()))
        self.data.docs["asset." + aid] = dict(id=aid, status="ready", mime="image/png", size=len(raw), sha256=hashlib.sha256(raw).hexdigest(), chunks=rows)

    def test_one_call_brings_links_and_videos(self):
        out = self.open["imk_project_open"]("p")
        self.assertTrue(out["ok"], out)
        self.assertEqual(set(out["links"]), {"art", "artb", "f0", "f1", "w", "pic"})
        self.assertEqual(out["missing"], ["gone"])
        self.assertEqual(self.asked, [("j", False)], "opening never waits for a video to be rebuilt")
        self.assertEqual(set(out["ingest"]), {"j"})
        kept = {p.name for p in (Path(self.tmp.name) / "stored").iterdir()}
        self.assertIn(self.data.docs["asset.art"]["sha256"] + ".png", kept)
        self.assertFalse([name for name in kept if "part" in name], "no half-written files stay")

    def test_a_second_open_reads_no_stored_bytes(self):
        self.open["imk_project_open"]("p")
        self.data.reads.clear()
        self.open["imk_project_open"]("p")
        self.assertEqual([r for r in self.data.reads if not r.startswith("gone")], [])

    def test_damaged_bytes_never_become_a_link(self):
        self.data.files["pic.1"] = b"!" * len(self.data.files["pic.1"])
        out = self.open["imk_project_open"]("p")
        self.assertIn("pic", out["missing"])
        self.assertNotIn("pic", out["links"])

    def test_unknown_project_and_bad_input(self):
        self.assertEqual(self.open["imk_project_open"]("nope")["code"], "not_found")
        self.assertFalse(self.open["imk_asset_links"]("art")["ok"])
        self.assertEqual(set(self.open["imk_asset_links"](["art"])["links"]), {"art"})


if __name__ == "__main__":
    unittest.main()
