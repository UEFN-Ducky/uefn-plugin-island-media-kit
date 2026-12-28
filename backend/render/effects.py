"""Source Canvas CSS stages that need no Appearance or font snapshot."""
from __future__ import annotations
import math

FRAME_CACHE_ENABLED=True

def frame_setup(setup):
    """Each geq slice/plane evaluator retains registers across its pixels."""
    if not FRAME_CACHE_ENABLED:
        return setup
    return "if(eq(ld(9),N+1),0,"+setup+"st(9,N+1));"

SUPPORTED_EFFECTS = ("none", "bw", "comic", "pulse", "shift", "flash", "crash", "slow", "blur", "chroma", "glitch", "vhs", "vapor", "filmic", "vignette",
    # Effects pack (Oct 2026): camera moves, strobe, letterbox, mirror, pixelate and glow.
    "panLeft", "panRight", "panUp", "panDown", "shake", "strobe", "letterbox", "mirror", "pixelate", "glow",
    # Pro pack (Nov 2026): film grain, a focus pull at the clip start, a zoom punch every half second.
    "grain", "blurIn", "punch")
GEOMETRY_EFFECTS = ("crash", "slow", "panLeft", "panRight", "panUp", "panDown", "shake", "mirror", "punch")
POST_EFFECTS = ("chroma", "glitch", "pixelate", "glow", "grain")

def _matrix(rows, render):
    if any(abs(v)>2 for v in rows):
        channels=[]
        for channel,row in zip(("r","g","b"),(rows[:3],rows[3:6],rows[6:])):
            expression="+".join("("+render(v)+")*"+name+"(X,Y)" for name,v in zip(("r","g","b"),row))
            channels.append(channel+"='clip("+expression+",0,255)'")
        return "geq="+":".join(channels)+":a='alpha(X,Y)'"
    keys = ("rr","rg","rb","gr","gg","gb","br","bg","bb")
    return "colorchannelmixer=" + ":".join(k+"="+render(v) for k,v in zip(keys,rows))

