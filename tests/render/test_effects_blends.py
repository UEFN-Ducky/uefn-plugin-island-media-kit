"""Real FFmpeg regression checks; run this file from the plugin draft root."""
from __future__ import annotations
import importlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest

ROOT = Path(__file__).resolve().parents[2]
# Namespace isolates plugin imports from the host's own backend package.
pkg = types.ModuleType("render_checks")
pkg.__path__ = [str(ROOT / "backend")]
sys.modules["render_checks"] = pkg
effects = importlib.import_module("render_checks.render.effects")
composition = importlib.import_module("render_checks.render.composition")
graphmod = importlib.import_module("render_checks.render.graph")
APP = Path.home() / "Documents/GitHub/UEFN-Ducky-Release/ducky_app"
sys.path.insert(0, str(APP))
# Loaded by path: in one pytest run the name `backend` is the plugin's, not the app's.
_spec = importlib.util.spec_from_file_location("ducky_app_ffmpeg_install", APP / "backend/agent/video/ffmpeg_install.py")
_host = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_host)
binaries = _host.binaries
PAIR = binaries()
if PAIR is None:
    # A dev Python process lacks the EXE's packaged_data_root. Resolve only the
    # host installer registration, then call its unchanged managed helper.
    from frontend.install_info import _read_uninstall_entry
    entry = _read_uninstall_entry()
    if entry:
        location = Path(entry[0]["InstallLocation"])
        for candidate in (location / "_internal", location):
            if (candidate / "tools/ffmpeg/ffmpeg.exe").is_file():
                sys._MEIPASS = str(candidate)
                PAIR = binaries()
                break
if PAIR is None:
    raise RuntimeError("Managed FFmpeg required.")
EXE, PROBE = map(str, PAIR)
W, H = 64, 48
def n(v):
    return format(float(v), ".12g")
def execute(graph, inputs, frames=1):
    result = subprocess.run([EXE, "-v", "error", "-filter_complex_threads", "1",
        *inputs, "-filter_complex", ";".join(graph), "-map", "[out]",
        "-frames:v", str(frames), "-f", "rawvideo", "-pix_fmt", "rgba", "pipe:1"],
        capture_output=True, timeout=45)
    if result.returncode:
        raise AssertionError(result.stderr.decode(errors="replace")[:3000])
    return result.stdout
def source(rgb=(105, 130, 155), alpha=255):
    return "nullsrc=s=64x48:r=10:d=1,format=rgba,geq=r='"+str(rgb[0])+"':g='"+str(rgb[1])+"':b='"+str(rgb[2])+"':a='"+str(alpha)+"'"
def frame(effect, local=0, alpha=255, frames=1):
    graph=["[0:v]"+effects.brightness_filter(1,effect,local,n)+"[pre]"]
    effects.gain_graph(graph,"pre","gained","g",effect,local,n,W,H,"10",1)
    stages=[effects.contrast_filter(1,n)]
    stages+=effects.effect_filters(effect,local,n)
    graph.append("[gained]"+",".join(stages)+"[src]")
    effects.effect_graph(graph,"src","out","fx",effect,local,n)
    return execute(graph,["-f","lavfi","-i",source(alpha=alpha)],frames)
def pixel(raw,x=32,y=24):
    i=(y*W+x)*4
    return tuple(raw[i:i+4])

