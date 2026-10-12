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
    for path in sorted((ROOT / "tests" / "ui").glob("*.test.cjs")):
        result = subprocess.run(["node", str(path)], cwd=ROOT)
        failed = failed or result.returncode != 0
    return int(failed)

if __name__ == "__main__":
    raise SystemExit(main())
