"""Native FFmpeg forms of the effects that effects.py describes per pixel; the picture is the same.

effects.py stays the reference (tests/render/test_fast.py compares the two). A value that changes over
time goes to a native filter as a command per frame (sendcmd), so its expression runs once per frame
instead of once per pixel.
"""
from __future__ import annotations
import math

_M=233280  # the LCG both the panel and effects.py use for glitch
_HUE=((.213,.787,-.213,.715,-.715,-.715,.072,-.072,.928),
      (.213,-.213,.143,.715,.285,.140,.072,-.072,-.283),
      (.213,-.213,-.787,.715,-.715,.715,.072,.928,.072))
_KEYS=(("rr","rg","rb"),("gr","gg","gb"),("br","bg","bb"))
_PREMUL="premultiply=inplace=1"
_STRAIGHT="unpremultiply=inplace=1"

def per_frame(target, values):
    """sendcmd stage that sets ``target``'s options from expressions of T before every frame."""
    rows=",".join("[expr] "+target+" "+key+" "+value.replace(",","\\\\,") for key,value in values)
    return "sendcmd=c='0-1000000 "+rows+"'"

def mixer(name, values):
    target="colorchannelmixer@"+name
    return per_frame(target,values)+","+target

def fade(name, expression):
    """Alpha times an expression of T (0..1)."""
    return mixer(name,[("aa","clip("+expression+",0,1)")])

def gain(effect, local, render, name):
    """Brightness of pulse and strobe: rgb*(1+k(t))."""
    from .effects import gain_expression
    k=gain_expression(effect,local,render)
    return None if k is None else mixer(name,[(key,"1+"+k) for key in ("rr","gg","bb")])

def _small_blur(sigma, shrink, w, h):
    """A wide blur on a smaller copy: averaging down and stretching back already blur by shrink²/4 (variance)."""
    inner=math.sqrt(sigma*sigma-shrink*shrink/4)/shrink
    return ("scale="+str(max(1,round(w/shrink)))+":"+str(max(1,round(h/shrink)))+":flags=area,gblur=sigma="+format(inner,".6g")+
        ":steps=3:planes=15,scale="+str(w)+":"+str(h)+":flags=bilinear")

def filters(effect, local, render, w, h, name):
    """Replacement for effect_filters on a w x h layer, or None when that one is native already."""
    if effect=="shift":
        angle="(floor(mod((T+"+render(local)+")*120,360)+0.5)*PI/180)"
        values=[]
        for keys,row in zip(_KEYS,_HUE):
            for i,key in enumerate(keys):
                base,co,si=row[i*3:i*3+3]
                values.append((key,render(base)+"+("+render(co)+")*cos("+angle+")+("+render(si)+")*sin("+angle+")"))
        return [mixer(name,values)]
    if effect=="blur":
        return ["pad=iw+40:ih+40:20:20:color=black@0",_PREMUL,_small_blur(6,2,w+40,h+40),_STRAIGHT]
    return None

def _draw(n, clock):
    """The n-th random number (0..1) of a glitch tick, jumping straight to it."""
    a,c=1,0
    for _ in range(n):
        a,c=a*9301%_M,(c*9301+49297)%_M
    return "(mod("+str(a)+"*mod(floor("+clock+"*10)*9301+49297,"+str(_M)+")+"+str(c)+","+str(_M)+")/"+str(_M)+")"

def _tint(degrees, render):
    """effects._chroma_tint with its strong saturation split into a third and a lookup times three."""
    from .effects import _matrix
    co,si=math.cos(math.radians(degrees)),math.sin(math.radians(degrees))
    hue=[b+c*co+s*si for row in _HUE for b,c,s in (row[:3],row[3:6],row[6:])]
    return ",".join((_matrix((.393,.769,.189,.349,.686,.168,.272,.534,.131),render),
        _matrix([v/3 for v in (4.935,-3.575,-.36,-1.065,2.425,-.36,-1.065,-3.575,5.64)],render),
        "lutrgb=r='clip(val*3,0,255)':g='clip(val*3,0,255)':b='clip(val*3,0,255)'",_matrix(hue,render)))

