"""Real linked ingest snapshots consumed by the panel's actual tile/poll code."""
import argparse,base64,importlib,json,os,subprocess,sys,tempfile,time,types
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
assert pair,"Managed FFmpeg unavailable"
root=Path(__file__).resolve().parents[2]
pkg=types.ModuleType("tile_checks");pkg.__path__=[str(root/"backend")];sys.modules["tile_checks"]=pkg
contracts=importlib.import_module("tile_checks.contracts")
linked=importlib.import_module("tile_checks.media.linked")
runtime=importlib.import_module("tile_checks.render.runtime")
assert runtime.runtime_status()["available"],"Managed runtime observation required"
MemoryData=importlib.import_module("tile_checks.contracts.acceptance").MemoryData
class Data(MemoryData):
 def get(self,key,**kw):return super().get(key)
 def put(self,key,value,**kw):return super().put(key,value)
 def scope(self):return dict(kind="local",readOnly=False)
with tempfile.TemporaryDirectory(prefix="ducky-tile-fixtures-") as scratch:
 scratch=Path(scratch);small=scratch/"twenty-seconds.avi"
 r=subprocess.run([str(pair[0]),"-nostdin","-v","error","-f","lavfi","-i","testsrc2=size=320x180:rate=10:duration=20","-c:v","ffv1","-n",str(small)],capture_output=True,timeout=60)
 assert r.returncode==0,r.stderr
 large=Path(os.environ["LOCALAPPDATA"])/"UEFN-Ducky/plugin-test-fixtures/audio-variants/large-media-owned-1280x720-30s.avi"
 assert large.is_file() and large.stat().st_size>2*1024**3,"Existing owned real 2 GiB+ fixture required"
 for source,expected in ((small,20),(large,30)):
  data=Data();records=[];proxies=scratch/("proxy-"+str(expected));proxies.mkdir()
  api=types.SimpleNamespace(data=data,plugin_id="island-media-kit",is_enabled=lambda:True,
   changeset=types.SimpleNamespace(record=lambda **kw:records.append(kw)),
   local_dir=lambda name:str(proxies),media_url=lambda path:"http://fixture.invalid/proxy")
  core=contracts.Core(api);core.emit=lambda *a,**kw:None
  actions=contracts.build(api,core);actions.update(importlib.import_module("tile_checks.media").build(api,core));actions.update(linked.build(api,core))
  pid=actions["imk_project_create"]("Tile fixture")["item"]["id"]
  with patch.object(linked,"runtime_status",return_value=dict(available=True)),patch.object(linked,"_helper",return_value=(lambda:pair,lambda:{})):
   start=actions["imk_media_link"](pid,str(source));assert start["ok"],start
   initial=start["item"];snapshots=[];deadline=time.monotonic()+180
   while time.monotonic()<deadline:
    response=actions["imk_media_ingest_get"](initial["ingest_job_id"]);assert response["ok"],response
    signature=(response["item"]["status"],response["item"]["stage"],response["item"]["progress"])
    if not snapshots or signature!=snapshots[-1]["signature"]:
     snapshots.append(dict(signature=signature,response=response))
    if signature[0] in ("completed","failed"):break
    time.sleep(.1)
   assert response["item"]["status"]=="completed",response
  ready=actions["imk_media_get"](pid,initial["id"]);assert ready["ok"],ready
  assert abs(ready["item"]["duration"]-expected)<.05
  assert len(ready["item"]["frame_refs"])==8
  frames={}
  for aid in ready["item"]["frame_refs"]:
   asset=data.get("asset."+aid)
   raw=b"".join(data.get_file(chunk["path"]) for chunk in asset["chunks"])
   assert raw.startswith(b"\x89PNG")
   frames[aid]="data:image/png;base64,"+base64.b64encode(raw).decode()
  proof=dict(initial=initial,snapshots=[s["response"] for s in snapshots],ready=ready,frames=frames,
   source_size=source.stat().st_size,expected_duration=expected)
  target=scratch/("tile-"+str(expected)+".json");target.write_text(json.dumps(proof),encoding="utf-8")
  checked=subprocess.run(["node",str(root/"tests/ui/tile-fixtures.test.cjs"),str(target)],capture_output=True,text=True,timeout=30)
  print(checked.stdout,flush=True);assert checked.returncode==0,checked.stderr
  assert records
print("PASS real 20-second and 2 GiB+ linked ingest -> panel tile transitions",flush=True)
