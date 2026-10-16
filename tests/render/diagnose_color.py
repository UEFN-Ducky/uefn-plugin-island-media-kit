"""Measure managed RGB conversion and retained parity frames."""
import base64, collections, json, subprocess, sys
from pathlib import Path
from PIL import Image
import io
sys.path.insert(0, str(Path.home() / "Documents/GitHub/UEFN-Ducky-Release/ducky_app"))
from backend.agent.video.ffmpeg_install import binaries
pair=binaries()
if not pair:
    from frontend.install_info import _read_uninstall_entry
    entry=_read_uninstall_entry()
    if entry:
        for root in (Path(entry[0]["InstallLocation"])/"_internal",Path(entry[0]["InstallLocation"])):
            if (root/"tools/ffmpeg/ffmpeg.exe").is_file():
                sys._MEIPASS=str(root);pair=binaries();break
if not pair: raise RuntimeError("Managed FFmpeg unavailable")
def run(args):
    return subprocess.run([str(pair[0]),"-v","error",*args,"-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","pipe:1"],capture_output=True,check=True,timeout=45).stdout
for fmt in ("rgba","yuv420p","yuv422p10le"):
    raw=run(["-f","lavfi","-i","color=c=0x0a0a0a:s=128x72:r=30:d=1,format=rgba,format="+fmt])
    print(json.dumps(dict(format=fmt,pixel=list(raw[:3]),counts=collections.Counter(raw).most_common(8))))
for fname in sys.argv[1:]:
    e=json.loads(Path(fname).read_text());frame=e["frames"][0]
    encoded=frame.get("b64") or "".join(json.loads((Path(fname).parent/p).read_text()) for p in frame["b64_parts"])
    im=Image.open(io.BytesIO(base64.b64decode(encoded))).convert("RGB")
    actual=run(["-i",e["video_path"],"-vf","select=eq(n\\,"+str(round(frame["time"]*e["fps"]))+")"])
    info=json.loads(subprocess.run([str(pair[1]),"-v","error","-select_streams","v","-show_frames","-show_entries","frame=pts_time,color_range,color_space","-of","json",e["video_path"]],capture_output=True,check=True).stdout)
    print(json.dumps(dict(timestamps=info["frames"][28:33])))
    print(json.dumps(dict(evidence=fname,golden_corner=im.getpixel((0,0)),actual_corner=list(actual[:3]),golden_means=[sum(im.tobytes()[i::3])/(im.width*im.height) for i in range(3)],actual_means=[sum(actual[i::3])/(im.width*im.height) for i in range(3)],actual_counts=collections.Counter(actual).most_common(12))))
