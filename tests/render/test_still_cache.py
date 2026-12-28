"""Cached still branches must preserve complete frozen timeline pixels."""
import json, subprocess, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from test_effects_blends import EXE, ROOT, graphmod
from test_graph_file import files

import render_checks.render.effects as effects
original_filters=graphmod.effect_filters

def uncached_filters(effect,local,render):
    stages=original_filters(effect,local,render)
    if effect!="shift":
        return stages
    stage=stages[0]
    marker=");st(0,cos(ld(2)));st(1,sin(ld(2)));"
    angle=stage.split("st(2,",1)[1].split(marker,1)[0]
    prefix="st(2,"+angle+marker
    return [stage.replace(prefix,"").replace("ld(0)","cos("+angle+")").replace("ld(1)","sin("+angle+")")]

class StillCacheTests(unittest.TestCase):
    def test_full_timeline_matches_repeated_demuxer(self):
        self.run_case(0,2)

    def test_fractional_starts(self):
        self.run_case(.25,2)

    def test_fractional_clock(self):
        self.run_case(.15,3)

    def run_case(self,offset,rate):
        request=json.loads((ROOT/"tests/assets/fixtures/long-graph-request.json").read_text())
        request["output"].update(width=64,height=36,fps=str(rate))
        for clip in request["sequence"]["clips"]:
            clip["start"]+=offset
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/"source.png"
            im=Image.new("RGBA",(320,180))
            im.putdata([(x%256,y%256,(x+y)%256,(x*17+y*23)%256) for y in range(180) for x in range(320)])
            im.save(source)
            plan=graphmod.compile_graph(request,{m["id"]:str(source) for m in request["media"]})
            cache="loop=loop=-1:size=1:start=0,setpts=N/("+str(rate)+"*TB),"
            with patch.object(graphmod,"STATIC_STILL_EFFECTS",frozenset()), patch.object(graphmod,"effect_filters",uncached_filters), patch.object(effects,"FRAME_CACHE_ENABLED",False):
                baseline=graphmod.compile_graph(request,{m["id"]:str(source) for m in request["media"]})
            repeated=baseline["filter_complex"].replace(cache,"").replace("format=gbrap","format=rgba")
            results=[]
            for graph,args in ((repeated,["-loop","1",*plan["input_arguments"]]),(plan["filter_complex"],plan["input_arguments"])):
                with files.managed_graph(graph+";[aout]anullsink",folder) as path:
                    # Two threads: with more, a busy PC spends most of the time switching between these small filters.
                    result=subprocess.run([EXE,"-v","error","-filter_complex_threads","2",*args,*files.graph_arguments(path),"-map","[vout]","-frames:v",str(62*rate),"-fps_mode","passthrough","-pix_fmt","rgb24","-f","rawvideo","pipe:1"],capture_output=True,timeout=600)
                    self.assertEqual(result.returncode,0,result.stderr.decode(errors="replace"))
                    results.append(result.stdout)
            self.assertEqual(len(results[0]),62*rate*64*36*3)
            self.assertEqual(results[0],results[1])
            print(str(62*rate)+" complete frames match prior repeated image demuxer byte-for-byte.")

if __name__=="__main__": unittest.main()
