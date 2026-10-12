"""Real FFmpeg frame-clock regression; no golden indices from the panel."""
import math, subprocess, tempfile, unittest
from pathlib import Path
from test_effects_blends import EXE, graphmod
class SamplingTests(unittest.TestCase):
    def test_source_pts_hold(self):
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/"clock.nut"
            subprocess.run([EXE,"-v","error","-f","lavfi","-i",
                "nullsrc=s=16x16:r=10:d=12,format=rgb24,geq=r='N':g='N':b='N'",
                "-c:v","rawvideo","-pix_fmt","rgb24",str(source)],check=True)
            from importlib import import_module
            sample=import_module("render_checks.render.sampling")
            for clock in (4,5.96,10,2.06):
                raw=subprocess.run([EXE,"-v","error","-i",str(source),"-vf",sample.frame_filter(clock),
                    "-frames:v","1","-fps_mode","passthrough","-f","rawvideo","-pix_fmt","rgb24","pipe:1"],
                    capture_output=True,check=True).stdout
                self.assertEqual(raw[0],math.floor(clock*10+1e-8))
            for start,speed,origin in ((2,2,0),(2.06,2,0),(4.03,1,0),(0,0.5,0),(2.06,2,.37)):
                with self.subTest(start=start,speed=speed):
                    clip=dict(id="c",mediaId="m",kind="video",track="v",start=0,
                              **{"in":start,"out":start+5*speed},speed=speed)
                    request=dict(output=dict(width=16,height=16,fps="30",container="webm"),
                        range=dict(start=origin,duration=4),
                        media=[dict(id="m",kind="video",w=16,h=16,has_audio=False)],
                        sequence=dict(lanes=[dict(id="v")],clips=[clip]))
                    plan=graphmod.compile_graph(request,{"m":str(source)})
                    plan["filter_complex"]=plan["filter_complex"].rsplit(";",1)[0]+";[aout]anullsink;[mix0]trim=end_frame=120,format=rgb24[vout]"
                    raw=subprocess.run([EXE,"-v","error","-filter_complex_threads","1",
                        *plan["input_arguments"],"-filter_complex",plan["filter_complex"],
                        "-map","[vout]","-frames:v","120",
                        "-an","-f","rawvideo","-pix_fmt","rgb24","pipe:1"],
                        capture_output=True,check=True).stdout
                    self.assertEqual(len(raw),120*16*16*3)
                    for index in range(120):
                        expected=math.floor((start+(origin+index/30)*speed)*10+1e-8)
                        observed=raw[index*16*16*3]
                        self.assertEqual(observed,expected,(index,observed,expected))
if __name__=="__main__": unittest.main()
