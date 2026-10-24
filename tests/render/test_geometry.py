"""Frozen geometry transform regression checks."""
import json, copy, unittest
from test_effects_blends import ROOT, graphmod

class GeometryTests(unittest.TestCase):
    def compile(self, **fields):
        request=json.loads((ROOT/"tests/assets/fixtures/remaining-segment-job-geometry.json").read_text())["job"]["request"]
        request=copy.deepcopy(request)
        clip=next(c for c in request["sequence"]["clips"] if c["id"]=="proof-29")
        clip.update(fields)
        return graphmod.compile_graph(request,{m["id"]:"verified-original.png" for m in request["media"]})["filter_complex"]
    def test_fractional_translation_and_pixel_centers(self):
        graph=self.compile()
        self.assertIn("(X+0.5-793.6)",graph)
        self.assertIn("(Y+0.5-288)",graph)
        self.assertIn("crop=1280:720:0:0",graph)
        self.assertNotIn("rotate=",graph)
        self.assertIn("overlay=x='(W-w)/2+0':y='(H-h)/2+0'",graph)
    def test_flip_before_rotation(self):
        graph=self.compile()
        self.assertLess(graph.index("hflip"),graph.index("geq="))
    def test_oversized_source_keeps_output_canvas(self):
        graph=self.compile(scale=2)
        self.assertIn("pad=2560:1440",graph)
        self.assertIn("crop=1280:720:0:0",graph)
    def test_unrotated_path_preserved(self):
        graph=self.compile(rot=0)
        self.assertNotIn("geq=",graph)
        self.assertIn("overlay=x='(W-w)/2+153.6'",graph)
if __name__=="__main__": unittest.main(verbosity=2)
