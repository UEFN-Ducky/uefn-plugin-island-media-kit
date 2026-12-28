"""Use only immutable resolved Appearance colors in the native graph.

Every tint used to be a per-pixel ``geq`` over the full frame on every frame of
every clip (about 2 fps at 720p60). Constant tints are now one lookup table per
channel; tints that vary over time or space are drawn as a tiny alpha mask (a
2x2 source for a uniform flash, one column for scan lines and bars, a quarter-size
plane for the vignette), scaled up and composited in C.
"""
from fractions import Fraction

def color_literal(rgba):
    return "0x"+"".join(format(int(v),"02x") for v in rgba[:3])

def tint_filter(rgba, alpha, render):
    """Canvas source-atop solid fill as one per-pixel stage (kept for tests and tiny masks)."""
    channels=[]
    for name,value in zip(("r","g","b"),rgba[:3]):
        channels.append(name+"='clip("+name+"(X,Y)*(1-("+alpha+"))+"+render(value)+"*("+alpha+"),0,255)'")
    return "geq="+":".join(channels)+":a='alpha(X,Y)'"

def constant_tint(rgba, alpha, render):
    """The same fill with a constant alpha: a lookup table per channel, alpha untouched."""
    a=render(alpha)
    return "lutrgb="+":".join(name+"='clip(val*(1-"+a+")+"+render(value)+"*"+a+",0,255)'" for name,value in zip(("r","g","b"),rgba[:3]))

def mask_tint(graph, source, output, prefix, rgba, alpha, sw, sh, w, h, fps, extent, render, flags="neighbor", window=None):
    """Composite a color through an alpha mask evaluated on a small plane, keeping the layer alpha.

    A mask without the clock in it is drawn and scaled once, then repeated.

    ``window`` = (start, end) in output seconds: the mask expression only runs while the clip is
    on screen; outside it the transparent fill passes through and costs nothing per pixel.
    """
    mask=prefix+"m"; up=prefix+"mu"; keep=prefix+"k"; base=prefix+"b"; alpha_plane=prefix+"a"; over=prefix+"o"
    still="T" not in alpha
    gate="" if window is None or still else ":enable='between(t,"+render(max(0.,window[0]))+","+render(window[1])+")'"
    graph.append("color=c="+color_literal(rgba)+"@0:s="+str(sw)+"x"+str(sh)+":r="+str(fps)+":d="+render(1/Fraction(str(fps)) if still else extent)+
        ",format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='255*min(1,max(0,"+alpha+"))'"+gate+"["+mask+"]")
    repeat=",loop=-1:1:0,setpts=N/("+str(fps)+"*TB),trim=end="+render(extent) if still else ""
    graph.append("["+mask+"]scale="+str(w)+":"+str(h)+":flags="+flags+repeat+"["+up+"]")
    graph.append("["+source+"]split=2["+base+"]["+keep+"]")
    graph.append("["+keep+"]alphaextract["+alpha_plane+"]")
    graph.append("["+base+"]["+up+"]overlay=0:0:format=auto:shortest=1:eof_action=pass["+over+"]")
    graph.append("["+over+"]["+alpha_plane+"]alphamerge["+output+"]")
    return output

