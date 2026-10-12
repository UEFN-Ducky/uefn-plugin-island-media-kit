import sys as _sys, types as _types
from pathlib import Path as _Path
if "imk_runtime" not in _sys.modules:
    _pkg = _types.ModuleType("imk_runtime")
    _pkg.__path__ = [str(_Path(__file__).resolve().parents[2] / "backend")]
    _sys.modules["imk_runtime"] = _pkg
"""Frozen Canvas text metrics and exact bundled-face regression checks."""
import unittest
from imk_runtime.edit.export_text import layout, font_resources, raster_text, _line_face
from imk_runtime.render.context import font_bundles

class TextTests(unittest.TestCase):
    def context(self, lines):
        return dict(text_metrics=[dict(clip_id="title",lines=[
            dict(width=100,actualBoundingBoxLeft=50,actualBoundingBoxRight=50,
                 actualBoundingBoxAscent=20,actualBoundingBoxDescent=10) for _ in lines])],
            colors={"bg":[0,0,0,1],"fg-inverse":[255,255,255,1]})

    def test_blank_lines_and_alignment(self):
        for align in ("left","center","right"):
            c=dict(id="title",text="Title\n\nEnd",size=56,align=align)
            plan=layout(c,self.context([1,2,3]),1280,720)
            self.assertEqual(len(plan["lines"]),3)
            self.assertEqual(plan["lines"][1]["text"],"")
            self.assertAlmostEqual(plan["lines"][1]["y"],360)
            self.assertEqual(plan["lines"][0]["width"],100)
            dx={"left":50,"center":0,"right":-50}[align]
            self.assertEqual(plan["lines"][0]["center_x"],plan["lines"][0]["x"]+dx)

    def test_missing_metrics_and_glyphs_fail(self):
        with self.assertRaises(ValueError): layout(dict(id="title",text="A"),dict(text_metrics=[]),1280,720)
        with self.assertRaises(ValueError): _line_face("A",[])
        faces=[dict(codepoints={65},id="first"),dict(codepoints={65},id="last")]
        self.assertEqual(_line_face("A",faces)["id"],"last")

    def test_runtime_without_fonttools(self):
        import builtins
        from unittest.mock import patch
        original=builtins.__import__
        def guarded(name,*args,**kwargs):
            if name.startswith("fontTools"):
                raise ModuleNotFoundError(name=name)
            return original(name,*args,**kwargs)
        with patch("builtins.__import__",side_effect=guarded):
            self.test_real_bundled_bold_raster()

    def test_variable_weight_changes_raster(self):
        from imk_runtime.edit.export_fonts import decode_faces,load_font
        faces=[f for b in font_bundles().values() for f in b["faces"]
               if f["family"]=="Geist" and int(f["weight"])==800]
        ctx=dict(fonts=[dict(family="Geist",weight=800,style="normal",
            resource_ids=list(dict.fromkeys(f["id"] for f in faces)))])
        face=decode_faces(ctx,dict(font="Geist",weight=800))[-1]
        bold=load_font(face,56)
        regular=load_font(dict(face,weight=400),56)
        self.assertNotEqual(bytes(bold.getmask("Title")),bytes(regular.getmask("Title")))

    def test_real_bundled_bold_raster(self):
        c=dict(id="title",text="Title Привет",font="Geist",weight=800,size=56)
        ctx=self.context([1])
        bundles=font_bundles()
        faces=[face for bundle in bundles.values() for face in bundle["faces"]
               if face["family"]=="Geist" and int(face["weight"])==800 and face["style"]=="normal"]
        self.assertTrue(faces)
        ctx["fonts"]=[dict(family="Geist",weight=800,style="normal",
                          resource_ids=list(dict.fromkeys(face["id"] for face in faces)))]
        resources=font_resources(ctx,c)
        self.assertTrue(all(row["bytes"][:4]==b"wOF2" for row in resources))
        image,plan,identities=raster_text(c,ctx,1280,720)
        self.assertEqual(image.size,(1280,720))
        self.assertIsNotNone(image.getchannel("A").getbbox())
        self.assertTrue(identities)
        self.assertTrue(set(identities)<={row["sha256"] for row in resources})
        self.assertEqual(plan["weight"],800)

class ZoomTests(unittest.TestCase):
    def test_real_font_animation_resources(self):
        import tempfile
        import hashlib
        from pathlib import Path
        from unittest.mock import patch
        from PIL import Image
        from imk_runtime.edit.export_text import prepare_text_resources
        c=dict(id="title",kind="text",text="Title Привет",font="Geist",weight=800,
               size=56,effect="crash",start=0,**{"in":0,"out":1,"speed":2})
        ctx=TextTests().context([1])
        ctx["fonts"]=[dict(family="Geist",weight=800,style="normal",resource_ids=
            list(dict.fromkeys(f["id"] for b in font_bundles().values() for f in b["faces"]
            if f["family"]=="Geist" and int(f["weight"])==800 and f["style"]=="normal")))]
        request=dict(sequence=dict(clips=[c]),render_context=ctx,
                     output=dict(width=320,height=180,fps="8"),
                     range=dict(start=.125,duration=.25))
        with tempfile.TemporaryDirectory() as folder:
            with patch("imk_runtime.render.context.canonicalize",return_value=ctx):
                result=prepare_text_resources(request,folder)
            resource=result["resources"]["title"]
            frames=resource["animation"]["frames"]
            self.assertEqual(len(frames),2)
            self.assertEqual([f["local"] for f in frames],[.125,.25])
            self.assertEqual([f["zoom"] for f in frames],[1.2625,1.3])
            self.assertNotEqual(frames[0]["sha256"],frames[1]["sha256"])
            for frame in frames:
                path=Path(frame["path"])
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),frame["sha256"])
                with Image.open(path) as image:
                    self.assertEqual(image.mode,"RGBA")
                    self.assertIsNotNone(image.getchannel("A").getbbox())
            self.assertFalse(result["observations"][0]["static_zoom"])


    def test_panel_zoom_clock(self):
        from imk_runtime.edit.export_text import text_zoom
        self.assertEqual(text_zoom(dict(effect="crash"),0),1)
        self.assertAlmostEqual(text_zoom(dict(effect="crash"),.125),1.2625)
        self.assertEqual(text_zoom(dict(effect="crash"),.25),1.3)
        self.assertAlmostEqual(text_zoom(dict(effect="slow",speed=4),2),1.07)
        c=dict(id="title",text="A",outline=2)
        ctx=TextTests().context([1])
        a=layout(c,ctx,1280,720)
        b=layout(c,ctx,1280,720,1.3)
        self.assertAlmostEqual(b["size"],a["size"]*1.3)
        self.assertEqual(b["outline_width"],a["outline_width"])

if __name__=="__main__": unittest.main()
