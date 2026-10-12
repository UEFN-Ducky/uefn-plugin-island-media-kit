"""Real cut/stable clips, bounded results, background registry and cancellation."""
import argparse,copy,hashlib,importlib,json,os,subprocess,sys,tempfile,time,types,unittest
from pathlib import Path
from unittest.mock import patch
p=argparse.ArgumentParser();p.add_argument("--host-root",required=True);args=p.parse_args()
sys.path.insert(0,args.host_root)
from backend.agent.video.ffmpeg_install import binaries
pair=binaries()
if not pair:
    from frontend.install_info import _read_uninstall_entry
    entry=_read_uninstall_entry()
    if entry:
        location=Path(entry[0]["InstallLocation"])
        for candidate in (location/"_internal",location):
            if (candidate/"tools/ffmpeg/ffmpeg.exe").is_file():
                sys._MEIPASS=str(candidate);pair=binaries();break
if not pair: raise RuntimeError("Managed FFmpeg unavailable")
pkg=types.ModuleType("shot_checks");pkg.__path__=[str(Path(__file__).resolve().parents[2]/"backend")]
sys.modules["shot_checks"]=pkg
shots=importlib.import_module("shot_checks.media.shots")
linked=importlib.import_module("shot_checks.media.linked")
root=importlib.import_module("shot_checks")
# The synthetic package needs the actual root registration module.
spec=importlib.util.spec_from_file_location("shot_checks",Path(pkg.__path__[0])/"__init__.py",submodule_search_locations=pkg.__path__)
root=importlib.util.module_from_spec(spec);sys.modules["shot_checks"]=root;spec.loader.exec_module(root)
contracts=importlib.import_module("shot_checks.contracts")
MemoryData=importlib.import_module("shot_checks.contracts.acceptance").MemoryData

class ScopedData(MemoryData):
    def get(self,key,**kw): return super().get(key)
    def put(self,key,value,**kw): return super().put(key,value)

class API:
    plugin_id="island-media-kit"
    def __init__(self):
        self.data=ScopedData();self.data.scope=lambda:dict(kind="local",readOnly=False)
        self.records=[];self.changeset=types.SimpleNamespace(record=lambda **kw:self.records.append(kw))
        self.tools={};self.nodes={};self.rpc={}
    def is_enabled(self): return True
    def tool(self,**kw):
        def register(fn): self.tools[kw.get("name",fn.__name__)]=fn;return fn
        return register
    def register_panel_rpc(self,n,f): self.rpc[n]=f
    def register_pipeline_node(self,n):
        def register(fn): self.nodes[n]=fn;return fn
        return register

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix="ducky-shot-test-")
        cls.cut=Path(cls.tmp.name)/"cuts.mkv";cls.stable=Path(cls.tmp.name)/"stable.mkv"
        def create(path,expression):
            result=subprocess.run([str(pair[0]),"-nostdin","-v","error","-f","lavfi","-i",expression,
                "-c:v","ffv1","-y",str(path)],stdin=subprocess.DEVNULL,capture_output=True,timeout=30,
                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            assert result.returncode==0,result.stderr
        create(cls.cut,"color=black:s=320x180:r=10:d=2[a];color=white:s=320x180:r=10:d=2[b];color=black:s=320x180:r=10:d=2[c];[a][b][c]concat=n=3:v=1:a=0")
        create(cls.stable,"color=gray:s=320x180:r=10:d=6")
    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()
    def test_real_cuts_and_stable(self):
        result=shots.detect(pair[0],self.cut,lambda:None)
        self.assertEqual(len(result["cuts"]),2,result)
        for cut,wanted in zip(result["cuts"],[2,4]):self.assertLessEqual(abs(cut["seconds"]-wanted),.11)
        self.assertEqual(shots.detect(pair[0],self.stable,lambda:None)["cuts"],[])
        print(json.dumps(dict(real_visual_evidence=result,stable_cuts=0)),flush=True)
    def test_bounded_results(self):
        def process(argv,check,on_line,**kw):
            for i in range(shots.MAX_CUTS+3):
                on_line("frame:0 pts:0 pts_time:"+str(i+1));on_line("lavfi.scene_score=0.8")
        with patch.object(shots,"_process",side_effect=process):
            result=shots.detect(pair[0],self.cut,lambda:None)
        self.assertEqual(len(result["cuts"]),shots.MAX_CUTS);self.assertTrue(result["truncated"])
    def test_registered_background_source_and_cancel(self):
        api=API();root.register(api)
        pid=api.tools["imk_project_create"]("Shot fixture")["item"]["id"]
        aid="a"*32;mid="b"*32
        identity=linked._identity(self.cut);digest=hashlib.sha256(self.cut.read_bytes()).hexdigest()
        api.data.put("link."+aid,dict(path=str(self.cut),source_stat=identity),sensitive=True)
        api.data.put("asset."+aid,dict(id=aid,status="ready",storage="linked",linked_source_id=aid,
            source_stat=identity,sha256=digest,mime="video/x-matroska"))
        project=api.data.get("project."+pid)
        # Use the real domain mutator, preserving its document layout.
        core=contracts.Core(api)
        doc=core.get_project(pid)
        def attach(d):
            d["video"]["media"].append(dict(id=mid,asset_ref=aid));return d
        self.assertTrue(core.mutate(pid,doc["revision"],"fixture",attach)["ok"])
        with patch.object(shots,"runtime_status",return_value=dict(available=True)),patch.object(shots,"_helper",return_value=(lambda:pair,lambda:{})):
            result=api.tools["imk_shots_start"](pid,mid)
            self.assertTrue(result["ok"],result);jid=result["item"]["id"]
            deadline=time.monotonic()+20
            while time.monotonic()<deadline:
                job=api.tools["imk_shots_get"](jid)["item"]
                if job["status"] in ("completed","failed"):break
                time.sleep(.05)
        self.assertEqual(job["status"],"completed",job)
        self.assertEqual(len(job["result"]["cuts"]),2)
        self.assertTrue(api.records)
        node=api.nodes["island-media-kit.imk_shots_get"]({"inputs":{"arguments":{"job_id":jid}}})
        self.assertEqual(node["result"]["item"]["status"],"completed")
        with patch.object(shots.threading,"Thread"):
            queued=api.tools["imk_shots_start"](pid,mid)["item"]
            self.assertEqual(api.tools["imk_shots_cancel"](queued["id"])["item"]["status"],"cancelled")
        self.assertFalse(api.tools["imk_shots_start"](pid,mid,True)["ok"])
        self.assertEqual(api.tools["imk_shots_cancel"](jid)["item"]["status"],"completed")
        print(json.dumps(dict(registered_job=job,node_status=node["result"]["item"]["status"])),flush=True)
    def test_cancellation_check_propagates(self):
        def check(): raise ValueError("cancelled")
        with self.assertRaises(ValueError):shots.detect(pair[0],self.cut,check)

unittest.main(argv=[sys.argv[0]],verbosity=2)
