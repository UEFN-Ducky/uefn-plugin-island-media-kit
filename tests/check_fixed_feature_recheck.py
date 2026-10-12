"""Compare five fresh panel captures against their exact immutable export bytes."""
import base64,hashlib,json,os,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tests/render"))
from test_effects_blends import EXE
results=[]
for name in ("text","variant-b","audio","comic-screen","timing"):
    path=ROOT/"tests/evidence"/("recheck-"+name+".json")
    evidence=json.loads(path.read_text(encoding="utf-8"))
    raw=base64.b64decode("".join(json.loads((path.parent/p).read_text()) for p in evidence["video_parts"]),validate=True)
    assert hashlib.sha256(raw).hexdigest()==evidence["video_sha256"]
    folder=Path(tempfile.gettempdir())/"imk-proof-fresh-recheck"
    folder.mkdir(exist_ok=True)
    video=folder/(name+".webm")
    video.write_bytes(raw)
    evidence["video_path"]=str(video)
    for frame in evidence["frames"]:
        frame["b64_parts"]=[str(path.parent/p) for p in frame["b64_parts"]]
    pinned=folder/(name+".json")
    pinned.write_text(json.dumps(evidence),encoding="utf-8")
    check=subprocess.run([sys.executable,str(ROOT/"tests/parity_check.py"),str(pinned)],
        env=dict(os.environ,DUCKY_FFMPEG=EXE),capture_output=True,text=True,timeout=120)
    if not check.stdout: raise RuntimeError(check.stderr)
    result=json.loads(check.stdout)
    result.update(revision=evidence["revision"],observed_at=evidence["observed_at"],
        request_sha256=evidence["request_sha256"],video_sha256=evidence["video_sha256"],
        video_path=str(video),panel_instance=evidence["panel_instance"])
    results.append(result)
    print(json.dumps(result),flush=True)
out=ROOT/"tests/evidence/fixed-feature-fresh-recheck-results.json"
out.write_text(json.dumps(dict(thresholds=dict(mae=2,p99=8,masks=False),results=results,
    passed=all(r["passed"] for r in results)),indent=2),encoding="utf-8")
sys.exit(0 if all(r["passed"] for r in results) else 1)