def post(graph, source, output, prefix, effect, local, render, w, h):
    """Replacement for effect_graph on the full w x h frame; False when that one is native already."""
    p="["+prefix
    if effect=="glow":
        # The halo is premultiplied: 1.2 brighter, never above its own alpha, at 60 %.
        light="min(val*0.72,153)"
        graph.append("["+source+"]"+_PREMUL+",split=2"+p+"base]"+p+"copy]")
        graph.append(p+"copy]"+_small_blur(12,4,w,h)+",lutrgb=r='"+light+"':g='"+light+"':b='"+light+"':a='val*0.6'"+p+"halo]")
        graph.append(p+"base]"+p+"halo]blend=all_mode=screen:shortest=1,"+_STRAIGHT+"["+output+"]")
        return True
    if effect=="chroma":
        graph.append("["+source+"]split=3"+p+"base]"+p+"left]"+p+"right]")
        graph.append(p+"base]"+_PREMUL+p+"now0]")
        for i,(side,cut,put,degrees) in enumerate((("left","7:0","0:0",-40),("right","0:0","7:0",150))):
            graph.append(p+side+"]"+_tint(degrees,render)+",crop=iw-7:ih:"+cut+":exact=1,pad=iw+7:ih:"+put+
                ":color=black@0,lutrgb=a='val*0.55',"+_PREMUL+p+"tint"+str(i)+"]")
            graph.append(p+"now"+str(i)+"]"+p+"tint"+str(i)+"]blend=all_mode=screen:shortest=1"+p+"now"+str(i+1)+"]")
        graph.append(p+"now2]"+_STRAIGHT+"["+output+"]")
        return True
    if effect=="glitch":
        # Seven strips of the untouched frame, each moved sideways over it while its tick glitches.
        graph.append("["+source+"]split=8"+p+"now0]"+"".join(p+"cut"+str(i)+"]" for i in range(7)))
        clock="(T+"+render(local)+")"
        for i in range(7):
            top_at=_draw(2+i*3,clock)+"*"+str(h)
            top="min("+str(h-1)+",floor("+top_at+"+0.5))"
            tall="max(1,min("+str(h)+",floor("+top_at+"+"+_draw(3+i*3,clock)+"*"+render(h*.08)+"+4.5))-"+top+")"
            move="floor(("+_draw(4+i*3,clock)+"-0.5)*"+render(w*.1)+"+0.5)"
            strip="crop@"+prefix+"strip"+str(i)
            graph.append(p+"cut"+str(i)+"]"+per_frame(strip,[("h",tall)])+","+strip+"=w=iw:h=4:x=0:y='"+top.replace("T","t")+"':exact=1"+p+"moved"+str(i)+"]")
            graph.append(p+"now"+str(i)+"]"+p+"moved"+str(i)+"]overlay=x='"+move.replace("T","t")+"':y='"+top.replace("T","t")+
                "':format=auto:shortest=1:enable='lt("+_draw(1,clock).replace("T","t")+",0.55)'"+p+"now"+str(i+1)+"]")
        graph.append(p+"now7]null["+output+"]")
        return True
    return False

def turned(tw, th, degrees, x, y, w, h):
    """Rotate a tw x th layer whose centre sits x, y pixels from the frame's: (filters, offset x, offset y).

    Only the part the frame can show is drawn. The turned box lies on whole pixels; a few transparent pixels on
    one side of the layer move it inside its box by the fraction that is left. The transparent rim also gives soft
    edges, clean because colour is premultiplied while it is mixed.
    """
    angle=math.radians(degrees); co,si=math.cos(angle),math.sin(angle)
    # The box's middle can stand on every half pixel.
    left=lambda v: abs(v*2-round(v*2))
    def miss(pad):
        a,b=pad
        return round(math.hypot(left(x-(co*a-si*b)/2),left(y-(si*a+co*b)/2)),2),abs(a)+abs(b)
    a,b=min(((a,b) for a in range(-7,8) for b in range(-7,8)),key=miss)
    dx,dy=(co*a-si*b)/2,(si*a+co*b)/2
    def axis(box, frame, shift, inside):
        middle=round((shift-inside)*2)/2
        size=max(2,min(math.ceil(box+2*abs(inside)-1e-6)+4,frame+2*math.ceil(abs(middle))+2))
        size+=(size-frame-round(middle*2))%2  # whole pixels: left = (frame-size)/2+middle
        return size,middle
    ow,ox=axis(tw*abs(co)+th*abs(si),w,x,dx); oh,oy=axis(tw*abs(si)+th*abs(co),h,y,dy)
    rim="pad=iw+"+str(2+abs(a))+":ih+"+str(2+abs(b))+":"+str(1+max(a,0))+":"+str(1+max(b,0))+":color=black@0"
    return rim+","+_PREMUL+",rotate=a="+format(angle,".12g")+":ow="+str(ow)+":oh="+str(oh)+":c=black@0,"+_STRAIGHT,ox,oy
