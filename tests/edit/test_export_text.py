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
        ctx["text_metrics"]=[dict(ctx["text_metrics"][0],clip_id=c["id"],lines=ctx["text_metrics"][0]["lines"]*(c["text"].count("\n")+1)) for c in clips]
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

    def test_a_stuck_edge_ends_with_its_own_message(self):
        import subprocess,sys
        from unittest.mock import patch
        from imk_runtime.edit import export_canvas
        def stuck(self,timeout=None):
            raise subprocess.TimeoutExpired("edge",timeout)
        with patch.object(subprocess.Popen,"wait",stuck), self.assertRaisesRegex(InterruptedError,"timed out"):
            export_canvas._run([sys.executable,"-c","import time;time.sleep(5)"],None,timeout=.2)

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

def small_font(name="Block Test",fstype=0):
    """A real font of our own: every letter is a full block, so its pixels can be counted."""
    import io
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    font=FontBuilder(1000,isTTF=True)
    letters=[chr(c) for c in range(65,91)]
    order=[".notdef","space"]+letters
    font.setupGlyphOrder(order)
    font.setupCharacterMap({32:"space",**{ord(c):c for c in letters}})
    def block():
        pen=TTGlyphPen(None)
        pen.moveTo((0,0));pen.lineTo((0,700));pen.lineTo((600,700));pen.lineTo((600,0));pen.closePath()
        return pen.glyph()
    font.setupGlyf({n:TTGlyphPen(None).glyph() if n=="space" else block() for n in order})
    font.setupHorizontalMetrics({n:(700,0) for n in order})
    font.setupHorizontalHeader(ascent=800,descent=-200)
    font.setupNameTable(dict(familyName=name,styleName="Regular",licenseDescription="Test licence"))
    font.setupOS2(sTypoAscender=800,fsType=fstype)
    font.setupPost()
    out=io.BytesIO()
    font.save(out)
    return out.getvalue()


