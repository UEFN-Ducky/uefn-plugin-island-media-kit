"""Delivery kinds render at 1080 lines; the review copy keeps the 720 base; text metrics scale with it."""
import importlib, sys, types, unittest
from pathlib import Path
pkg = types.ModuleType("size_checks"); pkg.__path__ = [str(Path(__file__).resolve().parents[2] / "backend")]
sys.modules["size_checks"] = pkg
spec = importlib.import_module("size_checks.render.spec")
text = importlib.import_module("size_checks.edit.export_text")

def project(aspect="16:9"):
    media = dict(id="m", kind="video", w=1920, h=1080, asset_ref="a", fps="60", duration=30, source_kind="linked",
        ingest_status="ready", metadata_verified=True, linked_source_id="a", source_stat={"size": "1"}, sha256="f" * 64, proxy_asset_ref="p")
    seq = dict(id="s", aspect=aspect, clips=[dict(id="c", mediaId="m", track="V1", start=0, **{"in": 0, "out": 20})], lanes=[dict(id="V1", main=True)])
    return dict(id="p", revision=1, video=dict(seqs=[seq], media=[media], seqCur="s"))

class DeliverySize(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual((spec.make_request(project(), "s", "prores")["output"]["width"], spec.make_request(project(), "s", "prores")["output"]["height"]), (1920, 1080))
        self.assertEqual((spec.make_request(project(), "s", "mp4")["output"]["width"], spec.make_request(project(), "s", "mp4")["output"]["height"]), (1920, 1080))
        self.assertEqual((spec.make_request(project(), "s", "webm")["output"]["width"], spec.make_request(project(), "s", "webm")["output"]["height"]), (1280, 720))
        self.assertEqual((spec.make_request(project("9:16"), "s", "mp4")["output"]["width"], spec.make_request(project("9:16"), "s", "mp4")["output"]["height"]), (1080, 1920))

    def test_text_metrics_scale_with_output(self):
        clip = dict(id="t", text="HI", size=56, align="center")
        context = dict(text_metrics=[dict(clip_id="t", lines=[dict(width=100, actualBoundingBoxLeft=50, actualBoundingBoxRight=50, actualBoundingBoxAscent=20, actualBoundingBoxDescent=5)])])
        small = text.layout(clip, context, 1280, 720)
        large = text.layout(clip, context, 1920, 1080)
        self.assertEqual(small["lines"][0]["width"], 100)
        self.assertEqual(large["lines"][0]["width"], 150)
        self.assertAlmostEqual(large["size"], small["size"] * 1.5)

if __name__ == "__main__":
    unittest.main()
