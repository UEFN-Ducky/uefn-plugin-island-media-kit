"""Verify segment command size and compare preserved full-frame captures."""
import base64,json,os,subprocess,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path.cwd()/"tests/render"))
from test_effects_blends import EXE,graphmod
jobs=json.loads(Path("tests/evidence/remaining-segment-jobs.json").read_text())
results=[]
for entry in jobs:
    row=json.loads((Path("tests/evidence")/entry["job_file"]).read_text())
    name=row["feature"]["name"]; job=row["job"]; request=job["request"]
    plan=graphmod.compile_graph(request,{m["id"]:"original.png" for m in request["media"]},text_resources={})
    argv=[EXE,*plan["input_arguments"],"-filter_complex",plan["filter_complex"],"-map","[vout]","-map","[aout]","output.webm"]
    chars=len(subprocess.list2cmdline(argv))
    transfer=Path("tests/evidence/remaining-segment-"+name+"-transfer.json")
    if not transfer.exists(): continue
    data=json.loads(transfer.read_text())
    evidence=json.loads(Path("tests/evidence/ui/parity-evidence-"+name+".json").read_text())
    with tempfile.TemporaryDirectory(prefix="imk-parity-") as tmp:
        video=Path(tmp)/"segment.webm"
        encoded = data.get("b64")
        if encoded is None:
            encoded = "".join((Path("tests/evidence")/part).read_text().strip() for part in data["b64_parts"])
        video.write_bytes(base64.b64decode(encoded,validate=True))
        evidence.update(video_path=str(video),video_sha256=data["sha256"],asset_id=data["asset_id"],
            job_id=job["id"],range_start=request["range"]["start"])
        evidence["frames"]=[dict(f,b64_parts=[str((Path.cwd()/"tests/evidence/ui"/part).resolve()) for part in f["b64_parts"]]) for f in evidence["frames"]]
        evidence_path=Path(tmp)/"evidence.json"; evidence_path.write_text(json.dumps(evidence))
        env=dict(os.environ,DUCKY_FFMPEG=EXE)
        check=subprocess.run([sys.executable,"tests/parity_check.py",str(evidence_path)],env=env,capture_output=True,text=True,timeout=90)
        if not check.stdout: raise RuntimeError(check.stderr)
        result=json.loads(check.stdout)
        result.update(segment=request["range"],request_sha256=request["sha256"],
            video_sha256=data["sha256"],inline_command_characters=chars)
        results.append(result);print(json.dumps(result),flush=True)
Path("tests/evidence/remaining-segment-results.json").write_text(json.dumps(results,indent=2))
sys.exit(0 if results and all(r["passed"] for r in results) else 1)
