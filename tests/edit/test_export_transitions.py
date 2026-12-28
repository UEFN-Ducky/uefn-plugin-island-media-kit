import sys as _sys, types as _types
from pathlib import Path as _Path
if "imk_runtime" not in _sys.modules:
    _pkg = _types.ModuleType("imk_runtime")
    _pkg.__path__ = [str(_Path(__file__).resolve().parents[2] / "backend")]
    _sys.modules["imk_runtime"] = _pkg
"""Transition timing and predecessor regression tests."""
import unittest
from imk_runtime.edit.export_transitions import transition, previous_hold, frame_layers

def clip(ident, start=0, span=1, **fields):
    return dict(id=ident,track="v",start=start,speed=1,**{"in":0,"out":span},**fields)

class TransitionTests(unittest.TestCase):
    def test_cross_midpoint_and_half_open_boundary(self):
        c=clip("incoming",trans="cross",transDur=1)
        self.assertEqual(transition(c,.5,100,60)["alpha"],.5)
        self.assertEqual(transition(c,1,100,60)["name"],"none")

    def test_cubic_geometry(self):
        for name in ("wipe","slide","zoom"):
            c=clip("incoming",trans=name,transDur=1)
            t=transition(c,.5,100,60)
            self.assertEqual(t["ease"],.875)
            if name=="wipe": self.assertEqual(t["clip_rect"],(0,0,87.5,60))
            if name=="slide": self.assertEqual(t["translate_x"],12.5)
            if name=="zoom": self.assertAlmostEqual(t["scale"],.95)

    def test_held_predecessor_ignores_fade(self):
        p=clip("previous",opacity=.7,fadeOut=1)
        c=clip("incoming",start=1,trans="cross",transDur=1)
        sequence=dict(lanes=[dict(id="v")],clips=[p,c])
        held=previous_hold(sequence,c,.5)
        self.assertEqual(held["opacity"],.7)
        self.assertEqual(held["held_video_source"],.96)
        self.assertEqual([row["hold"] for row in frame_layers(sequence,1.5,100,60)],[True,False])

    def test_gap_and_dip_do_not_hold(self):
        p=clip("previous")
        c=clip("incoming",start=1.06,trans="cross",transDur=1)
        sequence=dict(lanes=[dict(id="v")],clips=[p,c])
        self.assertIsNone(previous_hold(sequence,c,.5))
        for name in ("dipBlack","dipWhite"):
            c.update(start=1,trans=name)
            self.assertIsNone(previous_hold(sequence,c,.5))
            self.assertEqual(transition(c,.5,100,60)["dip_alpha"],.5)

    def test_opacity_cutoff_keeps_only_held_predecessor(self):
        p=clip("previous")
        c=clip("incoming",start=1,trans="cross",transDur=1,opacity=.001)
        sequence=dict(lanes=[dict(id="v")],clips=[p,c])
        self.assertEqual([row["hold"] for row in frame_layers(sequence,1.5,100,60)],[True])
        c["opacity"]=.0011
        self.assertEqual([row["hold"] for row in frame_layers(sequence,1.5,100,60)],[True,False])

    def test_transition_longer_than_clip_stops_at_clip_end(self):
        c=clip("incoming",span=.25,trans="cross",transDur=1)
        sequence=dict(lanes=[dict(id="v")],clips=[c])
        self.assertEqual(len(frame_layers(sequence,.2,100,60)),1)
        self.assertEqual(frame_layers(sequence,.25,100,60),[])

import json, math, re, shutil, struct, subprocess, tempfile
from imk_runtime import transitions as lane
from imk_runtime.edit import fields, timeline
from imk_runtime.render import graph as graphmod

W,H,FPS=64,48,30
MEDIA={k:dict(id=k,kind="video",w=W,h=H,duration=3,fps="30",has_audio=True,audio_channels=2) for k in "ab"}

def pair(name="cross",a=(0,2),b=(1,3),**fields_):
    fields_={"transAlign":"center","transDur":.4,**fields_}
    return [dict(id="p",mediaId="a",track="v",start=0,speed=1,**{"in":a[0],"out":a[1]}),
            dict(id="n",mediaId="b",track="v",start=a[1]-a[0],speed=1,trans=name,**{"in":b[0],"out":b[1]},**fields_)]

