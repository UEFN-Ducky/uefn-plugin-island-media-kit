"""Use only immutable resolved Appearance colors in the native graph."""
def color_literal(rgba):
    return "0x"+"".join(format(int(v),"02x") for v in rgba[:3])

def tint_filter(rgba, alpha, render):
    """Canvas source-atop solid fill: keep the layer alpha unchanged."""
    channels=[]
    for name,value in zip(("r","g","b"),rgba[:3]):
        channels.append(name+"='clip("+name+"(X,Y)*(1-("+alpha+"))+"+render(value)+"*("+alpha+"),0,255)'")
    return "geq="+":".join(channels)+":a='alpha(X,Y)'"

def theme_filters(clip, local, colors, render):
    result=[]
    if clip.get("temp"):
        rgba=colors["amber"]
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
    if clip.get("effect")=="flash":
        rgba=colors["fg-inverse"]
        alpha="max(0,1-mod(T+"+render(local)+",1)/0.25)*"+render(.85*rgba[3])
        result.append(tint_filter(rgba,alpha,render))
    if effect=="letterbox":
        # 2.39:1 bars inside a 16:9 frame: 12.55% of the height top and bottom.
        rgba=colors["bg"]
        alpha="if(lt(Y,H*0.1255)+gte(Y,H*(1-0.1255)),"+render(rgba[3])+",0)"
        result.append(tint_filter(rgba,alpha,render))
    if effect in ("vignette", "filmic"):
        rgba=colors["bg"]
        # Canvas radial gradient is centered in output space after transforms.
        inner="min(W,H)*0.3"
        outer="hypot(W,H)/2"
        distance="hypot(X+0.5-W/2,Y+0.5-H/2)"
        alpha="min(1,max(0,("+distance+"-("+inner+"))/(("+outer+")-("+inner+"))))*"+render(.75*rgba[3])
        result.append(tint_filter(rgba,alpha,render))
    return result
