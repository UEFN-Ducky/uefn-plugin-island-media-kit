"""Fresh timing evidence preparation and decoded-frame diagnosis (development only)."""
import argparse, base64, hashlib, json, os, subprocess, sys, tempfile
from pathlib import Path

def main():
    p=argparse.ArgumentParser()
    p.add_argument("video")
    p.add_argument("--source")
    p.add_argument("--proxy")
    p.add_argument("--diagnose", action="store_true")
    a=p.parse_args()
    root=Path.cwd()
    if not os.environ.get("DUCKY_FFMPEG"):
        sys.path.insert(0, str(root / "tests/render"))
        from test_effects_blends import EXE
        os.environ["DUCKY_FFMPEG"] = EXE
    evidence=json.loads((root/"tests/evidence/ui/parity-evidence-timing.json").read_text(encoding="utf-8"))
    video=Path(a.video)
    evidence.update(video_path=str(video),video_sha256=hashlib.sha256(video.read_bytes()).hexdigest())
    for frame in evidence["frames"]:
        frame["b64"]="".join(json.loads((root/"tests/evidence/ui"/part).read_text(encoding="utf-8")) for part in frame.pop("b64_parts"))
    destination=Path(tempfile.gettempdir())/"imk-timing-fresh.json"
    destination.write_text(json.dumps(evidence),encoding="utf-8")
    print("Evidence: "+str(destination),flush=True)
    if a.diagnose:
        ffmpeg=os.environ["DUCKY_FFMPEG"]
        def decode(path,index=None,raw=None,scale=False):
            filters=[]
            if index is not None: filters.append("select=eq(n\\,"+str(index)+")")
            if scale: filters.append("scale=1280:720:flags=bilinear")
            argv=[ffmpeg,"-v","error","-i",str(path)]
            if filters: argv+=["-vf",",".join(filters)]
            return subprocess.run(argv+["-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","pipe:1"],
                input=raw,capture_output=True,check=True).stdout
        probe=subprocess.run([ffmpeg,"-v","info","-i",a.source,"-vf","showinfo","-frames:v","3","-f","null","-"],capture_output=True)
        print("\n".join(line for line in probe.stderr.decode(errors="replace").splitlines() if "pts_time:" in line),flush=True)
        if a.proxy:
            probe=subprocess.run([ffmpeg,"-v","info","-i",a.proxy,"-vf","showinfo","-frames:v","3","-f","null","-"],capture_output=True)
            print("\n".join(line for line in probe.stderr.decode(errors="replace").splitlines() if "pts_time:" in line),flush=True)
        for frame in evidence["frames"]:
            golden=decode("pipe:0",raw=base64.b64decode(frame["b64"]))
            actual=decode(video,index=round(frame["time"]*30))
            clock={1:4,2:5.96,3:10}[frame["time"]]
            rows=[]
            for index in range(round(clock*10)-3,round(clock*10)+4):
                source=decode(a.source,index=index,scale=True)
                rows.append(dict(source_index=index,golden_mae=sum(abs(x-y) for x,y in zip(source,golden))/len(golden),
                    export_mae=sum(abs(x-y) for x,y in zip(source,actual))/len(actual)))
            print(json.dumps(dict(time=frame["time"],candidates=rows)),flush=True)
    return subprocess.run([sys.executable,str(root/"tests/parity_check.py"),str(destination)]).returncode
if __name__=="__main__":
    sys.exit(main())
