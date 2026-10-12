"""Real graph RGB and tagged 4:4:4 encoding diagnosis against pinned captures."""
import base64,hashlib,importlib,io,json,math,subprocess,sys,tempfile,types
from pathlib import Path
from PIL import Image
root=Path(__file__).resolve().parents[2]
pkg=types.ModuleType("imk_checks");pkg.__path__=[str(root/"backend")];sys.modules["imk_checks"]=pkg
graphmod=importlib.import_module("imk_checks.render.graph")
textmod=importlib.import_module("imk_checks.edit.export_text")
sys.path.insert(0,str(Path(__file__).parent))
from diagnose_color import pair
def metrics(a,b):
    hist=[0]*256
    for x,y in zip(a,b):hist[abs(x-y)]+=1
    mae=sum(i*n for i,n in enumerate(hist))/len(a);count=0
    for p99,n in enumerate(hist):
        count+=n
        if count>=math.ceil(len(a)*.99):break
    return dict(mae=mae,p99=p99,passed=mae<=2 and p99<=8)
def execute(args):
    r=subprocess.run([str(pair[0]),"-v","error","-filter_complex_threads","1",*args],capture_output=True,timeout=120)
    if r.returncode:raise RuntimeError(r.stderr.decode()[:2000])
    return r.stdout
with tempfile.TemporaryDirectory(prefix="imk-color-check-") as tmp:
    for case in json.loads((root/"tests/evidence/render/parity-diagnostics-inputs.json").read_text())["cases"]:
        req=case["request"];e=json.loads((root/case["evidence"]).read_text())
        resources=textmod.prepare_text_resources(req,tmp)["resources"]
        plan=graphmod.compile_graph(req,case["paths"],resources)
        graph=plan["filter_complex"].replace("scale=out_color_matrix=bt709:out_range=tv,format=yuv444p[vout]","format=rgba[vout]").replace("scale=out_color_matrix=bt709:out_range=tv,format=yuv422p10le[vout]","format=rgba[vout]")
        times=[f["time"] for f in e["frames"]]
        indices=[round(t*e["fps"]) for t in times]
        selected=graph.replace("[vout]","[rgb];[rgb]select='"+ "+".join("eq(n,"+str(i)+")" for i in indices)+"'[vout]")
        raw=execute([*plan["input_arguments"],"-filter_complex",selected,"-map","[vout]","-frames:v",str(len(times)),"-pix_fmt","rgb24","-f","rawvideo","pipe:1","-map","[aout]","-f","null","NUL"])
        gold=[]
        for f in e["frames"]:
            encoded=f.get("b64") or "".join(json.loads((root/case["evidence"]).parent.joinpath(p).read_text()) for p in f["b64_parts"])
            gold.append(Image.open(io.BytesIO(base64.b64decode(encoded))).convert("RGB").tobytes())
        size=e["width"]*e["height"]*3
        print(json.dumps(dict(stage="rgb-graph",evidence=case["evidence"],rows=[dict(time=t,**metrics(g,raw[i*size:(i+1)*size])) for i,(t,g) in enumerate(zip(times,gold))])),flush=True)
        out=Path(tmp)/(e["job_id"]+".webm")
        candidate=graph.replace("format=rgba[vout]","scale=out_color_matrix=bt709:out_range=tv,format=yuv444p[vout]")
        execute([*plan["input_arguments"],"-filter_complex",candidate,"-map","[vout]","-map","[aout]","-frames:v",str(plan["frame_count"]),"-threads","2","-c:v","libvpx-vp9","-pix_fmt","yuv444p","-lossless","1","-deadline","good","-cpu-used","4","-b:v","0","-colorspace","bt709","-color_primaries","bt709","-color_trc","iec61966-2-1","-color_range","tv","-c:a","libopus","-ar","48000","-ac","2","-y",str(out)])
        actual=execute(["-i",str(out),"-vf","select='"+ "+".join("eq(n,"+str(i)+")" for i in indices)+"'","-frames:v",str(len(times)),"-f","rawvideo","-pix_fmt","rgb24","pipe:1"])
        print(json.dumps(dict(stage="tagged-vp9-444",evidence=case["evidence"],rows=[dict(time=t,**metrics(g,actual[i*size:(i+1)*size])) for i,(t,g) in enumerate(zip(times,gold))])),flush=True)
