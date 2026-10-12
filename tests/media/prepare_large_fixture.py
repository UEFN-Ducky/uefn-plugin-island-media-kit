"""Prepare an owned real 2 GiB+ source; does not import or run panel acceptance."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host-root", required=True)
    args = parser.parse_args()
    sys.path.insert(0, args.host_root)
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
        raise RuntimeError("Managed FFmpeg required.")
    ffmpeg, ffprobe = pair
    root = Path(os.environ["LOCALAPPDATA"]) / "UEFN-Ducky" / "plugin-test-fixtures" / "audio-variants"
    root.mkdir(parents=True, exist_ok=True)
    target = root / "large-media-owned-1280x720-30s.avi"
    started = time.perf_counter()
    created = False
    def run(arguments, timeout=180):
        result = subprocess.run(arguments, stdin=subprocess.DEVNULL, capture_output=True,
            timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if result.returncode:
            raise RuntimeError(result.stderr.decode("utf-8", "replace")[-2000:])
        return result.stdout
    if not target.exists():
        if shutil.disk_usage(root).free < 3 * 1024**3:
            raise RuntimeError("Need 3 GiB free for owned synthetic source.")
        run([str(ffmpeg), "-hide_banner", "-loglevel", "error", "-n",
            "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=30",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=30",
            "-c:v", "rawvideo", "-pix_fmt", "bgr24", "-c:a", "pcm_s16le",
            "-shortest", str(target)])
        created = True
    size = target.stat().st_size
    if size <= 2 * 1024**3:
        raise RuntimeError("Existing source is not greater than 2 GiB; preserve it for inspection.")
    metadata = json.loads(run([str(ffprobe), "-v", "error", "-show_streams",
        "-show_format", "-of", "json", str(target)]))
    video = next(s for s in metadata["streams"] if s["codec_type"] == "video")
    duration = float(metadata["format"]["duration"])
    if (video["width"], video["height"], video["r_frame_rate"]) != (1280, 720, "30/1") or abs(duration - 30) > .05:
        raise RuntimeError("Preserved source metadata differs from owned recipe.")
    decode = []
    for stamp in [0, 29.9]:
        begin = time.perf_counter()
        raw = run([str(ffmpeg), "-v", "error", "-ss", str(stamp), "-i", str(target),
            "-frames:v", "1", "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"])
        if len(raw) != 1280 * 720 * 3:
            raise RuntimeError("First/near-end source frame did not decode.")
        decode.append(dict(seconds=stamp, bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
            elapsed_ms=round((time.perf_counter()-begin)*1000, 3)))
    digest = hashlib.sha256()
    hash_start = time.perf_counter()
    with target.open("rb") as source:
        for block in iter(lambda: source.read(8*1024**2), b""):
            digest.update(block)
    evidence = dict(ok=True, preparation_only=True, acceptance_run=False, created=created,
        path=str(target), size=size, sha256=digest.hexdigest(), duration=duration,
        width=video["width"], height=video["height"], fps=video["r_frame_rate"],
        codec=video["codec_name"], container="avi", preview_requires_proxy=True,
        decoded_frames=decode, hash_ms=round((time.perf_counter()-hash_start)*1000, 3),
        elapsed_ms=round((time.perf_counter()-started)*1000, 3))
    (root / "large-media-preparation.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print(json.dumps(evidence), flush=True)

if __name__ == "__main__":
    main()
