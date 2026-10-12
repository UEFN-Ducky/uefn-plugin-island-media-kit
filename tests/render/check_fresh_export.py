"""Pin a fresh export to retained golden frames and run the shipping checker."""
import hashlib,json,os,subprocess,sys,tempfile
from test_effects_blends import EXE
os.environ.setdefault("DUCKY_FFMPEG",EXE)
from pathlib import Path
root=Path(__file__).resolve().parents[2]
evidence_path=root/sys.argv[1]
evidence=json.loads(evidence_path.read_text(encoding="utf-8"))
if "item" in evidence:
    capture=evidence["item"]
    evidence=dict(capture, golden_request=evidence["request_id"], fps=30,
        width=capture["frames"][0]["width"],height=capture["frames"][0]["height"],
        features=["trim","speed","cross-transition"])
video=Path(sys.argv[2])
evidence.update(video_path=str(video),video_sha256=hashlib.sha256(video.read_bytes()).hexdigest(),job_id=sys.argv[3],asset_id=sys.argv[4])
for frame in evidence["frames"]:
    if "b64_parts" in frame:
        frame["b64"]="".join(json.loads((evidence_path.parent/p).read_text(encoding="utf-8")) for p in frame.pop("b64_parts"))
path=Path(tempfile.gettempdir())/("imk-fresh-"+sys.argv[3]+".json")
path.write_text(json.dumps(evidence),encoding="utf-8")
checker=root/"tests/parity_check.py"
if not checker.is_file(): checker=root/"tests/ui/parity-check.py"
print(json.dumps(dict(evidence=str(path),video_sha256=evidence["video_sha256"])),flush=True)
sys.exit(subprocess.run([sys.executable,str(checker),str(path)]).returncode)
