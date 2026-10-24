"""Real bundled FFmpeg file-option and Windows argv regression."""
import importlib, subprocess, tempfile, unittest
from pathlib import Path
from test_effects_blends import EXE, ROOT, graphmod
files=importlib.import_module("render_checks.render.graph_file")
import json
class GraphFileTests(unittest.TestCase):
    def test_lifetime_success_failure_and_cancellation(self):
        for outcome in (None, RuntimeError, InterruptedError):
            with self.subTest(outcome=outcome), tempfile.TemporaryDirectory() as folder:
                path = None
                try:
                    with files.managed_graph("null", folder) as path:
                        self.assertEqual(path.read_text(), "null")
                        if outcome:
                            raise outcome("consumer ended")
                except (RuntimeError, InterruptedError):
                    pass
                self.assertIsNotNone(path)
                self.assertFalse(path.exists())

    def test_exact_fixture_argv(self):
        request=json.loads((ROOT/"tests/assets/fixtures/long-graph-request.json").read_text())
        plan=graphmod.compile_graph(request,{m["id"]:"original.avi" for m in request["media"]})
        graph=plan["filter_complex"]
        inline=[EXE,*plan["input_arguments"],"-filter_complex",graph]
        self.assertGreater(len(subprocess.list2cmdline(inline)),32767)
        with tempfile.TemporaryDirectory() as folder:
            path=files.write_graph(graph,folder)
            try:
                self.assertEqual(path.read_text(encoding="utf-8"),graph)
                argv=[EXE,*plan["input_arguments"],*files.graph_arguments(path)]
                length=len(subprocess.list2cmdline(argv))
                self.assertLess(length,32767)
                print(json.dumps(dict(filter_characters=len(graph),inline_characters=len(subprocess.list2cmdline(inline)),file_argv_characters=length)))
            finally: path.unlink()
            self.assertFalse(path.exists())
    def test_real_long_graph_executes(self):
        graph=" " * 70000 + "color=c=red:s=16x16:r=1:d=1[out]"
        with tempfile.TemporaryDirectory() as folder:
            path=files.write_graph(graph,folder)
            try:
                result=subprocess.run([EXE,"-v","error",*files.graph_arguments(path),
                    "-map","[out]","-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","pipe:1"],
                    capture_output=True,timeout=60)
                self.assertEqual(result.returncode,0,result.stderr.decode(errors="replace"))
                self.assertEqual(len(result.stdout),16*16*3)
                self.assertGreater(result.stdout[0],200)
            finally: path.unlink()
if __name__=="__main__": unittest.main()
