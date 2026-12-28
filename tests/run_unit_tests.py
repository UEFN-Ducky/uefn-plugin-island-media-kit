"""Run relocated regression suites against unchanged runtime modules."""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
def main():
    failed = False
    for folder in ("automation", "contracts", "edit", "gateway", "media", "render"):
        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join((str(ROOT / "tests" / folder), str(ROOT / "backend" / folder), env.get("PYTHONPATH", "")))
        result = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(ROOT / "tests" / folder), "-p", "test_*.py"], cwd=ROOT, env=env)
        failed = failed or result.returncode != 0
    # Studio suites: their tests set up their own import paths.
    for start, pattern in (("tests/capture", "test_*.py"), ("tests/studio", "test_*.py"), ("backend/motion/tests", "test_*.py"),
                           ("backend/music", "test_music.py"), ("backend/limits", "test_limits.py")):
        result = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(ROOT / start), "-p", pattern], cwd=ROOT)
        failed = failed or result.returncode != 0
    for path in sorted((ROOT / "tests" / "ui").glob("*.test.cjs")):
        result = subprocess.run(["node", str(path)], cwd=ROOT)
        failed = failed or result.returncode != 0
    # The real panel in a hidden Edge, where Playwright is installed.
    try:
        import playwright  # noqa: F401
    except ImportError:
        print("SKIP panel-speed.browser.py: no Playwright")
    else:
        result = subprocess.run([sys.executable, str(ROOT / "tests" / "ui" / "panel-speed.browser.py")], cwd=ROOT)
        failed = failed or result.returncode != 0
    return int(failed)

if __name__ == "__main__":
    raise SystemExit(main())
