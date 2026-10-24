import sys as _sys, types as _types
from pathlib import Path as _Path
if "imk_runtime" not in _sys.modules:
    _pkg = _types.ModuleType("imk_runtime")
    _pkg.__path__ = [str(_Path(__file__).resolve().parents[2] / "backend")]
    _sys.modules["imk_runtime"] = _pkg
"""Real Chromium parity and cross-thread/cancellation regression checks."""
import base64,io,json,threading,time,unittest
from pathlib import Path
from PIL import Image,ImageChops
from imk_runtime.edit.export_text import raster_text

class CanvasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture=json.loads((Path(__file__).parents[2]/"tests/assets/fixtures/text-parity-golden.json").read_text())
        cls.request=cls.fixture["request"]
        cls.clips=[c for c in cls.request["sequence"]["clips"] if c.get("kind")=="text"]
    def test_full_frame_canvas_golden(self):
        ctx=self.request["render_context"]
        golden=Image.open(io.BytesIO(base64.b64decode(self.fixture["png"]["b64"]))).convert("RGB")
        canvas=Image.new("RGBA",golden.size,tuple(ctx["colors"]["bg"][:3])+(255,))
        for lane in reversed(self.request["sequence"]["lanes"]):
            for c in self.clips:
                if c["track"]==lane["id"]:
                    image,_,_=raster_text(c,ctx,*golden.size)
                    canvas.alpha_composite(image)
        histogram=ImageChops.difference(canvas.convert("RGB"),golden).histogram()
        hist=[sum(histogram[c*256+i] for c in range(3)) for i in range(256)]
        n=golden.width*golden.height*3
        mae=sum(i*count for i,count in enumerate(hist))/n
        cumulative=0
        for p99,count in enumerate(hist):
            cumulative+=count
            if cumulative>=.99*n:break
        self.assertLessEqual(mae,2)
        self.assertLessEqual(p99,8)
        print("Canvas full-frame parity:",mae,p99,flush=True)
    def test_worker_thread_without_gui(self):
        output={}
        def work():
            try:output["image"]=raster_text(self.clips[0],self.request["render_context"],1280,720)[0]
            except BaseException as exc:output["error"]=exc
        worker=threading.Thread(target=work)
        worker.start();deadline=time.monotonic()+10
        while worker.is_alive() and time.monotonic()<deadline:
            time.sleep(.005)
        worker.join(.1)
        self.assertFalse(worker.is_alive())
        self.assertNotIn("error",output)
        self.assertEqual(output["image"].size,(1280,720))
    def test_cancel_before_process(self):
        with self.assertRaises(InterruptedError):
            raster_text(self.clips[0],self.request["render_context"],1280,720,cancel=lambda:True)

if __name__=="__main__":unittest.main()