def effect_filters(effect, local, render):
    """Stages follow source brightness/contrast/saturation; clip-local clock."""
    if effect in ("none", "pulse", "flash", "crash", "slow", "vignette", "chroma", "glitch",
                  "panLeft", "panRight", "panUp", "panDown", "shake", "strobe", "letterbox", "mirror", "pixelate", "glow",
                  "grain", "punch"):
        return []
    if effect == "blurIn":
        # Focus pull: a blur of 8 pixels at the clip start that is gone after 0.6 s (layer clock t + local), like the
        # canvas: one step for each thirtieth of a second; a step whose time is over costs nothing.
        steps, over = 18, "enable='lt(t+" + render(local) + ",0.6)'"
        left = [k for k in range(steps) if (k + 1) / 30 > float(local)]
        if not left:
            return []
        clock = "floor((t+" + render(local) + ")*30+0.01)"
        return ["pad=iw+40:ih+40:20:20:color=black@0", "premultiply=inplace=1:" + over,
                *("gblur=sigma=" + render(8 * (1 - k / steps)) + ":steps=3:planes=15:enable='eq(" + clock + "," + str(k) + ")'" for k in left),
                "unpremultiply=inplace=1:" + over]
    if effect == "vhs":
        saturation = _matrix((1.2361,-.2145,-.0216,-.0639,1.0855,-.0216,-.0639,-.2145,1.2784), render)
        return [saturation, contrast_filter(1.1, render)]
    if effect == "filmic":
        # CSS sepia(.25), followed by contrast(1.12).
        return [_matrix((.84825,.19225,.04725,.08725,.9215,.042,.068,.1335,.78275), render),
                contrast_filter(1.12, render)]
    if effect == "vapor":
        angle = math.radians(280)
        co, si = math.cos(angle), math.sin(angle)
        hue = (.213+.787*co-.213*si,.715-.715*co-.715*si,.072-.072*co+.928*si,
               .213-.213*co+.143*si,.715+.285*co+.140*si,.072-.072*co-.283*si,
               .213-.213*co-.787*si,.715-.715*co+.715*si,.072+.928*co+.072*si)
        return [_matrix(hue, render),
                _matrix((1.3935,-.3575,-.036,-.1065,1.1425,-.036,-.1065,-.3575,1.464), render)]
    if effect == "blur":
        # Canvas blur samples transparent pixels outside the drawn image and
        # averages premultiplied color. Keep the expanded halo so smaller
        # images can bleed into the surrounding transparent canvas.
        return ["pad=iw+40:ih+40:20:20:color=black@0", _premultiply(),
                "gblur=sigma=6:steps=3:planes=15", _unpremultiply()]
    if effect == "bw":
        # CSS grayscale(1), not FFmpeg's YUV luma conversion.
        return [_matrix((.2126,.7152,.0722)*3, render)]
    if effect == "comic":
        return ["lutrgb=r='clip((val-127.5)*1.7+127.5,0,255)':g='clip((val-127.5)*1.7+127.5,0,255)':b='clip((val-127.5)*1.7+127.5,0,255)'",
            _matrix((1.6296,-.572,-.0576,-.1704,1.228,-.0576,-.1704,-.572,1.7424), render)]
    if effect == "shift":
        # CSS hue-rotate(round((p*120)%360)deg), including round's half-up rule.
        angle = "(floor(mod((T+"+render(local)+")*120,360)+0.5)*PI/180)"
        co, si = "ld(0)", "ld(1)"
        cached=frame_setup("st(2,"+angle+");st(0,cos(ld(2)));st(1,sin(ld(2)));")
        rows = ((.213,.787,-.213,.715,-.715,-.715,.072,-.072,.928),
                (.213,-.213,.143,.715,.285,.140,.072,-.072,-.283),
                (.213,-.213,-.787,.715,-.715,.715,.072,.928,.072))
        channels = []
        for row in rows:
            terms = []
            for i, source in enumerate(("r(X,Y)","g(X,Y)","b(X,Y)")):
                base, cosine, sine = row[i*3:i*3+3]
                terms.append("("+render(base)+"+"+render(cosine)+"*"+co+"+"+render(sine)+"*"+si+")*"+source)
            channels.append("'"+cached+"clip("+"+".join(terms)+",0,255)'")
        return ["geq=r="+channels[0]+":g="+channels[1]+":b="+channels[2]+":a='alpha(X,Y)'"]
    raise ValueError("Unsupported source effect.")

TIME_GAIN_EFFECTS = ("pulse", "strobe")

def brightness_filter(exposure, effect, local, render):
    """Constant exposure as a lookup table; pulse/strobe add their gain in gain_graph."""
    gain=render(exposure)
    return "lutrgb=r='clip(val*"+gain+",0,255)':g='clip(val*"+gain+",0,255)':b='clip(val*"+gain+",0,255)'"

def gain_expression(effect, local, render):
    """Extra gain k(t) in 0..1 so that rgb*(1+k) is the source brightness pulse/strobe."""
    clock="(T+"+render(local)+")"
    if effect == "pulse":
        return "0.2*max(0,sin("+clock+"*PI*2))"
    if effect == "strobe":
        return "0.8*lt(mod("+clock+"*8,1),0.5)"
    return None

