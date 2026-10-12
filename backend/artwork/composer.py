"""Local real-pixel artwork compositor. No network, provider calls or placeholder exports."""
from __future__ import annotations
import io
import math

def runtime():
    try:
        from PIL import Image
        return dict(ok=True, available=True, executor="pillow", version=Image.__version__)
    except ImportError:
        return dict(ok=True, available=False, code="image_decoder_unavailable")

def decode(raw):
    from PIL import Image
    image = Image.open(io.BytesIO(raw))
    if image.width * image.height > 64*1024*1024:
        raise ValueError("Image exceeds the pixel limit.")
    image.load()
    return image.convert("RGBA")

def lum(rgb):
    v = [x/255 for x in rgb[:3]]
    v = [x/12.92 if x <= .03928 else ((x+.055)/1.055)**2.4 for x in v]
    return .2126*v[0]+.7152*v[1]+.0722*v[2]

def render(state, images):
    from PIL import Image
    R = Image.Resampling.LANCZOS
    def blur(image,radius):
        # Core-Pillow-only separable box blur; optional modules are absent in the frozen host.
        if radius <= 0:return image.copy()
        r=max(1,round(radius));width,height=image.size
        mode=image.mode;channels=len(image.getbands())
        pixels=list(image.getdata())
        values=[(p,) if channels==1 else p for p in pixels]
        for horizontal in (True,False):
            result=[None]*len(values)
            outer=height if horizontal else width
            size=width if horizontal else height
            for line in range(outer):
                ids=[line*width+i if horizontal else i*width+line for i in range(size)]
                sums=[0]*channels;left=right=0
                for i in range(size):
                    target=min(size,i+r+1)
                    while right<target:
                        p=values[ids[right]]
                        for k in range(channels):sums[k]+=p[k]
                        right+=1
                    target=max(0,i-r)
                    while left<target:
                        p=values[ids[left]]
                        for k in range(channels):sums[k]-=p[k]
                        left+=1
                    result[ids[i]]=tuple(round(v/(right-left)) for v in sums)
            values=result
        output=Image.new(mode,image.size)
        output.putdata([v[0] for v in values] if channels==1 else values)
        return output
    source = images["src"]
    W,H = source.size
    b = state.get("box",dict(x=.2,y=.62,w=.6,h=.26))
    x,y,w,h = (int(b[k]*n) for k,n in (("x",W),("y",H),("w",W),("h",H)))
    w,h = max(1,w),max(1,h)
    logo = images.get("ownLogo")
    if logo is None:
        logo = source.crop((x,y,x+w,y+h))
        if state.get("keyBg",True):
            pixels=list(logo.getdata())
            edge=[pixels[i] for i in range(0,w,2)]+[pixels[(h-1)*w+i] for i in range(0,w,2)]
            edge += [pixels[j*w] for j in range(0,h,2)]+[pixels[j*w+w-1] for j in range(0,h,2)]
            avg=[sum(p[c] for p in edge)/len(edge) for c in range(3)]
            threshold=state.get("threshold",60)
            soft=threshold*.5+1
            keyed=[]
            for p in pixels:
                distance=math.sqrt(sum((p[c]-avg[c])**2 for c in range(3)))
                a=round(max(0,min(1,(distance-threshold)/soft))*p[3])
                keyed.append((*p[:3],a))
            logo.putdata(keyed)
    mask=logo.getchannel("A").point(lambda a:255 if a>24 else 0)
    bounds=mask.getbbox()
    if bounds: logo=logo.crop(bounds)
    samples=[p for p in list(logo.getdata())[::4] if p[3]>24]
    logo_l=sum(lum(p)*p[3] for p in samples)/max(1,sum(p[3] for p in samples))
    art=images.get("ownArt")
    if art is None:
        # Exact source intent: local strip fill plus blur, expressly not AI inpainting.
        art=source.copy()
        patch=source.copy()
        sh=max(4,int(h*.18)); ay=max(0,y-sh); by=min(H-sh,y+h)
        top=source.crop((x,ay,x+w,ay+sh)).resize((w+4,max(1,h//2+1)),R)
        bottom=source.crop((x,by,x+w,by+sh)).resize((w+4,max(1,h-h//2)),R)
        patch.paste(top,(x-2,y)); patch.paste(bottom,(x-2,y+h//2))
        patch=blur(patch,round(max(w,h)*.04)+10)
        pad=max(12,h*.12)
        fillmask=Image.new("L",(W,H))
        fillmask.paste(255,(round(x-pad*.5),round(y-pad*.5),round(x+w+pad*.5),round(y+h+pad*.5)))
        fillmask=blur(fillmask,round(pad/1.5))
        art=Image.composite(patch,art,fillmask)
    adj=dict(exp=100,con=100,sat=100,warm=0,vig=0,zoomL=100,zoomP=100,shadow=0,outline=0,lx=0,ly=0)
    adj.update(state.get("adj",{}))
    def compose(width,height,focal,with_logo=False,scale=0,zoom=1,lobby=False):
        a=art
        s=max(width/a.width,height/a.height)*zoom
        dw,dh=a.width*s,a.height*s
        dx=max(width-dw,min(0,width/2-focal["x"]*dw))
        dy=max(height-dh,min(0,height/2-focal["y"]*dh))
        rgb=a.convert("RGB").resize((max(width,round(dw)),max(height,round(dh))),R)
        rgb=rgb.crop((round(-dx),round(-dy),round(-dx)+width,round(-dy)+height))
        if any(adj[k]!=v for k,v in (("exp",100),("con",100),("sat",100),("warm",0))):
            adjusted=[]
            for pixel in rgb.getdata():
                p=[max(0,min(255,(v*adj["exp"]/100-127.5)*adj["con"]/100+127.5)) for v in pixel]
                grey=.2126*p[0]+.7152*p[1]+.0722*p[2]
                p=[max(0,min(255,grey+(v-grey)*adj["sat"]/100)) for v in p]
                if adj["warm"]:
                    tint=(255,140,40) if adj["warm"]>0 else (40,120,255)
                    strength=abs(adj["warm"])/100*.7
                    # W3C soft-light formula.
                    for i in range(3):
                        back=p[i]/255;front=tint[i]/255
                        curve=((16*back-12)*back+4)*back if back<=.25 else math.sqrt(back)
                        blend=back-(1-2*front)*back*(1-back) if front<=.5 else back+(2*front-1)*(curve-back)
                        p[i]=255*(back*(1-strength)+blend*strength)
                adjusted.append(tuple(round(max(0,min(255,v))) for v in p))
            rgb.putdata(adjusted)
        if adj["vig"]:
            vignette=Image.new("L",(width,height))
            # Radial gradient follows reference radii.
            radius0=min(width,height)*.35; radius1=math.hypot(width,height)/2
            values=[]
            for yy in range(height):
                for xx in range(width):
                    distance=math.hypot(xx-width/2,yy-height/2)
                    values.append(round(255*max(0,min(1,(distance-radius0)/(radius1-radius0)))*adj["vig"]/100*.85))
            vignette.putdata(values)
            rgb=Image.composite(Image.new("RGB",rgb.size),rgb,vignette)
        canvas=rgb.convert("RGBA")
        ratio=None
        if with_logo:
            lw=width*scale; lh=lw*logo.height/logo.width
            if lh>height*.3: lh=height*.3; lw=lh*logo.width/logo.height
            lw,lh=max(1,round(lw)),max(1,round(lh))
            lx=round((width-lw)/2+(adj["lx"]+(20 if lobby else 0))/100*width)
            ly=round((height*.15 if state.get("logoPos")=="top" and not lobby else height*.85-lh)+adj["ly"]/100*height)
            sample=canvas.crop((max(0,lx),max(0,ly),min(width,max(0,lx)+lw),min(height,max(0,ly)+lh)))
            ps=list(sample.getdata())[::16]
            bg=sum(lum(p) for p in ps)/max(1,len(ps))
            ratio=(max(bg,logo_l)+.05)/(min(bg,logo_l)+.05)
            scaled=logo.resize((lw,lh),R)
            alpha=scaled.getchannel("A")
            unit=width/1920
            if adj["outline"]:
                sil=Image.new("RGBA",scaled.size,(17,17,17,0));sil.putalpha(alpha)
                radius=adj["outline"]*unit
                for i in range(16):
                    angle=i/16*math.pi*2
                    canvas.alpha_composite(sil,(round(lx+math.cos(angle)*radius),round(ly+math.sin(angle)*radius)))
            if adj["shadow"]:
                shadow=Image.new("RGBA",canvas.size)
                sm=Image.new("L",canvas.size);sm.paste(alpha,(lx,ly+round(adj["shadow"]*.35*unit)))
                sm=blur(sm,adj["shadow"]*unit).point(lambda v:round(v*.65))
                shadow.putalpha(sm);canvas=Image.alpha_composite(canvas,shadow)
            canvas.alpha_composite(scaled,(lx,ly))
        for row in state.get("overlays",[]):
            layer=Image.new("RGBA",canvas.size)
            if row.get("kind")=="image":
                overlay=images["overlay:"+row["id"]].copy()
                overlay.thumbnail((max(1,round(width*row.get("scale",.3))),height),R)
            else:
                # Native text requires explicit available font bytes; do not silently change typography.
                raise ValueError("Text overlays require the panel canvas executor with bundled reference fonts.")
            opacity=row.get("opacity",1)
            overlay.putalpha(overlay.getchannel("A").point(lambda v:round(v*opacity)))
            if row.get("rotation"):overlay=overlay.rotate(-row["rotation"],expand=True,resample=Image.Resampling.BICUBIC)
            layer.alpha_composite(overlay,(round(row.get("x",.5)*width-overlay.width/2),round(row.get("y",.5)*height-overlay.height/2)))
            canvas=Image.alpha_composite(canvas,layer)
        return canvas,dict(dx=dx,dy=dy,dw=dw,dh=dh,W=width,H=height),ratio
    result={}
    crops={};contrast={}
    for key,width,height,focal,yes,scale,zoom,ck in (
        ("landArt",1920,1080,state.get("focalL",dict(x=.5,y=.5)),False,0,adj["zoomL"]/100,"L"),
        ("landLogo",1920,1080,state.get("focalL",dict(x=.5,y=.5)),True,state.get("logoScaleL",50)/100,adj["zoomL"]/100,"L"),
        ("portArt",1440,1920,state.get("focalP",dict(x=.5,y=.5)),False,0,adj["zoomP"]/100,"P"),
        ("portLogo",1440,1920,state.get("focalP",dict(x=.5,y=.5)),True,state.get("logoScaleP",80)/100,adj["zoomP"]/100,"P"),
        ("lobby",2048,1024,state.get("focalLB",dict(x=.62,y=.5)),state.get("lobbyLogo",False),.34,1,"LB")):
        result[key],crops[ck],ratio=compose(width,height,focal,yes,scale,zoom,key=="lobby")
        if yes: contrast[ck]=ratio
    result["preview"]=result["landLogo"].resize((384,216),R)
    sheet=Image.new("RGBA",(1440,608))
    s=min(1440*.88/logo.width,608*.88/logo.height)
    scaled=logo.resize((max(1,round(logo.width*s)),max(1,round(logo.height*s))),R)
    sheet.alpha_composite(scaled,((1440-scaled.width)//2,(608-scaled.height)//2))
    result["logo"]=sheet
    encoded={}
    for key,image in result.items():
        out=io.BytesIO()
        if key=="logo":image.save(out,format="PNG")
        else:
            limit=(10 if key=="lobby" else 5)*1048576
            for quality in range(92,43,-8):
                out=io.BytesIO();image.convert("RGB").save(out,format="JPEG",quality=quality)
                if out.tell()<=limit:break
            if out.tell()>limit:raise ValueError("JPEG exceeds reference byte limit.")
        encoded[key]=out.getvalue()
    return encoded,crops,contrast
