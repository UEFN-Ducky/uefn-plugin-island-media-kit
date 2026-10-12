"""Identify captured source frames without shifting any timeline clock."""
import base64, hashlib, json, subprocess, sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()/"tests/render"))
from test_effects_blends import EXE, PROBE
evidence=Path(sys.argv[1])
source,proxy=sys.argv[2:4]
capture=json.loads(evidence.read_text(encoding="utf-8"))
rows=[]
def decode(path,index=None,raw=None):
    argv=[EXE,"-v","error","-i",path]
    if index is not None: argv+=["-vf","select=eq(n\\,"+str(index)+"),scale=1280:720:flags=bilinear"]
    return subprocess.run(argv+["-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","pipe:1"],
        input=raw,capture_output=True,check=True,timeout=30).stdout
pts=json.loads(subprocess.run([PROBE,"-v","error","-select_streams","v:0","-show_frames","-of","json",proxy],
    capture_output=True,check=True).stdout)["frames"]
for frame in capture["item"]["frames"]:
    encoded="".join(json.loads((evidence.parent/part).read_text()) for part in frame["b64_parts"])
    png=base64.b64decode(encoded,validate=True)
    assert len(png)==frame["size"] and hashlib.sha256(png).hexdigest()==frame["sha256"]
    golden=decode("pipe:0",raw=png)
    clock={1:4,2:5.998,3:10}[frame["time"]]
    expected=int(clock*10)
    candidates=[]
    for index in range(expected-2,expected+3):
        raw=decode(source,index)
        assert len(raw)==len(golden)==1280*720*3
        mae=sum(abs(a-b) for a,b in zip(raw,golden))/len(raw)
        candidates.append(dict(index=index,mae=mae))
    best=min(candidates,key=lambda r:r["mae"])
    row=dict(time=frame["time"],requested_source_time=clock,expected_index=expected,
        observed_index=best["index"],observed_pts=float(pts[best["index"]]["best_effort_timestamp_time"]),
        candidates=candidates,passed=best["index"]==expected)
    rows.append(row)
    print(json.dumps(row),flush=True)
result=dict(project_id=capture["item"]["project_id"],request_id=capture["request_id"],
    revision=capture["item"]["revision"],clock_offsets_applied=False,rows=rows,passed=all(r["passed"] for r in rows))
Path("tests/evidence/timing-source-frame-identification.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
assert result["passed"],result
print("PASS: panel captures identify the intended source frames.")
