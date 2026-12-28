import sys as _sys, types as _types
from pathlib import Path as _Path
if "imk_runtime" not in _sys.modules:
    _pkg = _types.ModuleType("imk_runtime")
    _pkg.__path__ = [str(_Path(__file__).resolve().parents[2] / "backend")]
    _sys.modules["imk_runtime"] = _pkg
"""Audio regressions and explicit managed-codec fixture; synthetic media only."""
import argparse
import copy
import json
import math
import os
import struct
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from imk_runtime.media.export_audio import compile_audio, inspect_pcm, SR


def managed_ffmpeg():
    """The app's managed FFmpeg when installed on this PC, else one on PATH, else None."""
    import shutil
    local=Path(os.environ.get("LOCALAPPDATA",""))/"Programs"/"UEFN Ducky"/"_internal"/"tools"/"ffmpeg"/"ffmpeg.exe"
    return str(local) if local.is_file() else shutil.which("ffmpeg")


def fixture():
    return dict(range=dict(start=0), media=[dict(id="m", kind="audio", has_audio=True,
        audio_channels=1)], sequence=dict(lanes=[dict(id="A",hide=True),dict(id="muted",mute=True)],
        clips=[dict(id="first",mediaId="m",track="A",start=0,**{"in":1,"out":3},
                    speed=1,volume=.5,fadeIn=.5,fadeOut=.5),
               dict(id="second",mediaId="m",track="A",start=1,**{"in":0,"out":2},
                    speed=2,volume=.25),
               dict(id="quiet",mediaId="m",track="muted",start=0,**{"in":0,"out":4},
                    volume=1)]))


class AudioTests(unittest.TestCase):
    def test_intersection_overlap_and_no_mutation(self):
        request=fixture(); before=copy.deepcopy(request)
        result=compile_audio(request,{"m":0},SR*3,3)
        self.assertEqual(request,before)
        self.assertEqual([(c["clip_id"],c["start_sample"],c["end_sample"]) for c in result["clips"]],
                         [("first",0,96000),("second",48000,96000)])
        self.assertTrue(all(c["hidden_lane"] for c in result["clips"]))
        self.assertIn("asplit=2", ";".join(result["graph"]))
        self.assertIn("normalize=0", ";".join(result["graph"]))
        self.assertIn("atempo=2", ";".join(result["graph"]))

    def test_offset_range_keeps_clip_fade_clock(self):
        request=fixture(); request["range"]["start"]=1.5
        result=compile_audio(request,{"m":0},SR,1)
        first,second=result["clips"]
        self.assertEqual((first["source_start"],first["source_end"]),(2.5,3))
        self.assertEqual((second["source_start"],second["source_end"]),(1,2))
        self.assertEqual(first["end_sample"],24000)
        self.assertIn("n/48000+1.5", ";".join(result["graph"]))

    def test_muted_clip_and_silent_media(self):
        for field in ("muted","volume"):
            request=fixture(); request["sequence"]["clips"][0][field]=True if field=="muted" else 0
            self.assertEqual(len(compile_audio(request,{"m":0},SR*3,3)["clips"]),1)
        request=fixture(); request["media"][0]["has_audio"]=False
        self.assertFalse(compile_audio(request,{},SR*3,3)["clips"])

    def test_silent_timeline_skips_loudnorm(self):
        # loudnorm turns pure silence into NaN, which AAC refuses: a timeline with no sound
        # (only video clips, or none) failed every MP4 export.
        request=fixture(); request["media"][0]["has_audio"]=False
        silent=";".join(compile_audio(request,{},SR*3,3,loudness={})["graph"])
        self.assertNotIn("loudnorm",silent)
        self.assertIn("[ex_silence]amix=inputs=1",silent)
        loud=";".join(compile_audio(fixture(),{"m":0},SR*3,3,loudness={})["graph"])
        self.assertIn("loudnorm=I=-14",loud)
        ffmpeg=managed_ffmpeg()
        if not ffmpeg:
            self.skipTest("No FFmpeg on this PC")
        with tempfile.TemporaryDirectory() as folder:
            done=subprocess.run([ffmpeg,"-nostdin","-v","error","-xerror","-filter_complex",silent,"-map","[aout]",
                "-c:a","aac","-b:a","256k","-ar","48000","-ac","2","-f","mp4",str(Path(folder)/"silent.mp4")],
                capture_output=True,timeout=60)
            self.assertEqual(done.returncode,0,done.stderr.decode(errors="replace"))

    def test_invalid_range_and_extent(self):
        for bad in (float("nan"),float("inf"),-1,True):
            for where in ("start","extent"):
                with self.subTest(where=where,value=bad):
                    request=fixture()
                    if where=="start": request["range"]["start"]=bad
                    with self.assertRaises(ValueError):
                        compile_audio(request,{"m":0},SR, bad if where=="extent" else 1)

    def test_speed_and_metadata_bounds(self):
        for speed in (.05,.25,.5,1,2,4,8,100):
            request=fixture(); request["sequence"]["clips"][0]["speed"]=speed
            self.assertTrue(compile_audio(request,{"m":0},SR*3,3)["pitch_preserved"])
        for speed in (0,.04,101,float("nan"),float("inf")):
            request=fixture();request["sequence"]["clips"][0]["speed"]=speed
            with self.assertRaises(ValueError): compile_audio(request,{"m":0},SR*3,3)
        request=fixture();request["media"][0].pop("has_audio")
        with self.assertRaises(ValueError):compile_audio(request,{"m":0},SR*3,3)

    def test_volume_above_one_is_gain(self):
        request=fixture();request["sequence"]["clips"][0]["volume"]=4
        graph=";".join(compile_audio(request,{"m":0},SR*3,3)["graph"])
        self.assertIn("min(4,max(0,4*",graph)
        self.assertIn("min(1,max(0,0.25))",graph)
        request["sequence"]["clips"][0]["volume"]=11
        with self.assertRaises(ValueError):compile_audio(request,{"m":0},SR*3,3)

    def test_pcm_actual_observations(self):
        raw=struct.pack("<hhhhhhhh",0,0,4096,-4096,0,0,0,0)
        observed=inspect_pcm(raw,4,raw)
        self.assertTrue(observed["sample_count_ok"])
        self.assertEqual(observed["first_audible_sample"],1)
        self.assertEqual(observed["best_lag_samples"],0)
        self.assertEqual(observed["mae_s16"],0)


