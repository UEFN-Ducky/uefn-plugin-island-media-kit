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

def drift(effect, clock, length, w, h, render):
    """How far a shake or pan has moved the clip at ``clock``, as FFmpeg expressions (x, y) in pixels, or None.

    It goes by a share of the frame and is added to the clip's place, as in the preview: a turned, mirrored,
    enlarged or upright clip moves as far and the same way.
    """
    if effect=="shake":
        # Same LCG as shake_offset(): seed by the 30 Hz tick; x takes the first draw, y the second.
        draw="st(0,mod(ld(0)*9301+49297,233280));"
        return tuple("(st(0,floor("+clock+"*30)*9301+49297);"+draw*nth+"(ld(0)/233280-0.5)*"+render(2*SHAKE_AMPLITUDE*side)+")"
            for nth,side in ((1,w),(2,h)))
    direction=pan_direction(effect)
    if not direction:
        return None
    k="min(1,max(0,"+clock+"/"+render(max(float(length),.001))+"))"
    return tuple("("+render(-way*PAN_TRAVEL*side)+"*(1-2*"+k+"))" if way else "0" for way,side in zip(direction,(w,h)))

def drift_reach(effect, w, h):
    """The most pixels drift() moves a clip to a side, (x, y)."""
    share=(SHAKE_AMPLITUDE,)*2 if effect=="shake" else [abs(way)*PAN_TRAVEL for way in pan_direction(effect) or (0,0)]
    return math.ceil(share[0]*w),math.ceil(share[1]*h)

def zoom_scale(effect, clock):
    """How large a zoom shows the clip at ``clock``, as an FFmpeg expression, or None."""
    return {"crash":"(1+0.3*(1-pow(1-min(1,"+clock+"/0.25),3)))","slow":"(1+0.035*"+clock+")",
        "punch":"(1+0.08*max(0,1-mod("+clock+",0.5)/0.15))"}.get(effect)

def covers(tw, th, x, y, degrees, w, h):
    """Whether a turned tw x th layer whose centre sits x, y pixels from the frame's hides the whole frame."""
    co,si=math.cos(math.radians(degrees)),math.sin(math.radians(degrees))
    corners=[(side*w/2-x,end*h/2-y) for side in (-1,1) for end in (-1,1)]
    return all(abs(co*a+si*b)<=tw/2+.5 and abs(co*b-si*a)<=th/2+.5 for a,b in corners)

def zoom_filter(effect, local, bound, render, length=None, size=None, fps=None, prefix=""):
    """Per-frame geometry on the bound-scaled layer.

    A zoom goes through zoompan, which works out its expression once per frame. The layer arrives scaled by
    ``bound``; the view is iw/zoom wide, so zoom=bound shows the output size and zoom=bound/scale(t) animates it.
    The picture keeps its outer size, so this is for a clip that covers the frame.
    """
    if effect=="mirror":
        # The left half beside its own mirror image (one branch inside the chain).
        left,right,flipped=("["+prefix+"mirror"+name+"]" for name in ("L","R","F"))
        return ("crop=ceil(iw/2):ih:0:0:exact=1,split=2"+left+right+";"+right+"hflip,crop="+
            (str(int(size[0])//2) if size else "iw")+":ih:iw-ow:0:exact=1"+flipped+";"+left+flipped+"hstack")
    scale=zoom_scale(effect,"("+render(local)+"+in/"+str(fps)+")")
    if not scale:
        return None
    if not size or not fps:
        raise ValueError("Geometry effects need the layer size and frame rate.")
    width,height=int(size[0]),int(size[1])
    out_w=max(1,round(width/bound)); out_h=max(1,round(height/bound))
    # zoom = magnification of the base content: the bound-scaled layer shows 1x at zoom=1.
    # zoompan cuts to whole pixels: the middle is that of the part it really takes.
    return ("zoompan=z='"+scale+"':x='floor((iw-floor(iw/zoom))/2+0.5)':y='floor((ih-floor(ih/zoom))/2+0.5)':d=1:s="
        +str(out_w)+"x"+str(out_h)+":fps="+str(fps))
