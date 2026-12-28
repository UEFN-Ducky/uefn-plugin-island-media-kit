"""Frozen geometry transform regression checks."""
import json, copy, importlib, math, re, subprocess, unittest
import numpy as np
from test_effects_blends import EXE, ROOT, graphmod, n
geometry=importlib.import_module("render_checks.render.geometry")

class GeometryTests(unittest.TestCase):
    def compile(self, **fields):
        request=json.loads((ROOT/"tests/assets/fixtures/remaining-segment-job-geometry.json").read_text())["job"]["request"]
        request=copy.deepcopy(request)
        clip=next(c for c in request["sequence"]["clips"] if c["id"]=="proof-29")
        clip.update(fields)
        return graphmod.compile_graph(request,{m["id"]:"verified-original.png" for m in request["media"]})["filter_complex"]
    def turned(self, graph):
        ow,oh=map(int,re.search(r"rotate=a=[-\d.]+:ow=(\d+):oh=(\d+)",graph).groups())
        x,y=map(float,re.search(r"overlay=x='\(W-w\)/2\+(-?[\d.]+)':y='\(H-h\)/2\+(-?[\d.]+)'",graph).groups())
        return ow,oh,x,y
    def test_fractional_translation_and_pixel_centers(self):
        graph=self.compile()
        self.assertNotIn("geq=",graph)
        ow,oh,x,y=self.turned(graph)
        # The box lies on whole pixels; the layer's centre inside it is at 793.6, 288 to a twentieth of a pixel.
        left,top=map(int,re.search(r"pad=iw\+\d+:ih\+\d+:(\d+):(\d+)",graph).groups())
        wide,high=map(int,re.search(r"pad=iw\+(\d+):ih\+(\d+)",graph).groups())
        angle=float(re.search(r"rotate=a=([-\d.]+)",graph).group(1))
        a,b=left-wide/2,top-high/2
        self.assertAlmostEqual(x+a*math.cos(angle)-b*math.sin(angle),153.6,delta=.05)
        self.assertAlmostEqual(y+a*math.sin(angle)+b*math.cos(angle),-72,delta=.05)
        self.assertEqual(((1280-ow)/2+x)%1,0)
        self.assertEqual(((720-oh)/2+y)%1,0)
    def test_flip_before_rotation(self):
        graph=self.compile()
        self.assertLess(graph.index("hflip"),graph.index("rotate="))
    def test_oversized_source_keeps_output_canvas(self):
        graph=self.compile(scale=2)
        ow,oh,x,y=self.turned(graph)
        # Never more than the frame shows around the layer's centre.
        self.assertTrue(1280+2*abs(x)<=ow<=1280+2*abs(x)+6,(ow,x))
        self.assertTrue(720+2*abs(y)<=oh<=720+2*abs(y)+6,(oh,y))
    def test_unrotated_path_preserved(self):
        graph=self.compile(rot=0)
        self.assertNotIn("geq=",graph)
        self.assertIn("overlay=x='(W-w)/2+153.6'",graph)
    def test_big_zoom_scales_only_what_the_frame_shows(self):
        graph=self.compile(rot=0,scale=10,flip=False)
        self.assertRegex(graph,r"crop=\d+:\d+:\d+:\d+:exact=1,scale=\d{2,4}:\d{2,4}:flags")
        self.assertNotIn("scale=12800",graph)
    def test_visible_part_lands_where_the_whole_layer_would(self):
        visible_part=graphmod.visible_part
        for flip in (False,True):
            for shift in (0,300,-450,5000):
                (cw,ch,cx,cy),(ow,oh),(sx,sy)=visible_part(1920,1080,12800,7200,1280,720,shift,-shift/2,flip)
                self.assertLess(ow*oh,12800*7200/40)
                k=12800/1920
                # The source pixel drawn at the frame's centre is the same as without the crop.
                whole=(12800/2-shift)/k
                part=(ow/2-(shift+sx))/k
                part=(cw-part if flip else part)+cx
                self.assertAlmostEqual(1920-whole if flip else whole,part,delta=.6)
    def test_strong_saturation_stays_inside_the_mixer(self):
        graph=self.compile(rot=0,sat=8)
        self.assertEqual(graph.count("colorchannelmixer"),self.compile(rot=0,sat=1).count("colorchannelmixer")+2)
        for value in re.findall(r"(?:rr|gg|bb)=(-?[\d.]+)",graph):
            self.assertLessEqual(abs(float(value)),2)
    def test_too_big_with_rotation_says_so(self):
        with self.assertRaisesRegex(Exception,"too big to export"):
            self.compile(rot=20,scale=10)