def codec_fixture(host):
    # Test runner only: let Ducky's managed helper coexist with plugin backend.
    import backend
    backend.__path__.append(str(Path(host)/"backend"))
    from backend.agent.video.ffmpeg_install import binaries
    pair=binaries()
    if not pair: raise RuntimeError("Managed FFmpeg unavailable")
    exe,probe=map(str,pair)
    root=Path(os.environ["LOCALAPPDATA"])/"UEFN-Ducky"/"plugin-test-fixtures"/"audio-variants"
    root.mkdir(parents=True,exist_ok=True)
    source=root/"audio-source.wav"
    with wave.open(str(source),"wb") as out:
        out.setnchannels(1);out.setsampwidth(2);out.setframerate(SR)
        out.writeframes(struct.pack("<h",4096)*SR*4)
    request=fixture()
    plan=compile_audio(request,{"m":0},SR*3,3)
    graph=";".join(plan["graph"])
    flags=dict(capture_output=True,check=True,timeout=60,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    base=[exe,"-nostdin","-hide_banner","-v","error","-i",str(source)]
    decoded=subprocess.run(base+["-filter_complex",graph,"-map","[aout]","-c:a","pcm_s16le",
                                  "-f","s16le","pipe:1"],**flags).stdout
    self=unittest.TestCase()
    self.assertEqual(len(decoded),SR*3*4)
    def left(second): return struct.unpack_from("<h",decoded,round(second*SR)*4)[0]
    # Known mono source duplicated at unity; gain and fade are sample-exact.
    for second,expected in ((.25,1024),(.75,2048),(1.25,3072),(1.75,2048),(2.25,0)):
        self.assertLessEqual(abs(left(second)-expected),3,(second,left(second),expected))
    webm=root/"audio-mix.webm"
    subprocess.run(base+["-f","lavfi","-i","testsrc2=size=320x180:rate=30:duration=3",
        "-filter_complex",graph,"-map","1:v:0","-map","[aout]","-t","3",
        "-c:v","libvpx","-deadline","realtime","-cpu-used","8","-threads","2","-b:v","500k",
        "-c:a","libopus","-ac","2","-y",str(webm)],**flags)
    pcm=subprocess.run([exe,"-v","error","-i",str(webm),"-map","0:a:0","-ar","48000","-ac","2",
                        "-f","s16le","pipe:1"],**flags).stdout
    frames=subprocess.run([exe,"-v","error","-i",str(webm),"-map","0:v:0","-f","rawvideo",
                           "-pix_fmt","rgb24","pipe:1"],**flags).stdout
    observed=inspect_pcm(pcm,SR*3)
    self.assertTrue(observed["sample_count_ok"],observed)
    self.assertGreater(observed["rms"],.03)
    self.assertEqual(len(frames),90*320*180*3)
    metadata=json.loads(subprocess.run([probe,"-v","error","-show_streams","-of","json",str(webm)],**flags).stdout)
    return dict(ok=True,source_path=str(source),webm_path=str(webm),size=webm.stat().st_size,
                decoded_frames=90,audio=observed,streams=[s["codec_name"] for s in metadata["streams"]],
                synthetic=True,panel_playback_verified=False)


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--host");args=parser.parse_args()
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(AudioTests))
    if not result.wasSuccessful():raise SystemExit(1)
    if args.host: print(json.dumps(codec_fixture(args.host)))
