"""Read back exact frozen identity, current graph and completed benchmark artifact."""
import hashlib,json,sys
from pathlib import Path
from test_effects_blends import ROOT,graphmod
request=json.loads((ROOT/"tests/evidence/render/long-graph-request.json").read_text())
folder=Path(sys.argv[1])
result=json.loads((folder/"evidence.json").read_text())
source=Path(sys.argv[2])
assert hashlib.sha256(source.read_bytes()).hexdigest()==request["media"][0]["sha256"]
plan=graphmod.compile_graph(request,{request["media"][0]["id"]:str(source)})
graph_sha=hashlib.sha256(plan["filter_complex"].encode()).hexdigest()
assert graph_sha=="a61c494501158b4e801849954bc174fdbedec9774fdc1073a0e3681339f54d3e"
assert result["elapsed_seconds"]<300 and result["decoded_frames"]==1860
assert hashlib.sha256(Path(result["artifact"]).read_bytes()).hexdigest()==result["sha256"]
assert request["range"]==dict(start=0,end=62,duration=62)
print(json.dumps(dict(ok=True,request_sha256=request["sha256"],source=request["source"],graph_sha256=graph_sha,benchmark=result)),flush=True)
