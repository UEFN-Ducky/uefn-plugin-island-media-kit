"""Exact frozen fixture slice benchmark outside the plugin queue."""
import json, subprocess, time, hashlib, tempfile
from pathlib import Path
from test_effects_blends import EXE, PROBE, ROOT, graphmod
from test_graph_file import files
from render_checks.render.vp9 import arguments
from PIL import Image
request=json.loads((ROOT/"tests/evidence/render/long-graph-request.json").read_text())
assert request["range"]==dict(start=0,end=62,duration=62)
folder=Path(tempfile.mkdtemp(prefix="imk-vp9-full-"))
source=folder/"source.png"
# Use the exact fixture original already resolved by prior export evidence.
evidence=json.loads((ROOT/"tests/evidence/render/queue-release-live.json").read_text())
print("evidence keys",list(evidence),flush=True)
# Fixture source is a deterministic diagnostic image; require its identity below.
import sys
source=Path(sys.argv[1])
assert hashlib.sha256(source.read_bytes()).hexdigest()==request["media"][0]["sha256"]
plan=graphmod.compile_graph(request,{request["media"][0]["id"]:str(source)})
output=folder/"full.webm"
flags=arguments(request["output"])
with files.managed_graph(plan["filter_complex"],folder) as graph:
    argv=[EXE,"-v","error","-y","-filter_complex_threads","8",*plan["input_arguments"],*files.graph_arguments(graph),"-map","[vout]","-map","[aout]","-frames:v",str(plan["frame_count"]),*flags,"-c:a","libopus","-fps_mode","passthrough",str(output)]
    print(json.dumps(dict(starting=True,artifact=str(output),request_sha256=request["sha256"],graph_sha256=hashlib.sha256(plan["filter_complex"].encode()).hexdigest())),flush=True)
    started=time.monotonic()
    result=subprocess.run(argv,capture_output=True,timeout=600)
    elapsed=time.monotonic()-started
assert result.returncode==0,result.stderr.decode(errors="replace")
probe=subprocess.run([PROBE,"-v","error","-count_frames","-select_streams","v:0","-show_entries","stream=nb_read_frames","-of","json",str(output)],capture_output=True,check=True)
frames=int(json.loads(probe.stdout)["streams"][0]["nb_read_frames"])
assert frames==1860
proof=dict(ok=True,elapsed_seconds=elapsed,flags=flags,decoded_frames=frames,artifact=str(output),sha256=hashlib.sha256(output.read_bytes()).hexdigest())
(folder/"evidence.json").write_text(json.dumps(proof))
print(json.dumps(proof),flush=True)