class StyleTests(DrawOnceTests):
    """Any font, color, gradient, shadow, spacing and moving words, drawn by the panel's own painter."""
    test_twenty_titles_start_edge_once=test_damaged_drawing_is_drawn_again=test_big_drawings_continue_in_the_next_run=None
    test_moved_picture_matches_a_fresh_drawing=test_a_stuck_edge_ends_with_its_own_message=test_steps=test_cancel=None

    def setUp(self):
        import tempfile
        from types import SimpleNamespace
        from imk_runtime import text
        self.folder=tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.saved={}
        data=SimpleNamespace(get=self.saved.get,put=self.saved.__setitem__)
        self.tools=text.build(SimpleNamespace(data=data,local_dir=lambda name="":self.folder.name+"/"+name),None,{})

    def draw(self, *clips, **request):
        """The first frame of each title (every frame of a moving one) as pictures."""
        import tempfile
        from PIL import Image
        with tempfile.TemporaryDirectory() as folder:
            made,self.starts=self.prepare(self.request(list(clips),**request),folder)
            def load(row):
                with Image.open(row["path"]) as image:return image.convert("RGBA")
            return [[load(f) for f in made[c["id"]]["animation"]["frames"]] if made[c["id"]].get("animation") else load(made[c["id"]]) for c in clips]

    @staticmethod
    def ink(image, color, near=12):
        """How many pixels are this color, and the box around them."""
        import re
        want=[int(v,16) for v in re.findall("..",color.strip("#"))[:3]]
        rows=[(x,y) for y in range(image.height) for x in range(image.width)
              if (p:=image.getpixel((x,y)))[3]>250 and all(abs(a-b)<=near for a,b in zip(p,want))]
        if not rows:return 0,None
        xs,ys=[r[0] for r in rows],[r[1] for r in rows]
        return len(rows),(min(xs),min(ys),max(xs)+1,max(ys)+1)

    def font(self, **more):
        import base64
        raw=small_font(**more)
        done=self.tools["imk_text_font_upload"](name="block.ttf",part=0,parts=1,upload_id="a",b64=base64.b64encode(raw).decode())
        self.assertTrue(done["ok"],done)
        return done

    def test_a_font_of_this_pc_exports_with_a_dark_outline(self):
        font=self.font()["font"]
        self.assertEqual((font["name"],font["licence"],font["restricted"]),("Block Test","Test licence",False))
        no_shadow=[dict(x=0,y=0,blur=0,color="#00000000")]
        clip=self.clip(0,text="AB",size=100,color="#FFD400",outline=4,outlineColor="#101820",shadows=no_shadow,
                       fontFile=dict(sha256=font["sha256"],name="Block Test",style="Regular"))
        image,=self.draw(clip)
        count,box=self.ink(image,"#FFD400")
        # 640x360 is half of 720 lines: letters 50 px high, blocks of 30 x 35, the outline covers 2 px of each side.
        self.assertAlmostEqual(count,2*30*35,delta=260)
        self.assertAlmostEqual(box[2]-box[0],65,delta=2)
        self.assertGreater(self.ink(image,"#101820")[0],200)

    def test_missing_font_says_which(self):
        clip=self.clip(0,fontFile=dict(sha256="a"*64,name="Lost Sans",style=""))
        with self.assertRaisesRegex(ValueError,'"Lost Sans" is not on this PC'):self.draw(clip)

    def test_gradient_spacing_shadow_and_background(self):
        font=self.font()["font"]
        block=dict(fontFile=dict(sha256=font["sha256"],name="Block Test",style=""),size=100,shadows=[dict(x=0,y=0,blur=0,color="#00000000")])
        across,wide,tall,shade,back=self.draw(
            self.clip(0,text="A",gradient=dict(angle=0,stops=[[0,"#FF0000"],[1,"#0000FF"]]),**block),
            self.clip(1,text="AA",tracking=1,color="#FFD400",**block),
            self.clip(2,text="A\nA",leading=2,color="#FFD400",**block),
            self.clip(3,text="A",color="#FFD400",**dict(block,shadows=[dict(x=100,y=0,blur=0,color="#00FF00"),dict(x=0,y=120,blur=0,color="#FF00FF")])),
            self.clip(4,text="A",color="#FFD400",bg="#FF0000",bgPad=1,bgRadius=0,**block))
        self.assertEqual(self.starts,1)
        box=across.getbbox()
        y=(box[1]+box[3])//2
        left,right=across.getpixel((box[0]+2,y)),across.getpixel((box[2]-3,y))
        self.assertGreater(left[0],200);self.assertGreater(right[2],150);self.assertLess(right[0],110)
        self.assertAlmostEqual(self.ink(wide,"#FFD400")[1][2]-self.ink(wide,"#FFD400")[1][0],35+50+30,delta=2)
        self.assertAlmostEqual(self.ink(tall,"#FFD400")[1][3]-self.ink(tall,"#FFD400")[1][1],100+35,delta=2)
        main,first,second=(self.ink(shade,c) for c in ("#FFD400","#00FF00","#FF00FF"))
        self.assertAlmostEqual(first[1][0]-main[1][0],50,delta=1)
        self.assertAlmostEqual(second[1][1]-main[1][1],60,delta=1)
        red=self.ink(back,"#FF0000")[1]
        self.assertAlmostEqual(red[2]-red[0],35+100,delta=2)

    def test_moving_words(self):
        font=self.font()["font"]
        block=dict(fontFile=dict(sha256=font["sha256"],name="Block Test",style=""),size=60,color="#FFD400",shadows=[dict(x=0,y=0,blur=0,color="#00000000")])
        kinds=("typewriter","highlight","bounce","slide","reveal","tracking")
        clips=[self.clip(i,text="AB CD",**block,tanim=dict(kind=k,by="letter" if k=="typewriter" else "word",dur=.5,color="#00FF00")) for i,k in enumerate(kinds)]
        still=self.clip(9,text="AB CD",**block)
        *moving,rest=self.draw(*clips,still,fps="8")
        self.assertEqual(self.starts,1)
        full=self.ink(rest,"#FFD400")[0]
        for kind,frames in zip(kinds,moving):
            with self.subTest(kind):
                self.assertEqual(len(frames),8)
                if kind=="highlight":
                    self.assertAlmostEqual(self.ink(frames[0],"#00FF00")[0],full/2,delta=40)
                    self.assertLess(self.ink(frames[0],"#00FF00")[1][0],self.ink(frames[7],"#00FF00")[1][0])
                    continue
                self.assertLess(self.ink(frames[0],"#FFD400")[0],full*.6)
                self.assertEqual(frames[7].tobytes(),rest.tobytes())
        self.assertAlmostEqual(self.ink(moving[0][2],"#FFD400")[0],full/2,delta=40)

    def test_counter_and_leaving(self):
        clip=self.clip(0,text="1,200 likes",tanim=dict(kind="counter",dur=.5,out=True))
        same=self.clip(1,text="1,200 likes",tracking=.0001)
        frames,rest=self.draw(clip,same,fps="8")
        self.assertNotEqual(frames[0].tobytes(),frames[2].tobytes())
        self.assertEqual(frames[1].tobytes(),frames[7].tobytes(),"it leaves the way it came")
        self.assertIsNotNone(frames[4].getbbox())

    def test_painter_draws_a_plain_title_like_before(self):
        from PIL import Image,ImageChops,ImageStat
        looks=[dict(),dict(outline=4,rot=12),dict(bg="#224466",align="left"),dict(glow=True,color="#FFD400",align="right",x=-5)]
        pairs=[self.clip(i*2+j,text="Hello",**look,**extra) for i,look in enumerate(looks) for j,extra in enumerate((dict(),dict(tracking=.00001)))]
        images=self.draw(*pairs,width=1280,height=720)
        for i in range(len(looks)):
            flat=[Image.alpha_composite(Image.new("RGBA",m.size,(90,90,90,255)),m).convert("RGB") for m in images[i*2:i*2+2]]
            with self.subTest(looks[i]):
                self.assertLess(max(ImageStat.Stat(ImageChops.difference(*flat)).mean),.35)

    def test_moment_is_the_same_in_the_panel(self):
        import json,shutil,subprocess
        from imk_runtime.edit.export_text import moment
        node=shutil.which("node")
        if not node:self.skipTest("no node")
        cases=[(dict(text="one two  three",tanim=dict(kind=k,dur=d,out=o)),p/8,L) for k in ("highlight","slide") for d in (.5,3) for o in (False,True) for L in (1,2.5) for p in range(int(L*8))]
        code="const w={};new Function('window',require('fs').readFileSync(process.argv[1],'utf8'))(w);const c=JSON.parse(require('fs').readFileSync(0,'utf8'));console.log(JSON.stringify([c.map(a=>w.IMKText.moment(...a)),w.IMKText.counted('1,200 and 3.50',.5)]))"
        done=subprocess.run([node,"-e",code,str(_Path(__file__).resolve().parents[2]/"ui/text.js")],input=json.dumps(cases),capture_output=True,text=True,check=True)
        got,counted=json.loads(done.stdout)
        self.assertEqual(counted,"600 and 1.75")
        for (clip,p,length),value in zip(cases,got):
            mine=moment(clip,p,length)
            self.assertEqual(mine is None,value is None)
            if mine is not None:self.assertAlmostEqual(mine,value)

    def test_fields_are_checked(self):
        from imk_runtime.edit import timeline
        state=dict(lanes=[dict(id="V1",main=True)],media=[],clips=[dict(id="a",kind="text",track="V1",start=0,speed=1,**{"in":0,"out":2})])
        timeline.clip_patch(state,"a",dict(gradient=dict(stops=[[1,"#fff"],[0,"#FFD40080"]]),tracking=.1,shadows=[dict(blur=4,color="rgba(0,0,0,0.5)")],tanim=dict(kind="slide")))
        clip=state["clips"][0]
        self.assertEqual(clip["gradient"],dict(stops=[[0,"#FFD40080"],[1,"#fff"]],angle=90))
        self.assertEqual(clip["tanim"],dict(kind="slide",by="word",dur=1))
        timeline.clip_patch(state,"a",dict(gradient=None,tracking=0,shadows=[],tanim=None))
        self.assertFalse({"gradient","tracking","shadows","tanim"}&set(clip))
        for bad in (dict(gradient=dict(stops=[[0,"#fff"]])),dict(shadows=[dict(color="url(x)")]),dict(fontFile=dict(sha256="../x")),
                    dict(tanim=dict(kind="explode")),dict(tracking=99),dict(outlineJoin="wavy")):
            with self.assertRaises(ValueError,msg=str(bad)):timeline.clip_patch(state,"a",bad)

    def test_fonts_and_palettes(self):
        from pathlib import Path
        path=Path(self.folder.name)/"mine.ttf"
        path.write_bytes(small_font("Mine",fstype=2))
        done=self.tools["imk_text_font_add"](path=str(path),licence="Bought by us")
        self.assertTrue(done["font"]["restricted"])
        self.assertEqual(done["font"]["licence"],"Bought by us")
        self.assertIn("may not be embedded",done["note"])
        sha=done["font"]["sha256"]
        self.assertEqual([f["name"] for f in self.tools["imk_text_fonts"](installed=False)["added"]],["Mine"])
        data=self.tools["imk_text_font_data"](sha256=sha)
        self.assertEqual((data["ok"],data["parts"]),(True,1))
        self.assertTrue(self.tools["imk_text_font_remove"](sha256=sha)["ok"])
        self.assertEqual(self.tools["imk_text_font_data"](sha256=sha)["code"],"text_font_missing")
        path.write_bytes(b"not a font at all")
        self.assertFalse(self.tools["imk_text_font_add"](path=str(path))["ok"])
        self.assertFalse(self.tools["imk_text_font_upload"](name="x",part=1,parts=2,upload_id="z",b64="")["ok"])
        saved=self.tools["imk_text_palettes"](name="Island",colors=["#FFD400","#101820"])
        self.assertEqual(saved["palettes"],[dict(name="Island",colors=["#FFD400","#101820"])])
        self.assertFalse(self.tools["imk_text_palettes"](name="Bad",colors=["nope"])["ok"])
        self.assertEqual(self.tools["imk_text_palettes"](name="Island",remove=True)["palettes"],[])

if __name__=="__main__": unittest.main()
