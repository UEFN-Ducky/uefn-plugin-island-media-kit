"""The FFmpeg the tests use: Ducky's own copy first. One that is there but does not start (PATH can point
into a half-finished app update) is passed over."""
import functools
import glob
import os
import shutil
import subprocess


def candidates():
    base, end = os.environ.get("LOCALAPPDATA") or "", ".exe" if os.name == "nt" else ""
    rows = [os.environ.get("IMK_FFMPEG") or ""]
    if base:
        rows += sorted(glob.glob(os.path.join(glob.escape(base), "UEFN-Ducky", "tools", "ffmpeg", "*", "ffmpeg" + end)), reverse=True)
        rows.append(os.path.join(base, "Programs", "UEFN Ducky", "_internal", "tools", "ffmpeg", "ffmpeg" + end))
    return [r for r in [*rows, shutil.which("ffmpeg") or ""] if r]


@functools.lru_cache(maxsize=None)
def find():
    """Path of the first FFmpeg that starts, or ""."""
    for path in candidates():
        try:
            if subprocess.run([path, "-version"], capture_output=True, stdin=subprocess.DEVNULL, timeout=120,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).returncode == 0:
                return path
        except (OSError, subprocess.TimeoutExpired):
            pass
    return ""


def path_with_it():
    """PATH with that FFmpeg first, for code that starts plain "ffmpeg"."""
    found = find()
    return os.pathsep.join([os.path.dirname(found)] * bool(found) + [os.environ.get("PATH", "")])
