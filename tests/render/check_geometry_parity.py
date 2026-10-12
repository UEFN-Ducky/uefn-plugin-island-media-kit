"""Export the preserved geometry request and run the shipping unmasked checker."""
import json,os,sys,subprocess,tempfile,hashlib,importlib
from pathlib import Path
from test_effects_blends import EXE,graphmod
vp9=importlib.import_module("render_checks.render.vp9")
ROOT=Path(__file__).resolve().parents[2]
folder=Path(tempfile.gettempdir())/"imk-geometry-fixed"
folder.mkdir(exist_ok=True)
row=json.loads((ROOT/"tests/evidence/remaining-segment-job-geometry.json").read_text())
request=row["job"]["request"]
source=Path(tempfile.gettempdir())/"ducky-effects-blends-check/source.png"
assert hashlib.sha256(source.read_bytes()).hexdigest()==request["media"][0]["sha256"]
plan=graphmod.compile_graph(request,{m["id"]:str(source) for m in request["media"]})
video=folder/"geometry-fixed.webm"
graph_file=folder/"graph.txt";graph_file.write_text(plan["filter_complex"],encoding="utf-8")
subprocess.run([EXE,"-v","error","-y","-filter_complex_threads","8",*plan["input_arguments"],
 "-/filter_complex",str(graph_file),"-map","[vout]","-map","[aout]",
 "-frames:v",str(plan["frame_count"]),*vp9.arguments(request["output"]),"-c:a","libopus",
 "-ar","48000","-ac","2","-fps_mode","passthrough",str(video)],check=True,timeout=180)
sha=hashlib.sha256(video.read_bytes()).hexdigest()
ev=json.loads((ROOT/"tests/evidence/ui/parity-evidence-geometry.json").read_text())
ev.update(video_path=str(video),video_sha256=sha,job_id="frozen-geometry-fixed",asset_id="local-geometry-fixed",range_start=request["range"]["start"])
for frame in ev["frames"]: frame["b64_parts"]=[str(ROOT/"ui"/p) for p in frame["b64_parts"]]
path=folder/"evidence.json";path.write_text(json.dumps(ev))
check=subprocess.run([sys.executable,str(ROOT/"tests/parity_check.py"),str(path)],
 env=dict(os.environ,DUCKY_FFMPEG=EXE),capture_output=True,text=True,check=True,timeout=90)
result=json.loads(check.stdout)
result.update(video_path=str(video),video_sha256=sha,request_sha256=request["sha256"],preserved_job=row["job"]["id"])
(folder/"result.json").write_text(json.dumps(result,indent=2))
graph_file.unlink()
print(json.dumps(result),flush=True)
assert result["passed"]
