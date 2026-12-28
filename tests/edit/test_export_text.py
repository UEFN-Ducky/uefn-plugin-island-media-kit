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

class DrawOnceTests(unittest.TestCase):
    """Titles are drawn together and moved as pictures: how often Edge starts, and what comes out."""
    def request(self, clips, width=640, height=360, fps="30", duration=1.):
        ctx=TextTests().context([1])
        ctx["text_metrics"]=[dict(ctx["text_metrics"][0],clip_id=c["id"]) for c in clips]
        ctx["fonts"]=[dict(family="Geist",weight=800,style="normal",resource_ids=
            list(dict.fromkeys(f["id"] for b in font_bundles().values() for f in b["faces"]
            if f["family"]=="Geist" and int(f["weight"])==800 and f["style"]=="normal")))]
        return dict(sequence=dict(clips=clips),render_context=ctx,
            output=dict(width=width,height=height,fps=fps),range=dict(start=0.,duration=duration))

    def clip(self, i, **more):
        return dict(dict(id="t%d"%i,kind="text",text="Title %d"%i,font="Geist",weight=800,size=56,
            start=0,speed=1,**{"in":0,"out":1}),**more)

    def prepare(self, request, folder, cancel=None):
        """The resources and how often Edge started for them."""
        from unittest.mock import patch
        from imk_runtime.edit import export_canvas
        from imk_runtime.edit.export_text import prepare_text_resources
        with patch("imk_runtime.render.context.canonicalize",return_value=request["render_context"]), \
             patch.object(export_canvas,"_run",wraps=export_canvas._run) as run:
            return prepare_text_resources(request,folder,cancel)["resources"],run.call_count

    def test_twenty_titles_start_edge_once(self):
        import tempfile
        clips=[self.clip(i,effect=("none","crash","slow")[i%3],outline=(0,2)[i%2]) for i in range(20)]
        with tempfile.TemporaryDirectory() as folder:
            made,starts=self.prepare(self.request(clips),folder)
            self.assertEqual((len(made),starts),(20,1))
            again,starts=self.prepare(self.request(clips),folder)
            self.assertEqual(starts,0)
            self.assertEqual(again,made)
            changed=clips[:-1]+[dict(clips[-1],text="New words")]
            self.assertEqual(self.prepare(self.request(changed),folder)[1],1)

    def test_damaged_drawing_is_drawn_again(self):
        import tempfile
        from pathlib import Path
        request=self.request([self.clip(0)])
        with tempfile.TemporaryDirectory() as folder:
            made,_=self.prepare(request,folder)
            stored=next(Path(folder).glob("title-*.layer"))
            stored.write_bytes(stored.read_bytes()[:-9])
            again,starts=self.prepare(request,folder)
            self.assertEqual((again,starts),(made,1))

    def test_big_drawings_continue_in_the_next_run(self):
        import tempfile
        from unittest.mock import patch
        from imk_runtime.edit import export_canvas
        with tempfile.TemporaryDirectory() as folder, patch.object(export_canvas,"MAX_RUN_BYTES",1):
            made,starts=self.prepare(self.request([self.clip(i) for i in range(3)]),folder)
        self.assertEqual((len(made),starts),(3,3))

    def test_moved_picture_matches_a_fresh_drawing(self):
        import tempfile
        from PIL import Image,ImageChops,ImageStat
        from imk_runtime.edit.export_canvas import draw_titles,place,title_spec
        # Canvas rounds the baseline of small upright text to whole pixels, a moved picture does
        # not: those may sit half a pixel apart vertically. Rotated and large text is not rounded.
        looks=[(dict(),True),(dict(outline=4,rot=12),False),(dict(bg="#224466",align="left",ty=.8),True),
               (dict(glow=True,color="#FFD400",x=20,y=-10),True),(dict(size=300,text="WIDE TITLE",outline=6),False)]
        clips=[self.clip(i,effect="crash",**look) for i,(look,_) in enumerate(looks)]
        request=self.request(clips,1280,720,duration=.2)
        def flat(image):
            return Image.alpha_composite(Image.new("RGBA",image.size,(40,40,40,255)),image.convert("RGBA")).convert("L")
        with tempfile.TemporaryDirectory() as folder:
            made,_=self.prepare(request,folder)
            pairs=[(clip,rounded,frame,title_spec(clip,request["render_context"],1280,720,frame["zoom"]))
                   for clip,(_,rounded) in zip(clips,looks)
                   for frame in made[clip["id"]]["animation"]["frames"][:4:3]]
            layers=draw_titles([spec for *_,spec in pairs])
            for clip,rounded,frame,spec in pairs:
                layer=layers[spec["key"]]
                fresh=place(layer.image(),layer,spec,spec["zoom"],1280,720)
                ink=fresh.getchannel("A").point(lambda a:255 if a else 0)
                with Image.open(frame["path"]) as image:
                    moved,drawn=flat(image),flat(fresh)
                def off(dx,dy):
                    return ImageStat.Stat(ImageChops.difference(ImageChops.offset(moved,dx,dy),drawn),ink).mean[0]
                with self.subTest(clip=clip["id"],zoom=frame["zoom"]):
                    self.assertLess(off(0,0),10 if rounded else 5)
                    for step in [(1,0),(-1,0)]+([] if rounded else [(0,1),(0,-1)]):
                        self.assertLess(off(0,0),off(*step))

    def test_steps(self):
        from imk_runtime.edit.export_text import title_steps
        self.assertEqual(title_steps([1.,1.2,1.3,1.3],0),[(1.3,[1.3,1.2,1.])])
        zooms=[1+.001*i for i in range(200)]
        steps=title_steps(zooms,12)
        self.assertEqual(sorted(z for _,made in steps for z in made),zooms)
        self.assertTrue(all(12/2*(1-z/drawn)<=.1251 for drawn,made in steps for z in made))

    def test_cancel(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder, self.assertRaises(InterruptedError):
            self.prepare(self.request([self.clip(0)]),folder,cancel=lambda:True)

if __name__=="__main__": unittest.main()
