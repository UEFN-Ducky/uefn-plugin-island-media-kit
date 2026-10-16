"""Native still thumbnail regression on the managed runtime."""
import importlib
import sys
from pathlib import Path
import types
import subprocess
ROOT = Path(__file__).resolve().parents[2]
pkg = types.ModuleType("still_checks")
pkg.__path__ = [str(ROOT / "backend")]
sys.modules["still_checks"] = pkg
linked = importlib.import_module("still_checks.media.linked")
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
    raise RuntimeError("Managed runtime unavailable")
path = sys.argv[1]
argv = linked.thumbnail_command(pair[0], path, 5, 0, image=True)
assert "-ss" not in argv
video = linked.thumbnail_command(pair[0], path, 20, 3)
assert video[video.index("-ss")+1] == "7.5"
r = subprocess.run(argv, capture_output=True, timeout=30)
print("exit", r.returncode, "bytes", len(r.stdout), "diagnostic", r.stderr.decode(errors="replace")[:1500])
sys.exit(r.returncode or (0 if r.stdout.startswith(b"\x89PNG") else 1))
