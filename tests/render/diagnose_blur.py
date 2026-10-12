"""Compare Chromium's frozen blur against real FFmpeg kernel candidates."""
import base64,json,subprocess,sys,io
from pathlib import Path
import numpy as np
from PIL import Image
from test_effects_blends import EXE,graphmod
ROOT=Path(__file__).resolve().parents[2]
row=json.loads((ROOT/"tests/evidence/remaining-segment-job-effect-blur.json").read_text())
req=row["job"]["request"]
req["output"]["fps"]="1"
ev=json.loads((ROOT/"tests/evidence/ui/parity-evidence-effect-blur.json").read_text())
encoded="".join(json.loads((ROOT/"ui"/p).read_text()) for p in ev["frames"][0]["b64_parts"])
gold=np.array(Image.open(io.BytesIO(base64.b64decode(encoded))).convert("RGB")).astype(np.int16)
plan=graphmod.compile_graph(req,{m["id"]:str(Path.home()/"AppData/Local/Temp/ducky-effects-blends-check/source.png") for m in req["media"]})
variants={"original":"gblur=sigma=6:steps=3:planes=15"}
for radius in (5,):
 stages=[]
 for axis in ("X","Y")*3:
  expr=[]
  for c,fn in (("r","r"),("g","g"),("b","b"),("a","alpha")):
   terms=[fn+"("+("X"+("%+d"%i) if axis=="X" else "X")+","+("Y"+("%+d"%i) if axis=="Y" else "Y")+")" for i in range(-radius,radius+1)]
   expr.append(c+"='("+ "+".join(terms)+")/"+str(2*radius+1)+"'")
  stages.append("geq="+":".join(expr))
 variants["box"+str(radius)]=",".join(stages)
for name,kernel in variants.items():
 for pad in (False,True):
  stage=kernel
  if pad: stage="pad=iw+40:ih+40:20:20:color=black@0,"+kernel+",geq=r='if(gt(alpha(X,Y),0),r(X,Y)*255/alpha(X,Y),0)':g='if(gt(alpha(X,Y),0),g(X,Y)*255/alpha(X,Y),0)':b='if(gt(alpha(X,Y),0),b(X,Y)*255/alpha(X,Y),0)':a='alpha(X,Y)',crop=iw-40:ih-40:20:20"
  graph=plan["filter_complex"].replace("gblur=sigma=6:steps=3:planes=15",stage)
  # Compare the same output sample, preserving all downstream conversion.
  graph=graph.replace("[vout]","[before]")+ ";[before]select=eq(n\\,0)[vout]"
  run=subprocess.run([EXE,"-v","error","-filter_complex_threads","1",*plan["input_arguments"],"-filter_complex",graph,"-map","[vout]","-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","pipe:1","-map","[aout]","-f","null","-"],capture_output=True,timeout=60)
  if run.returncode: print(run.stderr.decode()[:1000]);continue
  raw=np.frombuffer(run.stdout,dtype=np.uint8).reshape(gold.shape).astype(np.int16)
  d=np.abs(raw-gold)
  print(json.dumps(dict(kernel=name,pad=pad,mae=float(d.mean()),p99=float(np.percentile(d,99)),max=int(d.max()))),flush=True)
