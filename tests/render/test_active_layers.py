"""Compare complete decoded frames with the original full-canvas graph."""
import json
import re
import tempfile
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from test_effects_blends import EXE, ROOT, graphmod
from test_graph_file import files

class ActiveLayerTests(unittest.TestCase):
    def test_all_fixture_features_identical(self):
        self.run_case(0)

    def test_fractional_canvas_starts_identical(self):
        self.run_case(.25)

    def test_source_alpha_identical(self):
        self.run_case(0, partial_alpha=True)

    def test_nonterminating_fraction_canvas_clock(self):
        self.run_case(.15, rate=3)

    def run_case(self, offset, partial_alpha=False, rate=2):
        request=json.loads((ROOT/"tests/assets/fixtures/long-graph-request.json").read_text())
        request["output"].update(width=64,height=36,fps=str(rate))
        for clip in request["sequence"]["clips"]:
            clip["start"]+=offset
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/"source.png"
            im=Image.new("RGBA",(320,180))
            im.putdata([(x%256,y%256,(x+y)%256,(x*17+y*23)%256 if partial_alpha else 255) for y in range(180) for x in range(320)])
            im.save(source)
            paths={m["id"]:str(source) for m in request["media"]}
            plan=graphmod.compile_graph(request,paths)
            optimized=plan["filter_complex"]
            with patch.object(graphmod,"static_composite",return_value=False), patch.object(graphmod,"STATIC_STILL_EFFECTS",frozenset()):
                baseline=graphmod.compile_graph(request,paths)["filter_complex"]
            baseline, active_count=re.subn(r"\[(full\d+)\]trim=start=[^;]+\[(\d+active)\];","",baseline)
            baseline=re.sub(r"\[(\d+)active\]",lambda m:"[full"+m[1]+"]",baseline)
            baseline, canvas_count=re.subn(r"(color=c=black@0:s=64x36:r="+str(rate)+r":d=)[^,]+,format=gbrap,setpts=PTS\+[^;]+?(\[canvas\d+\])",r"\g<1>62,format=gbrap\2",baseline)
            self.assertEqual(active_count,38)
            self.assertEqual(canvas_count,38)
            baseline, blend_count=re.subn(r"(blend=all_expr='[^']+':shortest=1):enable='[^']+'",r"\1",baseline)
            baseline, merge_count=re.subn(r"(maskedmerge=planes=7):enable='[^']+'",r"\1",baseline)
            self.assertEqual(blend_count,6)
            self.assertEqual(merge_count,6)
            self.assertNotEqual(baseline,optimized)
            results=[]
            for graph, threads in ((baseline,"1"),(optimized,"1"),(optimized,"8")):
                with files.managed_graph(graph+";[aout]anullsink",folder) as path:
                    result=subprocess.run([EXE,"-v","error","-filter_complex_threads",threads,*plan["input_arguments"],
                        *files.graph_arguments(path),"-map","[vout]","-frames:v",str(plan["frame_count"]),
                        "-fps_mode","passthrough","-pix_fmt","rgb24","-f","rawvideo","pipe:1"],capture_output=True,timeout=90)
                    self.assertEqual(result.returncode,0,result.stderr.decode(errors="replace"))
                    results.append(result.stdout)
            self.assertEqual(len(results[0]),62*rate*64*36*3)
            self.assertEqual(results[0],results[1])
            self.assertEqual(results[0],results[2])
            print(str(62*rate)+" complete frames match byte-for-byte; original 38 full canvases restored.")

if __name__=="__main__": unittest.main()
