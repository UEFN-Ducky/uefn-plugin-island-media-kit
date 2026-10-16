"""Compare pinned full-frame golden PNGs with the exact verified WebM."""
import base64
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path.home() / "Documents/GitHub/UEFN-Ducky-Release/ducky_app"))
from backend.agent.video.ffmpeg_install import binaries

def main():
    pair = binaries()
    if pair is None:
        raise RuntimeError("Managed FFmpeg unavailable to evidence check.")
    exe = str(pair[0])
    video = Path(sys.argv[1])
    expected = "c3ec0abba6a32477d1804732873e6272fe918b771417cd05672db3ef568bcdd8"
    assert hashlib.sha256(video.read_bytes()).hexdigest() == expected
    rows = []
    for second in (1, 2, 3):
        chunk = json.loads((Path(__file__).parents[1] / "evidence" / "render" / ("effects_golden_" + str(second) + ".json")).read_text())
        png = base64.b64decode(chunk["b64"], validate=True)
        assert len(png) == chunk["size"]
        assert hashlib.sha256(png).hexdigest() == chunk["sha256"]
        golden = subprocess.run([exe, "-v", "error", "-i", "pipe:0", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"], input=png, capture_output=True, check=True).stdout
        actual = subprocess.run([exe, "-v", "error", "-i", str(video), "-vf", "select=eq(n\\," + str(second * 30) + ")", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"], capture_output=True, check=True).stdout
        assert len(golden) == len(actual) == 1280 * 720 * 3
        histogram = [0] * 256
        for a, b in zip(golden, actual):
            histogram[abs(a-b)] += 1
        total = len(actual)
        mae = sum(i*n for i,n in enumerate(histogram)) / total
        count = 0
        for p99, n in enumerate(histogram):
            count += n
            if count >= math.ceil(.99 * total):
                break
        rows.append(dict(time=second, width=1280, height=720, scalar_samples=total, mae=mae, p99=p99, masks=False, passed=mae<=2 and p99<=8))
    print(json.dumps(dict(job_id="b7b8d115347649ad98ff819e3dcd2a80", artifact_id="09547477237d4d56bbe8c83cb555c066", golden_request="1b79214d7c724cd09b580d809ba6eff7", revision=3, rows=rows, passed=all(r["passed"] for r in rows))))
    return 0 if all(r["passed"] for r in rows) else 1

if __name__ == "__main__":
    raise SystemExit(main())
