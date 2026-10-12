"""Exact frozen fixture slice benchmark outside the plugin queue."""
import json, subprocess, time, hashlib, tempfile
from pathlib import Path
from test_effects_blends import EXE, PROBE, ROOT, graphmod
from test_graph_file import files
from render_checks.render.vp9 import arguments
from PIL import Image
request=json.loads((ROOT/"tests/evidence/render/long-graph-request.json").read_text())
request["range"].update(duration=10,end=10)
folder=Path(tempfile.mkdtemp(prefix="imk-vp9-slice-"))
source=folder/"source.png"
# Use the exact fixture original already resolved by prior export evidence.
evidence=json.loads((ROOT/"tests/evidence/render/queue-release-live.json").read_text())
print("evidence keys",list(evidence),flush=True)
# Fixture source is a deterministic diagnostic image; require its identity below.
import sys
source=Path(sys.argv[1])
assert hashlib.sha256(source.read_bytes()).hexdigest()==request["media"][0]["sha256"]
plan=graphmod.compile_graph(request,{request["media"][0]["id"]:str(source)})
output=folder/"slice.null"
flags=arguments(request["output"])
with files.managed_graph(plan["filter_complex"],folder) as graph:
    argv=[EXE,"-v","error","-y","-filter_complex_threads","8",*plan["input_arguments"],*files.graph_arguments(graph),"-map","[vout]","-map","[aout]","-frames:v",str(plan["frame_count"]),"-c:v","wrapped_avframe","-c:a","pcm_s16le","-f","null","NUL"]
    started=time.monotonic()
    result=subprocess.run(argv,capture_output=True,timeout=180)
    elapsed=time.monotonic()-started
assert result.returncode==0,result.stderr.decode(errors="replace")
print(json.dumps(dict(graph_seconds=elapsed,frames=plan["frame_count"])),flush=True)
