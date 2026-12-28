"""Run every test: all Python tests in one run, as a release does, then the panel's."""
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import working_ffmpeg  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def main():
    # Many tests take the FFmpeg on PATH; the one there may not start.
    os.environ["PATH"] = working_ffmpeg.path_with_it()
    # One process for tests/, backend/ and scripts/: a test that leaves something behind for the next one shows up here.
    commands = [[sys.executable, "-m", "pytest", "-q"]]
    ui = ROOT / "tests" / "ui"
    commands += [["node", str(path)] for path in sorted(ui.glob("*.test.cjs"))]
    # The real panel in a hidden Edge, where Playwright is installed.
    try:
        import playwright  # noqa: F401
    except ImportError:
        print("SKIP the *.browser.py tests: no Playwright")
    else:
        commands += [[sys.executable, str(path)] for path in sorted(ui.glob("*.browser.py"))]
    failed = []
    for command in commands:
        if subprocess.run(command, cwd=ROOT).returncode:
            failed.append(Path(command[-1]).name if len(command) == 2 else "pytest")
    print("FAILED: " + ", ".join(failed) if failed else "All passed")
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
