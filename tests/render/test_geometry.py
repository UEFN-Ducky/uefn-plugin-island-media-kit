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
    def test_big_zoom_scales_only_what_the_frame_shows(self):
        graph=self.compile(rot=0,scale=10,flip=False)
        self.assertRegex(graph,r"crop=\d+:\d+:\d+:\d+:exact=1,scale=\d{2,4}:\d{2,4}:flags")
        self.assertNotIn("scale=12800",graph)
    def test_visible_part_lands_where_the_whole_layer_would(self):
        visible_part=graphmod.visible_part
        for flip in (False,True):
            for shift in (0,300,-450,5000):
                (cw,ch,cx,cy),(ow,oh),(sx,sy)=visible_part(1920,1080,12800,7200,1280,720,shift,-shift/2,flip)
                self.assertLess(ow*oh,12800*7200/40)
                k=12800/1920
                # The source pixel drawn at the frame's centre is the same as without the crop.
                whole=(12800/2-shift)/k
                part=(ow/2-(shift+sx))/k
                part=(cw-part if flip else part)+cx
                self.assertAlmostEqual(1920-whole if flip else whole,part,delta=.6)
    def test_strong_saturation_stays_inside_the_mixer(self):
        import re
        graph=self.compile(rot=0,sat=8)
        self.assertEqual(graph.count("colorchannelmixer"),self.compile(rot=0,sat=1).count("colorchannelmixer")+2)
        for value in re.findall(r"(?:rr|gg|bb)=(-?[\d.]+)",graph):
            self.assertLessEqual(abs(float(value)),2)
    def test_too_big_with_rotation_says_so(self):
        with self.assertRaisesRegex(Exception,"too big to export"):
            self.compile(rot=20,scale=10)
if __name__=="__main__": unittest.main(verbosity=2)