class MovingTests(unittest.TestCase):
    """What a shake or pan really does to a picture, wide and upright, against the numbers the preview uses."""
    def moved(self, effect, w, h, frames=20, local=.1, length=3.):
        bound=geometry.zoom_bound(effect,length); tw,th=round(w*bound),round(h*bound)
        view=geometry.zoom_filter(effect,local,bound,n,length=length,size=(tw,th),fps="30") or "null"
        x,y=geometry.drift(effect,"(t+"+n(local+1e-6)+")",length,w,h,n) or ("0","0")
        # Every pixel knows its place: red across, green down (in steps of two pixels).
        source="color=c=black:s=%dx%d:r=30:d=1,format=gbrap,geq=r='X/2':g='Y/2':b='255':a='255'"%(tw,th)
        raw=subprocess.run([EXE,"-v","error","-filter_complex",source+","+view+"[layer];color=c=black@0:s=%dx%d:r=30:d=1,format=rgba[canvas];[canvas][layer]overlay=x='floor((W-w)/2+%s+0.5)':y='floor((H-h)/2+%s+0.5)':format=auto[o]"%(w,h,x,y),"-map","[o]","-frames:v",str(frames),"-f","rawvideo","-pix_fmt","rgba","pipe:1"],capture_output=True,timeout=60)
        self.assertEqual(raw.returncode,0,raw.stderr.decode(errors="replace")[:500])
        return np.frombuffer(raw.stdout,np.uint8).reshape(frames,h,w,4).astype(int),tw,th
    def test_shake_moves_as_far_as_the_preview_and_never_further(self):
        for w,h in ((320,180),(180,320)):
            with self.subTest(size=(w,h)):
                picture,_,_=self.moved("shake",w,h)
                for i,frame in enumerate(picture):
                    dx,dy=geometry.shake_offset(.1+i/30+1e-6)
                    self.assertAlmostEqual(w/2-2*frame[h//2,w//2,0],dx*w,delta=2)
                    self.assertAlmostEqual(h/2-2*frame[h//2,w//2,1],dy*h,delta=2)
                    # The uncovered edge is the movement itself, on one side, at most 3 %.
                    rows=(frame[...,3]>0).any(axis=1).sum(); columns=(frame[...,3]>0).any(axis=0).sum()
                    self.assertAlmostEqual(h-rows,abs(dy)*h,delta=1)
                    self.assertAlmostEqual(w-columns,abs(dx)*w,delta=1)
    def test_pan_moves_like_the_preview_and_always_covers_the_frame(self):
        for effect in ("panLeft","panRight","panUp","panDown"):
            for w,h in ((320,180),(180,320)):
                with self.subTest(effect=effect,size=(w,h)):
                    picture,tw,th=self.moved(effect,w,h)
                    self.assertEqual(picture[...,3].min(),255)
                    for i in (0,10,19):
                        dx,dy=geometry.pan_offset(effect,.1+i/30,3.)
                        self.assertAlmostEqual(tw/2-2*picture[i,h//2,w//2,0],dx*w,delta=2)
                        self.assertAlmostEqual(th/2-2*picture[i,h//2,w//2,1],dy*h,delta=2)
    def test_a_zoom_starts_on_its_first_frame(self):
        picture,_,_=self.moved("crash",320,180,frames=2,local=0.)
        self.assertLessEqual(picture[0,0,0,0]+picture[0,0,0,1],1)
        self.assertGreater(picture[1,0,-1,0],0)
        self.assertLess(picture[1,0,-1,0],picture[0,0,-1,0]-5)

if __name__=="__main__": unittest.main(verbosity=2)