def request(clips,duration=4.):
    colors={k:[0,0,0,1] for k in ("bg","amber","blue","green","red","border-light")}
    return dict(output=dict(width=W,height=H,fps=str(FPS),container="webm"),range=dict(start=0,duration=duration),
        render_context=dict(colors=dict(colors,**{"fg-inverse":[255,255,255,1]})),media=list(MEDIA.values()),
        sequence=dict(lanes=[dict(id="v")],clips=clips))

class HandlesTests(unittest.TestCase):
    def row(self,clips):
        return lane.cuts(clips,MEDIA,FPS)[0]

    def test_twelve_centred_frames_take_six_from_each_clip(self):
        r=self.row(pair())
        self.assertEqual((r["frames"],r["before"],r["after"]),(12,6,6))
        self.assertEqual([(self.row(pair(transAlign=a))["before"],self.row(pair(transAlign=a))["after"]) for a in ("start","end")],[(0,12),(12,0)])
        a,b=lane.widen(pair(),MEDIA,FPS)
        self.assertAlmostEqual(a["out"],2.2,6)
        self.assertAlmostEqual(b["start"],1.8,6)
        self.assertAlmostEqual(b["in"],.8,6)
        self.assertAlmostEqual(b["start"]+b["out"]-b["in"],4,6)

    def test_missing_handles_give_the_longest_valid_length(self):
        # The first clip has three frames left after its out point.
        clips=pair(a=(0,2.9))
        r=self.row(clips)
        self.assertEqual((r["frames"],r["before"],r["after"]),(6,3,3))
        self.assertEqual(r["longest"]["start"],3)
        self.assertEqual(r["longest"]["end"],30)
        self.assertIn("Only 6 of 12",lane.describe(r)["warning"])
        none=pair(a=(0,3))
        self.assertEqual(self.row(none)["frames"],0)
        self.assertEqual(lane.widen(none,MEDIA,FPS)[1]["trans"],"none")

    def test_speed_stills_and_two_transitions_on_one_clip(self):
        fast=pair(); fast[1].update(speed=2,out=3)
        self.assertEqual(self.row(fast)["head"],15)
        media=dict(MEDIA,b=dict(MEDIA["b"],kind="image"))
        self.assertGreater(lane.cuts(pair(b=(0,2)),media,FPS)[0]["head"],1000)
        self.assertEqual(lane.widen(pair(b=(0,2)),media,FPS)[1]["in"],0)
        # A half second clip between two long transitions: together they never use more than it has.
        clips=pair(a=(0,2),b=(1,1.5),transDur=2)
        clips.append(dict(id="z",mediaId="a",track="v",start=2.5,speed=1,trans="cross",transDur=2,transAlign="center",**{"in":1,"out":3}))
        rows=lane.cuts(clips,MEDIA,FPS)
        self.assertLessEqual(rows[0]["after"]+rows[1]["before"],15)

    def test_dip_in_the_middle_needs_no_spare_footage(self):
        clips=pair("dipBlack",a=(1,3),b=(0,2))
        self.assertEqual(self.row(clips)["frames"],12)
        a,b=lane.widen(clips,MEDIA,FPS)
        self.assertEqual((a["transOut"],round(a["out"],6),round(b["start"],6)),("dipBlack",3,2))

    def test_without_an_align_nothing_changes(self):
        old=request(pair(transAlign=""))
        self.assertIs(lane.expand(old),old)
        self.assertIs(lane.widen(old["sequence"]["clips"],MEDIA,FPS),old["sequence"]["clips"])
        once=lane.expand(request(pair()))
        self.assertIs(lane.expand(once),once)

    def test_fields_and_tools(self):
        state=dict(lanes=[dict(id="v",main=True)],media=list(MEDIA.values()),clips=pair(transAlign=""))
        state["clips"][1].pop("transAlign")
        def apply(action,payload,**_):
            timeline.reduce(state,action,payload); timeline.clip_patch(state,payload["clip_id"],payload["patch"]); return dict(ok=True)
        acts=dict(imk_timeline_get=lambda **_:dict(ok=True,item=json.loads(json.dumps(state)),revision=1),imk_timeline_apply=apply)
        tools=lane.build(None,None,acts)
        check=tools["imk_transition_check"](clip_id="n")
        self.assertEqual(check["transitions"][0]["frames"],12)
        done=tools["imk_transition_set"](clip_id="n",name="push",frames=90,direction="up",softness=0.)
        self.assertTrue(done["ok"] and done["shortened"])
        saved=state["clips"][1]
        self.assertEqual((saved["trans"],saved["transAlign"],saved["transDir"],round(saved["transDur"],6)),("push","center","up",2.))
        self.assertNotIn("transSoft",saved); self.assertNotIn("transEase",saved)
        self.assertEqual(tools["imk_transition_set"](clip_id="p")["code"],"no_cut")
        self.assertFalse(tools["imk_transition_set"](clip_id="n",align="middle")["ok"])
        with self.assertRaises(ValueError):
            timeline.clip_patch(state,"n",dict(transDir="sideways"))

