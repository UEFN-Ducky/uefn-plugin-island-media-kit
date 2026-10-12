"""Development diagnostic: compare original/proxy PTS without changing media."""
import json, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()/"tests/render"))
from test_effects_blends import EXE, PROBE
rows=[]
for name,path in zip(("source","proxy"),sys.argv[1:3]):
    out=subprocess.run([PROBE,"-v","error","-select_streams","v:0","-show_frames","-show_streams","-of","json",path],capture_output=True,check=True,timeout=30)
    doc=json.loads(out.stdout)
    frames=doc["frames"]
    rows.append(dict(kind=name,path=path,stream=doc["streams"][0],frames=[dict(index=i,pts=f.get("best_effort_timestamp_time"),duration=f.get("duration_time")) for i,f in enumerate(frames)]))
result=dict(rows=rows,offset_seconds=float(rows[1]["frames"][0]["pts"])-float(rows[0]["frames"][0]["pts"]))
Path(sys.argv[3] if len(sys.argv)>3 else "tests/evidence/proxy-pts-diagnostic.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
print(json.dumps(dict(offset_seconds=result["offset_seconds"],rows=[dict(kind=r["kind"],first_frames=r["frames"][:4],frame_count=len(r["frames"])) for r in rows])))
