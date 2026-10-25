"""Every process the backend starts hides its console window (CREATE_NO_WINDOW); a missing flag
flashes a black ffmpeg window over the person's screen on Windows."""
import ast
import unittest
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
CALLS = {"Popen", "run", "call", "check_call", "check_output"}


class NoConsoleWindows(unittest.TestCase):
    def test_every_subprocess_call_passes_creationflags(self):
        missing = []
        for path in BACKEND.rglob("*.py"):
            if "tests" in path.parts:
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                func = getattr(node, "func", None)
                if (isinstance(node, ast.Call) and isinstance(func, ast.Attribute) and func.attr in CALLS
                        and isinstance(func.value, ast.Name) and func.value.id == "subprocess"):
                    keywords = {k.arg for k in node.keywords}
                    if "creationflags" not in keywords and None not in keywords:  # None: **flags
                        missing.append("%s:%d" % (path.relative_to(BACKEND), node.lineno))
        self.assertEqual(missing, [], "subprocess calls without creationflags")


if __name__ == "__main__":
    unittest.main()