def gain_graph(graph, source, output, prefix, effect, local, render, width, height, fps, extent):
    """rgb*(1+k(t)) through two C blends: k as a uniform plane, multiply, then add.

    The uniform plane is a 2x2 source evaluated per frame and scaled up, so the
    per-frame expression work is four pixels instead of the whole frame.
    """
    k=gain_expression(effect,local,render)
    if k is None:
        graph.append("["+source+"]null["+output+"]")
        return output
    uniform=prefix+"gu"; scaled=prefix+"gs"; keep=prefix+"gk"; base=prefix+"gb"; product=prefix+"gp"
    value="255*min(1,max(0,"+k+"))"
    # Planar RGBA so the blends work per channel plane (packed RGBA would mix alpha bytes).
    graph.append("color=c=white:s=2x2:r="+str(fps)+":d="+render(extent)+",format=gbrap,geq=r='"+value+"':g='"+value+"':b='"+value+"':a='255'["+uniform+"]")
    graph.append("["+uniform+"]scale="+str(width)+":"+str(height)+":flags=neighbor["+scaled+"]")
    alpha_src=prefix+"ga"; alpha_plane=prefix+"gap"; summed=prefix+"gsum"
    graph.append("["+source+"]format=gbrap,split=3["+base+"]["+keep+"]["+alpha_src+"]")
    graph.append("["+alpha_src+"]alphaextract["+alpha_plane+"]")
    graph.append("["+keep+"]["+scaled+"]blend=all_mode=multiply:shortest=1["+product+"]")
    graph.append("["+base+"]["+product+"]blend=all_mode=addition:shortest=1["+summed+"]")
    # The blends also touch the alpha plane; restore the layer's own alpha.
    graph.append("["+summed+"]["+alpha_plane+"]alphamerge["+output+"]")
    return output



def contrast_filter(value, render):
    expression = "'clip((val-127.5)*"+render(value)+"+127.5,0,255)'"
    return "lutrgb=r="+expression+":g="+expression+":b="+expression


def _premultiply():
    return "geq=r='r(X,Y)*alpha(X,Y)/255':g='g(X,Y)*alpha(X,Y)/255':b='b(X,Y)*alpha(X,Y)/255':a='alpha(X,Y)'"

def _unpremultiply():
    return "geq=r='if(gt(alpha(X,Y),0),r(X,Y)*255/alpha(X,Y),0)':g='if(gt(alpha(X,Y),0),g(X,Y)*255/alpha(X,Y),0)':b='if(gt(alpha(X,Y),0),b(X,Y)*255/alpha(X,Y),0)':a='alpha(X,Y)'"

def _chroma_tint(degrees, render):
    # The panel clips at each CSS stage: sepia(1), saturate(6), hue-rotate.
    sepia = _matrix((.393,.769,.189,.349,.686,.168,.272,.534,.131), render)
    sat = _matrix((4.935,-3.575,-.36,-1.065,2.425,-.36,-1.065,-3.575,5.64), render)
    co, si = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    hue = (.213+.787*co-.213*si,.715-.715*co-.715*si,.072-.072*co+.928*si,
           .213-.213*co+.143*si,.715+.285*co+.140*si,.072-.072*co-.283*si,
           .213-.213*co-.787*si,.715-.715*co+.715*si,.072+.928*co+.072*si)
    return ",".join((sepia, sat, _matrix(hue, render)))

