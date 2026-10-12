"""Check fragmented MP4 timestamp preservation against the owned source."""
import json, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0,str(Path.cwd()/"tests/render"))
from test_effects_blends import EXE, PROBE
source=sys.argv[1]
encoders=subprocess.run([EXE,"-hide_banner","-encoders"],capture_output=True,text=True,check=True).stdout
encoder="libx264" if "libx264" in encoders else "libopenh264"
rows=[]
for flags in ("frag_keyframe+empty_moov","frag_keyframe+delay_moov"):
    with tempfile.TemporaryDirectory() as directory:
        path=Path(directory)/"proxy.mp4"
        encoded=subprocess.run([EXE,"-v","error","-i",source,"-map","0:v:0","-map","0:a:0?","-c:v",encoder,"-pix_fmt","yuv420p","-c:a","aac","-movflags",flags,"-f","mp4","pipe:1"],capture_output=True,check=True,timeout=45).stdout
        path.write_bytes(encoded)
        doc=json.loads(subprocess.run([PROBE,"-v","error","-select_streams","v:0","-show_frames","-of","json",str(path)],capture_output=True,check=True).stdout)
        pts=[float(f["best_effort_timestamp_time"]) for f in doc["frames"]]
        rows.append(dict(flags=flags,encoder=encoder,count=len(pts),first_pts=pts[:4],max_clock_error=max(abs(t-i/10) for i,t in enumerate(pts))))
Path("tests/evidence/proxy-mux-diagnostic.json").write_text(json.dumps(rows,indent=2),encoding="utf-8")
print(json.dumps(rows))
assert rows[1]["count"] == 200, rows
assert rows[1]["max_clock_error"] < 0.000001, rows
assert '"frag_keyframe+delay_moov"' in Path("backend/media/linked.py").read_text(encoding="utf-8")
print("PASS: deployed proxy mux preserves all 200 source presentation timestamps.")
