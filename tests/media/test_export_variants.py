import sys as _sys, types as _types
from pathlib import Path as _Path
if "imk_runtime" not in _sys.modules:
    _pkg = _types.ModuleType("imk_runtime")
    _pkg.__path__ = [str(_Path(__file__).resolve().parents[2] / "backend")]
    _sys.modules["imk_runtime"] = _pkg
"""Isolated real-image A/B export regressions; no shared live data."""
import copy
import hashlib
import io
import unittest
from PIL import Image
from imk_runtime.artwork import spec
from imk_runtime.media.export_variants import collect_variant_outputs

class Data:
    def __init__(self): self.docs = {}; self.files = {}
    def get(self, key): return copy.deepcopy(self.docs.get(key))
    def get_file(self, key): return self.files.get(key)

class Core:
    @staticmethod
    def safe_id(value):
        if not isinstance(value, str) or not value: raise ValueError("Missing id.")
        return value

def fixture(active="A", key="landArt"):
    data = Data()
    states = {}
    required = spec.SPECS[key]
    for variant, color in (("A", (255, 0, 0)), ("B", (0, 0, 255))):
        image = Image.new("RGBA" if key == "logo" else "RGB",
                          (required["width"], required["height"]),
                          (*color, 128) if key == "logo" else color)
        stream = io.BytesIO()
        image.save(stream, format="PNG" if key == "logo" else "JPEG")
        raw = stream.getvalue(); sha = hashlib.sha256(raw).hexdigest()
        aid = "asset-" + variant; jid = "job-" + variant
        data.files[aid] = raw
        data.docs["asset." + aid] = dict(id=aid, status="ready", size=len(raw),
            sha256=sha, chunks=[dict(path=aid, index=0, size=len(raw), sha256=sha)])
        state = dict(srcName=variant)
        fp = spec.fingerprint(state)
        output = dict(asset_ref=aid, variant=variant, fingerprint=fp, job_id=jid,
            size=len(raw), sha256=sha, **{f:required[f] for f in ("width","height","mime")})
        state.update(render_fingerprint=fp, out={key:output})
        data.docs["artworkjob." + jid] = dict(project_id="p", variant=variant,
            status="succeeded", fingerprint=fp, outputs={key:copy.deepcopy(output)})
        states[variant] = state
    project = dict(id="p", revision=7, vCur=active, thumbs=states[active],
        variants={v:s for v,s in states.items() if v != active})
    return project, data

class VariantTests(unittest.TestCase):
    def test_ready_real_images_both_active_states(self):
        for active in ("A", "B"):
            with self.subTest(active=active):
                project,data = fixture(active); before=copy.deepcopy(project)
                result=collect_variant_outputs(project,data,Core(),keys=("landArt",))
                self.assertTrue(result["ready"]); self.assertEqual(result["count"],2)
                self.assertEqual(project,before)
                self.assertNotEqual(result["items"][0]["sha256"],result["items"][1]["sha256"])
                self.assertEqual([r["variant"] for r in result["items"]],["A","B"])
                self.assertTrue(all(r["decode_verified"] for r in result["items"]))

    def test_b_export_preserves_a_and_stored_records(self):
        project,data=fixture(); before=copy.deepcopy((project,data.docs,data.files))
        result=collect_variant_outputs(project,data,Core(),variants=("B",),keys=("landArt",))
        self.assertTrue(result["ready"]); self.assertEqual(result["active_variant"],"A")
        self.assertTrue(result["items"][0]["filename"].endswith("_B.jpg"))
        self.assertEqual((project,data.docs,data.files),before)
        result["items"][0]["asset_ref"]="altered"
        self.assertEqual((project,data.docs,data.files),before)

    def test_missing_b_never_reuses_a(self):
        project,data=fixture(); project["variants"].pop("B")
        result=collect_variant_outputs(project,data,Core(),keys=("landArt",))
        self.assertFalse(result["ready"])
        self.assertEqual([r["variant"] for r in result["items"]],["A"])
        self.assertEqual(result["missing"],[dict(variant="B",key="landArt",code="variant_output_unavailable")])

    def test_stale_cross_variant_and_corruption_keep_a_ready(self):
        for problem in ("stale","job_variant","descriptor","bytes"):
            with self.subTest(problem=problem):
                project,data=fixture(); b=project["variants"]["B"]
                if problem=="stale": b["srcName"]="changed"
                if problem=="job_variant": data.docs["artworkjob.job-B"]["variant"]="A"
                if problem=="descriptor": b["out"]["landArt"]["size"]+=1
                if problem=="bytes": data.files["asset-B"]=b"broken"
                before=copy.deepcopy(project)
                result=collect_variant_outputs(project,data,Core(),keys=("landArt",))
                self.assertFalse(result["ready"])
                self.assertEqual([r["variant"] for r in result["items"]],["A"])
                self.assertEqual(project,before)

    def test_transparent_logo_decode(self):
        project,data=fixture(key="logo")
        result=collect_variant_outputs(project,data,Core(),keys=("logo",))
        self.assertTrue(result["ready"])
        self.assertTrue(all(r["mime"]=="image/png" for r in result["items"]))

    def test_invalid_selection(self):
        project,data=fixture()
        for variants,keys in (((),("landArt",)),(("A","A"),("landArt",)),
                              (("C",),("landArt",)),(("A",),("preview",)),
                              (("A",),("landArt","landArt"))):
            with self.assertRaises(ValueError):
                collect_variant_outputs(project,data,Core(),variants=variants,keys=keys)

if __name__ == "__main__":
    unittest.main(verbosity=2)
