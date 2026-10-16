"""Compare captured panel PNGs with pinned export frames, without masks."""
import base64, hashlib, json, math, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path.home() / "Documents/GitHub/UEFN-Ducky-Release/ducky_app"))
from backend.agent.video.ffmpeg_install import binaries
pair = binaries()
if pair is None:
    from frontend.install_info import _read_uninstall_entry
    entry = _read_uninstall_entry()
    if entry:
        location = Path(entry[0]["InstallLocation"])
        for candidate in (location / "_internal", location):
            if (candidate / "tools/ffmpeg/ffmpeg.exe").is_file():
                sys._MEIPASS = str(candidate)
                pair = binaries()
                break
if pair is None:
    raise RuntimeError("Managed FFmpeg unavailable.")
evidence = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
video = Path(evidence["video_path"])
assert hashlib.sha256(video.read_bytes()).hexdigest() == evidence["video_sha256"]
def decode(args, data=None):
    return subprocess.run([str(pair[0]), "-v", "error", *args, "-frames:v", "1",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"],
        input=data, capture_output=True, check=True, timeout=45).stdout
rows = []
for frame in evidence["frames"]:
    encoded = frame.get("b64")
    if encoded is None:
        encoded = "".join(json.loads((Path(sys.argv[1]).parent / part).read_text(encoding="utf-8")) for part in frame["b64_parts"])
    png = base64.b64decode(encoded, validate=True)
    assert len(png) == frame["size"]
    assert hashlib.sha256(png).hexdigest() == frame["sha256"]
    golden = decode(["-i", "pipe:0"], png)
    index = round((frame["time"] - evidence.get("range_start", 0)) * evidence["fps"])
    actual = decode(["-i", str(video), "-vf", "select=eq(n\\," + str(index) + ")"])
    assert len(golden) == len(actual) == evidence["width"] * evidence["height"] * 3
    histogram = [0] * 256
    for a, b in zip(golden, actual):
        histogram[abs(a-b)] += 1
    mae = sum(i*n for i,n in enumerate(histogram)) / len(actual)
    count = 0
    for p99, count_at in enumerate(histogram):
        count += count_at
        if count >= math.ceil(.99 * len(actual)):
            break
    rows.append(dict(time=frame["time"], frame_index=index, samples=len(actual),
        mae=mae, p99=p99, masks=False, passed=mae <= 2 and p99 <= 8))
result = dict(project_id=evidence["project_id"], job_id=evidence["job_id"],
    asset_id=evidence["asset_id"], golden_request=evidence["golden_request"],
    features=evidence["features"], rows=rows, passed=all(r["passed"] for r in rows))
print(json.dumps(result), flush=True)
sys.exit(0 if result["passed"] else 1)