class EffectsTests(unittest.TestCase):
    def test_all_panel_effects_execute(self):
        expected={"none","flash","pulse","vhs","vapor","chroma","crash","slow",
                  "bw","blur","filmic","glitch","shift","comic","vignette",
                  "panLeft","panRight","panUp","panDown","shake","strobe","letterbox","mirror","pixelate","glow",
                  "grain","blurIn","punch"}
        self.assertEqual(set(effects.SUPPORTED_EFFECTS),expected)
        for effect in expected:
            with self.subTest(effect=effect):
                expected_size=(W+40)*(H+40)*4 if effect in ("blur","blurIn") else W*H*4
                self.assertEqual(len(frame(effect)),expected_size)
    def test_blur_transparent_halo_preserves_straight_color(self):
        raw=frame("blur",alpha=128)
        width=W+40
        def at(x,y): return tuple(raw[(y*width+x)*4:(y*width+x)*4+4])
        center=at(20+W//2,20+H//2)
        edge=at(20,20+H//2)
        halo=at(15,20+H//2)
        self.assertTrue(0<halo[3]<edge[3]<center[3]<=128,(halo,edge,center))
        for rgba in (edge,center):
            self.assertTrue(all(abs(v-e)<=6 for v,e in zip(rgba[:3],(105,130,155))),rgba)
        self.assertEqual(at(0,0)[3],0)
    def test_comic_stage_order(self):
        actual=pixel(frame("comic"))[:3]
        contrasted=[max(0,min(255,int((v-127.5)*1.7+127.5))) for v in (105,130,155)]
        rows=((1.6296,-.572,-.0576),(-.1704,1.228,-.0576),(-.1704,-.572,1.7424))
        expected=[max(0,min(255,sum(a*b for a,b in zip(row,contrasted)))) for row in rows]
        self.assertTrue(all(abs(a-b)<=2 for a,b in zip(actual,expected)),(actual,expected))
    def test_pulse_local_clock_and_alpha(self):
        self.assertGreater(pixel(frame("pulse",.25,128))[0],pixel(frame("pulse",.75,128))[0])
        self.assertEqual(pixel(frame("pulse",.25,128))[3],128)
    def test_shift_rounding_and_local_clock(self):
        self.assertEqual(frame("shift",.001),frame("shift",0))
        self.assertNotEqual(frame("shift",.25),frame("shift",0))
    def test_chroma_transparency_and_screen(self):
        self.assertEqual(pixel(frame("chroma",alpha=0)),(0,0,0,0))
        self.assertGreater(pixel(frame("chroma",alpha=128))[3],128)
        self.assertGreater(pixel(frame("chroma"))[0],pixel(frame("none"))[0])
    def test_glitch_rng_and_inactive_tick(self):
        # Find an inactive tick with the same independently evaluated JS LCG.
        for tick in range(10):
            state=((tick*9301+49297)*9301+49297)%233280
            if state/233280 >= .55:
                local=tick/10+.001
                break
        self.assertEqual(frame("glitch",local,128),frame("none",local,128))
        self.assertEqual(frame("glitch",.05,0),frame("none",.05,0))
    def test_unknown_effect_rejected(self):
        with self.assertRaises(ValueError):
            effects.effect_filters("unknown",0,n)

class BlendTests(unittest.TestCase):
    def test_every_mode_with_partial_alpha(self):
        for mode in composition.SUPPORTED_BLENDS:
            with self.subTest(mode=mode):
                g=[]
                composition.composite(g,"0:v","1:v","out",0,
                    dict(blend=mode,x="0",y="0",enable="1"),W,H,10,1)
                raw=execute(g,["-f","lavfi","-i",source((64,128,192)),
                              "-f","lavfi","-i",source((192,96,32),128)])
                a,b=128/255,(64,128,192)
                def blend(back,fore):
                    if mode=="source-over": return fore
                    if mode=="multiply": return back*fore/255
                    if mode=="screen": return 255-(255-back)*(255-fore)/255
                    if mode=="overlay": return 2*back*fore/255 if back<=127.5 else 255-2*(255-back)*(255-fore)/255
                    if mode=="lighten": return max(back,fore)
                    if mode=="darken": return min(back,fore)
                    if mode=="difference": return abs(back-fore)
                    return 0 if back==0 else 255 if fore==255 else min(255,back*255/(255-fore))
                expected=[back*(1-a)+blend(back,fore)*a for back,fore in zip(b,(192,96,32))]
                self.assertTrue(all(abs(v-e)<=2 for v,e in zip(pixel(raw)[:3],expected)),(mode,pixel(raw),expected))
                self.assertEqual(pixel(raw)[3],255)
    def test_no_layer_outside_enable(self):
        g=[]
        composition.composite(g,"0:v","1:v","out",0,dict(blend="screen",x="0",y="0",enable="0"),W,H,10,1)
        raw=execute(g,["-f","lavfi","-i",source((64,128,192)),"-f","lavfi","-i",source((192,96,32))])
        self.assertEqual(pixel(raw),(64,128,192,255))

def fixture():
    folder=Path(tempfile.gettempdir())/"ducky-effects-blends-check"
    folder.mkdir(exist_ok=True)
    image=folder/"source.png"
    subprocess.run([EXE,"-v","error","-y","-f","lavfi","-i",
        "testsrc2=s=320x180:r=30:d=1","-frames:v","1",str(image)],check=True,timeout=30)
    print(json.dumps(dict(source=str(image))))
if __name__ == "__main__":
    if "--fixture" in sys.argv:
        fixture()
    elif "--verify" in sys.argv:
        path = sys.argv[sys.argv.index("--verify") + 1]
        probe = subprocess.run([PROBE, "-v", "error", "-count_frames", "-show_streams",
            "-show_format", "-of", "json", path], capture_output=True, check=True, timeout=30)
        info = json.loads(probe.stdout)
        video = next(s for s in info["streams"] if s["codec_type"] == "video")
        assert video["codec_name"] in ("vp8", "vp9"), video
        assert int(video["nb_read_frames"]) >= 29, video
        subprocess.run([EXE, "-v", "error", "-i", path, "-f", "null", "-"],
            check=True, timeout=60)
        print(json.dumps(dict(playback_decode="passed", frames=video["nb_read_frames"],
            width=video["width"], height=video["height"], codec=video["codec_name"])))
    else:
        unittest.main(verbosity=2)
