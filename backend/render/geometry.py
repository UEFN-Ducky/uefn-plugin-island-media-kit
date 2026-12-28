"""Bounded frame-local geometry: crash/slow zooms, pans, shake and mirror."""
import math

MAX_LAYER_PIXELS=64_000_000  # one scaled RGBA frame past this (256 MB) is refused with a clear message

def visible_part(sw, sh, tw, th, w, h, dx, dy, flip=False):
    """What the frame shows of a layer far larger than it: (crop in source pixels, its scaled size, how far
    its centre sits from the layer's). Scaling only that keeps a 10x zoom as cheap as the frame itself."""
    def axis(source, target, frame, shift, mirrored):
        k=target/source
        low=target/2-frame/2-shift
        high=low+frame
        if mirrored:
            low,high=target-high,target-low
        a=min(max(0,2*math.floor((low/k-4)/2)),source)
        b=max(min(source,2*math.ceil((high/k+4)/2)),0)
        if b-a<2:  # off screen: a sliver that stays off screen
            a,b=0,min(source,2)
        centre=(a+b)/2*k-target/2
        return a,b-a,max(1,round((b-a)*k)),-centre if mirrored else centre
    x,cw,ow,cx=axis(sw,tw,w,dx,flip)
    y,ch,oh,cy=axis(sh,th,h,dy,False)
    return (cw,ch,x,y),(ow,oh),(cx,cy)

PAN_ZOOM=1.1
PAN_TRAVEL=.04
SHAKE_AMPLITUDE=.03
PUNCH_ZOOM=1.08  # zoom punch: +8 % on every half second, easing back over 0.15 s

def pan_direction(effect):
    return {"panLeft":(-1,0),"panRight":(1,0),"panUp":(0,-1),"panDown":(0,1)}.get(effect)

def zoom_bound(effect, length):
    if effect=="crash":
        return 1.3
    if effect=="slow":
        return 1+.035*length
    if effect=="punch":
        return PUNCH_ZOOM
    if pan_direction(effect):
        return PAN_ZOOM
    return 1.

def pan_offset(effect, local, length):
    """Output-space offset of the content centre, in fractions of W/H, at clip-local time."""
    direction=pan_direction(effect)
    if not direction:
        return (0.,0.)
    k=min(1.,max(0.,float(local)/max(float(length),.001)))
    travel=PAN_TRAVEL*(1-2*k)
    return (-direction[0]*travel if direction[0] else 0., -direction[1]*travel if direction[1] else 0.)

def shake_offset(local):
    """Deterministic 30 Hz jitter (same LCG as the glitch effect), fractions of W/H."""
    r=int(float(local)*30)*9301+49297
    def rnd():
        nonlocal r
        r=(r*9301+49297)%233280
        return r/233280
    return ((rnd()-.5)*2*SHAKE_AMPLITUDE,(rnd()-.5)*2*SHAKE_AMPLITUDE)

def zoom_filter(effect, local, bound, render, length=None, size=None, fps=None, prefix="", area=(1., 1.)):
    """Per-frame geometry on the bound-scaled layer.

    zoompan evaluates its zoom/x/y expressions in C once per frame, where the
    previous geq version evaluated an expression per pixel (about 2 fps at
    720p60). The layer arrives scaled by ``bound``; the view is iw/zoom wide, so
    zoom=bound shows the output size and zoom=bound/scale(t) animates it.

    area: how many times wider and higher the layer is than the clip's own picture (hooks.picture). Pans and
    shakes go by a share of the clip's own picture.
    """
    own_w,own_h=("iw/zoom" if area[0]==1 else "iw/zoom/"+render(area[0])),("ih/zoom" if area[1]==1 else "ih/zoom/"+render(area[1]))
    if effect=="mirror":
        # The left half beside its own mirror image (one branch inside the chain).
        left,right,flipped=("["+prefix+"mirror"+name+"]" for name in ("L","R","F"))
        return ("crop=ceil(iw/2):ih:0:0:exact=1,split=2"+left+right+";"+right+"hflip,crop="+
            (str(int(size[0])//2) if size else "iw")+":ih:iw-ow:0:exact=1"+flipped+";"+left+flipped+"hstack")
    if effect not in ("crash","slow","shake","punch") and not pan_direction(effect):
        return None
    if not size or not fps:
        raise ValueError("Geometry effects need the layer size and frame rate.")
    width,height=int(size[0]),int(size[1])
    clock="("+render(local)+"+in/"+str(fps)+")"
    if effect=="shake":
        amp=SHAKE_AMPLITUDE
        pad="pad=iw*"+render(1+2*amp)+":ih*"+render(1+2*amp)+":iw*"+render(amp)+":ih*"+render(amp)+":color=black@0"
        zoom=render(1+2*amp)
        # Same LCG as shake_offset(): seed by the 30 Hz tick; x takes the first draw, y the second.
        seed="st(0,floor("+clock+"*30)*9301+49297);st(0,mod(ld(0)*9301+49297,233280));"
        first="(ld(0)/233280-0.5)*2*"+render(amp)
        second="st(0,mod(ld(0)*9301+49297,233280));(ld(0)/233280-0.5)*2*"+render(amp)
        # A clip that is not stretched keeps the export it always had: its middle is taken from the width, which
        # puts a 16:9 picture 12 px too high at 720p. The preview has it in the middle.
        middle="(iw-iw/zoom)/2" if tuple(area)==(1,1) else "(ih-ih/zoom)/2"
        x="'"+seed+"(iw-iw/zoom)/2-("+first+")*"+own_w+"'"
        y="'"+seed+second.replace(";(","; (").split("; ")[0]+";"+middle+"-("+second.split(";",1)[1]+")*"+own_h+"'"
        return pad+",zoompan=z="+zoom+":x="+x+":y="+y+":d=1:s="+str(width)+"x"+str(height)+":fps="+str(fps)
    direction=pan_direction(effect)
    if direction:
        k="min(1,max(0,"+clock+"/"+render(max(float(length or 0),.001))+"))"
        travel="("+render(PAN_TRAVEL)+"*(1-2*"+k+"))"
        shift_x=("(-("+str(direction[0])+")*"+travel+"*"+own_w+")") if direction[0] else "0"
        shift_y=("(-("+str(direction[1])+")*"+travel+"*"+own_h+")") if direction[1] else "0"
        out_w=max(1,round(width/bound)); out_h=max(1,round(height/bound))
        return ("zoompan=z="+render(bound)+":x='(iw-iw/zoom)/2-"+shift_x+"':y='(ih-ih/zoom)/2-"+shift_y+
            "':d=1:s="+str(out_w)+"x"+str(out_h)+":fps="+str(fps))
    if effect=="punch":
        scale="(1+0.08*max(0,1-mod("+clock+",0.5)/0.15))"
    else:
        scale="(1+0.3*(1-pow(1-min(1,"+clock+"/0.25),3)))" if effect=="crash" else "(1+0.035*"+clock+")"
    out_w=max(1,round(width/bound)); out_h=max(1,round(height/bound))
    # zoom = magnification of the base content: the bound-scaled layer shows 1x at zoom=1.
    return ("zoompan=z='"+scale+"':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':d=1:s="
        +str(out_w)+"x"+str(out_h)+":fps="+str(fps))
