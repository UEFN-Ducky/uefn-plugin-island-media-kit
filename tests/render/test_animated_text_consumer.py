"""Isolated animated-resource consumer checks."""
from test_effects_blends import *
import copy
import hashlib
from PIL import Image
background=importlib.import_module("render_checks.render.background")

class ConsumerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.clip=dict(id="t",kind="text",track="V1",start=0,**{"in":2,"out":6},speed=2,effect="slow")
        self.request=dict(output=dict(width=64,height=48,fps="8",container="webm"),
            range=dict(start=.5,duration=.5),media=[],render_context=dict(colors={"bg":[0,0,0,1]}),
            sequence=dict(clips=[self.clip],lanes=[dict(id="V1")]))
        frames=[]
        for i in range(4):
            p=self.root/("text-%06d.png"%i)
            Image.new("RGBA",(64,48),(40+i*40,60,80,255)).save(p)
            frames.append(dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),local=.5+i/8,zoom=1+.035*(.5+i/8)))
        self.resource=dict(path=frames[0]["path"],sha256=frames[0]["sha256"],
            width=64,height=48,metrics_basis="output-base",zoom=1.,candidate=True,
            animation=dict(pattern=str(self.root/"text-%06d.png"),fps="8",frames=frames,local_start=.5,duration=.5))
    def tearDown(self):
        self.tmp.cleanup()
    def test_output_clock_and_no_duplicate_zoom(self):
        plan=graphmod.compile_graph(self.request,{},{"t":self.resource})
        argv=plan["input_arguments"]
        self.assertIn("-start_number",argv)
        self.assertNotIn("-loop",argv)
        self.assertNotIn("zoompan",plan["filter_complex"])
        result=subprocess.run([EXE,"-v","error","-filter_complex_threads","1",*argv,
            "-filter_complex",plan["filter_complex"]+";[aout]anullsink","-map","[vout]",
            "-frames:v","4","-f","rawvideo","-pix_fmt","rgba","pipe:1"],capture_output=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stderr.decode())
        self.assertEqual(len(result.stdout),4*64*48*4)
        for i in range(4):
            actual=pixel(result.stdout[i*64*48*4:(i+1)*64*48*4])
            self.assertLessEqual(abs(actual[0]-(40+i*40)),3,actual)
    def test_verify_every_frame(self):
        proof=background.verify_text_resources(self.request,{"t":self.resource},self.root,lambda:None)
        self.assertEqual(proof["resource_count"],1)
        Path(self.resource["animation"]["frames"][3]["path"]).write_bytes(b"bad")
        with self.assertRaises(ValueError):
            background.verify_text_resources(self.request,{"t":self.resource},self.root,lambda:None)
    def test_reject_wrong_clock(self):
        self.resource["animation"]["local_start"]=0
        with self.assertRaises(ValueError):
            background.verify_text_resources(self.request,{"t":self.resource},self.root,lambda:None)
    def test_reject_frame_outside_cache(self):
        self.resource["animation"]["pattern"]=str(self.root.parent/"text-%06d.png")
        with self.assertRaises(ValueError):
            background.verify_text_resources(self.request,{"t":self.resource},self.root,lambda:None)

if __name__=="__main__":
    unittest.main(verbosity=2)
