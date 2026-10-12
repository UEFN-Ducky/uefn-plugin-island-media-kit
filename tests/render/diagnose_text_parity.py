"""Diagnose exact frozen text raster against a captured panel frame."""
import base64, io, json, sys
from pathlib import Path
from PIL import Image, ImageChops
from test_effects_blends import ROOT
from render_checks.edit.export_text import raster_text
request=json.loads((ROOT/"tests/evidence/render/text-parity-request.json").read_text())
evidence=json.loads((ROOT/"tests/evidence/ui/parity-evidence-text.json").read_text())
golden=Image.open(io.BytesIO(base64.b64decode(evidence["frames"][0]["b64"]))).convert("RGB")
context=request["render_context"]
canvas=Image.new("RGBA",golden.size,tuple(context["colors"]["bg"][:3])+(255,))
clips=request["sequence"]["clips"]
lanes=request["sequence"]["lanes"]
from render_checks.edit.export_fonts import decode_faces,line_runs,load_font
from PIL import ImageDraw
for clip in clips:
    if clip.get("kind")!="text":continue
    faces=decode_faces(context,clip)
    for sample in (1,4):
        for text,face in line_runs(clip["text"],faces):
            font=load_font(face,clip["size"]*sample)
            print("engine",font.layout_engine)
            print("font",clip["font"],sample,font.getlength(text)/sample,tuple(n/sample for n in font.getbbox(text,anchor="ls")),"axes",font.get_variation_axes() if clip["font"]=="Geist" else [])
print("lanes",lanes)
for lane in reversed(lanes):
    laneid=lane if isinstance(lane,str) else lane["id"]
    for clip in clips:
        if clip.get("kind")!="text" or clip["track"]!=laneid: continue
        image,plan,fonts=raster_text(clip,context,*golden.size)
        canvas.alpha_composite(image)
        print(clip["id"],"bbox",image.getbbox(),"layout",plan["lines"])
actual=canvas.convert("RGB")
diff=ImageChops.difference(actual,golden)
hist=diff.histogram()
values=[sum(hist[c*256+i] for c in range(3)) for i in range(256)]
total=golden.width*golden.height*3
count=0
for p99,n in enumerate(values):
    count+=n
    if count>=.99*total:break
print(json.dumps(dict(mae=sum(i*n for i,n in enumerate(values))/total,p99=p99,bbox=diff.getbbox())))
cache=Path(evidence["video_path"]).parent
actual.save(cache/"text-parity-pillow.png")
golden.save(cache/"text-parity-canvas.png")
diff.save(cache/"text-parity-diff.png")
for label,img in (("golden",golden),("actual",actual)):
    for color in ((237,237,237),(232,163,23),(94,179,246)):
        mask=Image.eval(img.convert("RGB"),lambda n:n)
        points=[(x,y) for y in range(img.height) for x in range(img.width) if img.getpixel((x,y))==color]
        print(label,color,"pixels",len(points),"bbox",None if not points else (min(x for x,y in points),min(y for x,y in points),max(x for x,y in points),max(y for x,y in points)))
out=io.BytesIO()
actual.crop((290,290,1000,420)).save(out,format="JPEG",quality=70)
print("diagnostic images saved")
