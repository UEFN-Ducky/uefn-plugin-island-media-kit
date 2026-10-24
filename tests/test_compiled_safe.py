"""Code that only works uncompiled. The Store ships the backend compiled with Nuitka, where a
comprehension runs as its own function: ``locals()`` inside it is empty. 0.1.19 failed to load
for everyone with KeyError 'imk_limits_get' from ``{n: locals()[n] for n in NAMES}``."""

import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
LOCALS_IN_COMPREHENSION = re.compile(r"[\[{(].*(locals\(\).*\bfor\b|\bfor\b.*locals\(\))")


def test_no_locals_inside_a_comprehension():
    hits = [f"{p.relative_to(BACKEND)}:{i}" for p in BACKEND.rglob("*.py") if "tests" not in p.parts
            for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
            if LOCALS_IN_COMPREHENSION.search(line)]
    assert not hits, "locals() inside a comprehension breaks the compiled build: " + ", ".join(hits)
