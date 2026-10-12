"""Measure the frozen renderer command without changing or executing it."""
import json, subprocess, sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()/"tests/render"))
from test_effects_blends import EXE, graphmod
doc=json.loads(Path("tests/evidence/remaining-export-startup-failure.json").read_text())
request=doc["item"]["request"]
plan=graphmod.compile_graph(request,{m["id"]:"original.png" for m in request["media"]},text_resources={})
argv=[EXE,"-nostdin","-hide_banner","-v","error","-xerror","-y","-filter_complex_threads","1",
    *plan["input_arguments"],"-filter_complex",plan["filter_complex"],"-map","[vout]","-map","[aout]",
    "-frames:v",str(plan["frame_count"]),"-threads","2","-c:v","libvpx-vp9","-pix_fmt","yuv444p",
    "-lossless","1","-deadline","good","-cpu-used","4","-b:v","0","-colorspace","bt709",
    "-color_primaries","bt709","-color_trc","iec61966-2-1","-color_range","tv","-c:a","libopus",
    "-b:a","192k","-ar","48000","-ac","2","-fps_mode","passthrough","-progress","pipe:1","-nostats","-f","webm","output.webm"]
result=dict(job_id=doc["item"]["id"],filter_characters=len(plan["filter_complex"]),
    minimum_windows_command_characters=len(subprocess.list2cmdline(argv)),windows_limit=32767,
    source_paths_placeholder=True,exception=doc["item"].get("renderer_failure"),executed=False)
Path("tests/evidence/remaining-export-command-diagnostic.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
print(json.dumps(result),flush=True)