def theme_graph(graph, source, output, prefix, clip, local, colors, render, w, h, fps, extent, window=None):
    """Append the Appearance-dependent stages for one layer; returns the output label."""
    chain=[]
    stages=[]  # (kind, payload)
    effect=clip.get("effect")
    clock="(T+"+render(local)+")"
    if clip.get("temp"):
        rgba=colors["amber" if float(clip["temp"])>0 else "blue"]
        stages.append(("chain",constant_tint(rgba,min(1,abs(float(clip["temp"]))/100*.4)*rgba[3],render)))
    if effect=="vapor":
        rgba=colors["amber"]
        stages.append(("chain",constant_tint(rgba,.18*rgba[3],render)))
    if effect=="vhs":
        rgba=colors["bg"]
        stages.append(("mask",(rgba,"if(lt(mod(Y,4),2),"+render(.2*rgba[3])+",0)",1,h,"neighbor")))
        rgba=colors["fg-inverse"]
        band="mod("+clock+"*0.35,1)*H"
        stages.append(("mask",(rgba,"if(gte(Y,"+band+")*lt(Y,("+band+")+H*0.04),"+render(.12*rgba[3])+",0)",1,h,"neighbor")))
    if effect=="flash":
        rgba=colors["fg-inverse"]
        stages.append(("mask",(rgba,"max(0,1-mod("+clock+",1)/0.25)*"+render(.85*rgba[3]),2,2,"neighbor")))
    if effect=="letterbox":
        rgba=colors["bg"]
        stages.append(("mask",(rgba,"if(lt(Y,H*0.1255)+gte(Y,H*(1-0.1255)),"+render(rgba[3])+",0)",1,h,"neighbor")))
    if effect in ("vignette","filmic"):
        rgba=colors["bg"]
        inner="min(W,H)*0.3"; outer="hypot(W,H)/2"; distance="hypot(X+0.5-W/2,Y+0.5-H/2)"
        alpha="min(1,max(0,("+distance+"-("+inner+"))/(("+outer+")-("+inner+"))))*"+render(.75*rgba[3])
        stages.append(("mask",(rgba,alpha,max(2,-(-w//4)),max(2,-(-h//4)),"bilinear")))
    if not stages:
        graph.append("["+source+"]null["+output+"]")
        return output
    current=source; index=0
    def flush(chain,target):
        graph.append("["+current+"]"+",".join(chain)+"["+target+"]")
    for kind,payload in stages:
        if kind=="chain":
            chain.append(payload); continue
        if chain:
            label=prefix+"c"+str(index); index+=1
            flush(chain,label); current=label; chain=[]
        rgba,alpha,sw,sh,flags=payload
        label=prefix+"t"+str(index); index+=1
        mask_tint(graph,current,label,prefix+"t"+str(index),rgba,alpha,sw,sh,w,h,fps,extent,render,flags,window)
        current=label
    if chain:
        flush(chain,output)
    else:
        graph.append("["+current+"]null["+output+"]")
    return output

def theme_filters(clip, local, colors, render):
    """Legacy per-pixel form (one geq per tint); the graph uses theme_graph."""
    result=[]
    if clip.get("temp"):
        rgba=colors["amber" if float(clip["temp"])>0 else "blue"]
        alpha=render(min(1,abs(float(clip["temp"]))/100*.4)*rgba[3])
        result.append(tint_filter(rgba,alpha,render))
    effect=clip.get("effect")
    clock="(T+"+render(local)+")"
    if effect=="vapor":
        rgba=colors["amber"]
        result.append(tint_filter(rgba,render(.18*rgba[3]),render))
    if effect=="vhs":
        rgba=colors["bg"]
        result.append(tint_filter(rgba,"if(lt(mod(Y,4),2),"+render(.2*rgba[3])+",0)",render))
        rgba=colors["fg-inverse"]
        band="mod("+clock+"*0.35,1)*H"
        alpha="if(gte(Y,"+band+")*lt(Y,("+band+")+H*0.04),"+render(.12*rgba[3])+",0)"
        result.append(tint_filter(rgba,alpha,render))
    if effect=="flash":
        rgba=colors["fg-inverse"]
        alpha="max(0,1-mod(T+"+render(local)+",1)/0.25)*"+render(.85*rgba[3])
        result.append(tint_filter(rgba,alpha,render))
    if effect=="letterbox":
        rgba=colors["bg"]
        alpha="if(lt(Y,H*0.1255)+gte(Y,H*(1-0.1255)),"+render(rgba[3])+",0)"
        result.append(tint_filter(rgba,alpha,render))
    if effect in ("vignette", "filmic"):
        rgba=colors["bg"]
        inner="min(W,H)*0.3"
        outer="hypot(W,H)/2"
        distance="hypot(X+0.5-W/2,Y+0.5-H/2)"
        alpha="min(1,max(0,("+distance+"-("+inner+"))/(("+outer+")-("+inner+"))))*"+render(.75*rgba[3])
        result.append(tint_filter(rgba,alpha,render))
    return result