class RenderTests(unittest.TestCase):
    """Real frames: the red clip gets lighter with every frame of its file, the blue one too."""
    @classmethod
    def setUpClass(cls):
        cls.exe=ffmpeg()
        if not cls.exe:
            raise unittest.SkipTest("ffmpeg is not installed")
        cls.folder=tempfile.TemporaryDirectory()
        cls.paths={}
        for key,plane,tone in (("a","r='60+2*N':g='0':b='0'",440),("b","r='0':g='0':b='60+2*N'",660)):
            path=str(_Path(cls.folder.name)/(key+".nut")); cls.paths[key]=path
            cls.run_(["-f","lavfi","-i","color=black:s=64x48:r=30:d=3,format=gbrp,geq="+plane+",format=rgb24",
                "-f","lavfi","-i","aevalsrc='.5*sin(2*PI*"+str(tone)+"*t)|.5*sin(2*PI*"+str(tone)+"*t)':s=48000:d=3","-c:v","rawvideo","-c:a","pcm_s16le",path])

    @classmethod
    def tearDownClass(cls):
        if getattr(cls,"folder",None): cls.folder.cleanup()

    @classmethod
    def run_(cls,args):
        done=subprocess.run([cls.exe,"-v","error","-y",*args],capture_output=True,timeout=120)
        if done.returncode: raise AssertionError(done.stderr.decode(errors="replace")[-2000:])
        return done.stdout

    def film(self,clips,duration=4.):
        plan=graphmod.compile_graph(lane.expand(request(clips,duration)),self.paths)
        parts=plan["filter_complex"].rsplit(";",1)
        graph=parts[0]+";[aout]anullsink;["+re.match(r"\[(\w+)\]",parts[1]).group(1)+"]trim=end_frame=120,format=rgb24[vout]"
        raw=self.run_(["-filter_complex_threads","1",*plan["input_arguments"],"-filter_complex",graph,"-map","[vout]","-an","-f","rawvideo","-pix_fmt","rgb24","pipe:1"])
        self.assertEqual(len(raw),120*W*H*3)
        return lambda f,x=32,y=24:tuple(raw[(f*W*H+y*W+x)*3:][:3])

    def test_dissolve_plays_six_frames_past_the_cut_on_both_sides(self):
        px=self.film(pair())
        mixed=[f for f in range(120) if px(f)[0]>2 and px(f)[2]>2]
        # The first of the twelve shows the old clip alone (0 of 12 mixed in).
        self.assertEqual((min(mixed),max(mixed)),(55,65))
        for f in range(54,66):
            k=(f-54)/12
            self.assertAlmostEqual(px(f)[0],(60+2*f)*(1-k),delta=3)         # frames 60..65 lie past the first clip's out point
            self.assertAlmostEqual(px(f)[2],(60+2*(f-30))*k,delta=3)         # frames 24..29 lie before the second one's in point
        self.assertAlmostEqual(px(53)[0],166,delta=2); self.assertEqual(px(66)[0],0)
        self.assertAlmostEqual(px(66)[2],132,delta=2)

    def test_a_centred_push_moves_both_playing_clips(self):
        for way,seen in (("",((8,24),(56,24))),("right",((56,24),(8,24))),("up",((32,6),(32,42))),("down",((32,42),(32,6)))):
            with self.subTest(way=way):
                px=self.film(pair("push",transDir=way,transEase="linear"))
                old,new=px(60,*seen[0]),px(60,*seen[1])
                self.assertAlmostEqual(old[0],180,delta=4); self.assertLess(old[2],10)
                self.assertAlmostEqual(new[2],120,delta=4); self.assertLess(new[0],10)
                self.assertEqual(px(66,*seen[0])[0],0)

    def test_every_look_renders_between_two_playing_clips(self):
        from imk_runtime.edit.export_transitions import TRANSITIONS
        for name in TRANSITIONS[1:]:
            for extra in ({},dict(transEase="inOut",transDir="left",transSoft=.4)):
                with self.subTest(name=name,extra=bool(extra)):
                    px=self.film(pair(name,**extra))
                    self.assertAlmostEqual(px(50)[0],160,delta=3)
                    self.assertAlmostEqual(px(70)[2],140,delta=3); self.assertEqual(px(70)[0],0)

    def test_softness_widens_the_edge(self):
        def edge(soft):
            px=self.film(pair("wipe",transEase="linear",transSoft=soft))
            return sum(px(60,x)[0]>8 and px(60,x)[2]>8 for x in range(W))
        self.assertLessEqual(edge(0),1)
        self.assertGreater(edge(.5),20)

    def test_the_old_look_also_takes_a_direction(self):
        px=self.film(pair("push",transAlign="",transDir="down",transEase="linear"))
        self.assertGreater(px(66,32,42)[0],100); self.assertGreater(px(66,32,6)[2],100)
        self.assertEqual(px(66,32,42)[0],px(68,32,42)[0])                     # held

    def test_a_clip_plays_on_after_a_zoom(self):
        for name in ("zoom","zoomOut","spin"):
            with self.subTest(name=name):
                px=self.film(pair(name,transAlign=""))
                for f in (74,90,110):
                    self.assertAlmostEqual(px(f)[2],60+2*(f-30),delta=3)

    def levels(self,clips):
        plan=graphmod.compile_graph(lane.expand(request(clips)),self.paths)
        graph=plan["filter_complex"].rsplit(";",1)
        raw=self.run_([*plan["input_arguments"],"-filter_complex",graph[0]+";["+re.match(r"\[(\w+)\]",graph[1]).group(1)+"]nullsink","-map","[aout]","-f","s16le","pipe:1"])
        self.assertEqual(len(raw),4*48000*4)
        left=struct.unpack("<%dh"%(len(raw)//2),raw)[::2]
        def level(at,tone,span=4800):
            i=round(at*48000)-span//2; part=left[i:i+span]
            s=sum(v*math.sin(2*math.pi*tone*(i+j)/48000) for j,v in enumerate(part)); c=sum(v*math.cos(2*math.pi*tone*(i+j)/48000) for j,v in enumerate(part))
            return 2*math.hypot(s,c)/span/16384
        return level

    def test_sound_crosses_with_equal_power(self):
        level=self.levels(pair())
        old,new=level(2,440),level(2,660)
        self.assertAlmostEqual(old,.707,delta=.03); self.assertAlmostEqual(new,.707,delta=.03)
        self.assertAlmostEqual(level(1.5,440),1,delta=.02); self.assertAlmostEqual(level(1.5,660),0,delta=.02)
        self.assertAlmostEqual(level(2.5,660),1,delta=.02); self.assertAlmostEqual(level(2.5,440),0,delta=.02)
        self.assertAlmostEqual(self.levels(pair(transAudio="linear"))(2,440),.5,delta=.03)
        cut=self.levels(pair(transAudio="cut"))
        self.assertAlmostEqual(cut(1.9,440),1,delta=.03); self.assertAlmostEqual(cut(1.9,660),0,delta=.03)
        self.assertAlmostEqual(cut(2.1,660),1,delta=.03)

def ffmpeg():
    """The one the kit manages, or one on the PATH."""
    try:
        _sys.path.insert(0,str(_Path(__file__).resolve().parents[1]/"render"))
        from test_effects_blends import EXE
        return EXE
    except Exception:
        return shutil.which("ffmpeg")

if __name__=="__main__": unittest.main()