def effect_graph(graph, source, output, prefix, effect, local, render):
    """Canvas post-effects on transformed full-output RGBA, before clip opacity.

    Chroma's screen math runs on premultiplied channels (including alpha), then
    restores straight RGBA. Glitch copies all seven slices from the ORIGINAL
    snapshot, never from previously displaced slices. Both preserve transparency.
    """
    if effect not in POST_EFFECTS:
        graph.append("["+source+"]null["+output+"]")
        return output
    if effect == "grain":
        # Moving film grain on the colour planes only (gbrap: c0..c2 are g, b, r; alpha stays).
        graph.append("[" + source + "]noise=c0s=16:c1s=16:c2s=16:c0f=t+u:c1f=t+u:c2f=t+u[" + output + "]")
        return output
    if effect == "pixelate":
        # Canvas draws the layer into a 1/16 buffer and back up with smoothing off.
        graph.append("["+source+"]scale=iw/16:ih/16:flags=area,scale=iw*16:ih*16:flags=neighbor["+output+"]")
        return output
    if effect == "glow":
        # Canvas: screen-blend a blur(12px) brightness(1.2) copy at 60% over the layer.
        graph.append("["+source+"]split=2["+prefix+"base]["+prefix+"copy]")
        graph.append("["+prefix+"copy]"+_premultiply()+",gblur=sigma=12:steps=3:planes=15,"+_unpremultiply()+
            ",lutrgb=r='clip(val*1.2,0,255)':g='clip(val*1.2,0,255)':b='clip(val*1.2,0,255)',geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='alpha(X,Y)*0.6',"+_premultiply()+"["+prefix+"halo]")
        graph.append("["+prefix+"base]"+_premultiply()+"["+prefix+"premul]")
        graph.append("["+prefix+"premul]["+prefix+"halo]blend=all_expr='255-(255-A)*(255-B)/255':shortest=1["+prefix+"screen]")
        graph.append("["+prefix+"screen]"+_unpremultiply()+"["+output+"]")
        return output
    if effect == "chroma":
        graph.append("["+source+"]split=3["+prefix+"base]["+prefix+"left]["+prefix+"right]")
        current = prefix+"premul"
        graph.append("["+prefix+"base]"+_premultiply()+"["+current+"]")
        for i,(name,offset,degrees) in enumerate((("left",-7,-40),("right",7,150))):
            sx = "(X-("+str(offset)+"))"
            mask = "gte("+sx+",0)*lt("+sx+",W)"
            shifted = "geq=r='r("+sx+",Y)':g='g("+sx+",Y)':b='b("+sx+",Y)':a='alpha("+sx+",Y)*"+mask+"*0.55'"
            label=prefix+"tint"+str(i); mixed=prefix+"screen"+str(i)
            graph.append("["+prefix+name+"]"+_chroma_tint(degrees,render)+","+shifted+","+_premultiply()+"["+label+"]")
            graph.append("["+current+"]["+label+"]blend=all_expr='255-(255-A)*(255-B)/255':shortest=1["+mixed+"]")
            current=mixed
        graph.append("["+current+"]"+_unpremultiply()+"["+output+"]")
        return output
    graph.append("["+source+"]split=8["+prefix+"base]"+"".join("["+prefix+"slice"+str(i)+"]" for i in range(7)))
    current=prefix+"base"
    clock="(T+"+render(local)+")"
    seed="st(0,floor("+clock+"*10)*9301+49297);"
    advance="st(0,mod(ld(0)*9301+49297,233280));"
    for i in range(7):
        # First random decides whether this 100ms tick glitches at all.
        setup=seed+advance+"st(1,lt(ld(0)/233280,0.55));"+advance*(i*3)
        setup+=advance+"st(2,ld(0)/233280*H);"
        setup+=advance+"st(3,ld(0)/233280*H*0.08+4);"
        setup+=advance+"st(4,(ld(0)/233280-0.5)*W*0.1);"
        setup=frame_setup(setup)
        sx="(X-ld(4))"
        # Fractional crop bounds use pixel coverage, matching Canvas rectangles.
        coverage="max(0,min(Y+1,ld(2)+ld(3))-max(Y,ld(2)))"
        mask="ld(1)*"+coverage+"*gte("+sx+",0)*lt("+sx+",W)"
        expr=[]
        for channel in ("r","g","b","a"):
            sample=("alpha" if channel=="a" else channel)+"("+sx+",Y)"
            if channel=="a":
                sample+="*"+mask
            expr.append(channel+"='"+setup+sample+"'")
        moved=prefix+"moved"+str(i); mixed=prefix+"glitch"+str(i)
        graph.append("["+prefix+"slice"+str(i)+"]geq="+":".join(expr)+":interpolation=bilinear["+moved+"]")
        graph.append("["+current+"]["+moved+"]overlay=0:0:format=auto:shortest=1["+mixed+"]")
        current=mixed
    graph.append("["+current+"]null["+output+"]")
    return output
