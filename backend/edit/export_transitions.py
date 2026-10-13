"""Frame-local transition descriptors; apply AFTER rendering transformed full layers."""
from .export_timing import length, end, opacity, ordered_clips
TRANSITIONS=("none","cross","dipBlack","dipWhite","wipe","slide","zoom","iris","wipeDown","push")

def transition(clip, local, width, height):
    name=clip.get("trans") or "none"
    if name not in TRANSITIONS:
        raise ValueError("Unknown transition.")
    duration=float(clip.get("transDur",.5))
    enabled=name!="none" and 0 <= local < duration
    k=local/duration if enabled else 1.
    name=name if enabled else "none"
    ease=1-(1-k)**3
    return dict(name=name,progress=k,ease=ease,
        alpha=k if name in ("cross","zoom") else 1.,
        clip_rect=(0.,0.,width*ease,float(height)) if name=="wipe" else (0.,0.,float(width),height*ease) if name=="wipeDown" else None,
        clip_radius=ease*(width**2+height**2)**.5/2 if name=="iris" else None,
        translate_x=(1-ease)*width if name in ("slide","push") else 0.,
        previous_translate_x=-ease*width if name=="push" else 0.,
        scale=.6+.4*ease if name=="zoom" else 1.,
        scale_center=(width/2,height/2),
        dip_color="bg" if name=="dipBlack" else "fg-inverse" if name=="dipWhite" else None,
        dip_alpha=1-k if name in ("dipBlack","dipWhite") else 0.)

def previous_hold(sequence, clip, local):
    tr=transition(clip,local,1,1)
    if tr["name"] in ("none","dipBlack","dipWhite"):
        return None
    on=[q for q in ordered_clips(sequence) if q["track"]==clip["track"]]
    prev=next((q for q in on if q["id"]!=clip["id"]
               and abs(end(q)-float(clip["start"]))<.05),None)
    if prev is None:
        return None
    p=length(prev)-.001
    return dict(clip=prev,local=p,opacity=float(prev.get("opacity",1)),
                requested_source=float(prev["in"])+p*float(prev["speed"]),
                held_video_source=float(prev["out"])-.04)

def frame_layers(sequence,time,width,height):
    """Ordered paint operations including held predecessor BEFORE incoming layer."""
    result=[]
    for clip in ordered_clips(sequence):
        p=float(time)-float(clip["start"])
        if not 0<=p<length(clip):
            continue
        a=opacity(clip,p)
        held=previous_hold(sequence,clip,p)
        if held and held["opacity"]>.001:
            result.append(dict(**held,transition=transition(held["clip"],length(held["clip"]),width,height),hold=True))
        if a<=.001:
            continue
        result.append(dict(clip=clip,local=p,opacity=a,
            transition=transition(clip,p,width,height),hold=False))
    return result

def compile_transition(graph,current,full_layer,output,clip,prefix,w,h,fps,extent,origin,previous_layer=None):
    """Inputs have GLOBAL output timestamps, canvas RGBA; source alpha not clip alpha.
    previous_layer is an already transformed frozen predecessor canvas stream;
    its opacity must be applied by caller (no fades). All labels consumed once.
    """
    from ..render.composition import composite
    from ..render.theme import color_literal
    from .export_timing import length
    def n(v):
        return format(float(v),".12g")
    name=clip.get("trans") or "none"
    if name not in TRANSITIONS:
        raise ValueError("Unknown transition.")
    start=float(clip["start"])-float(origin); span=length(clip)
    dur=float(clip.get("transDur",.5))
    clock="(T-"+n(start)+")"
    k="min(1,max(0,"+clock+"/"+n(dur)+"))" if dur>0 else "1"
    e="(1-pow(1-("+k+"),3))"
    enable="gte(t,"+n(max(0,start))+")*lt(t,"+n(start+span)+")"
    if previous_layer is not None and name not in ("none","dipBlack","dipWhite") and dur>0:
        held=prefix+"held"
        # A push carries the frozen predecessor out to the left as the incoming layer slides in.
        held_x="0" if name!="push" else "-(1-pow(1-min(1,max(0,(t-"+n(start)+")/"+n(dur)+")),3))*"+n(w)
        graph.append("["+current+"]["+previous_layer+"]overlay=x='"+held_x+"':y=0:format=auto:eof_action=pass:repeatlast=0:enable='gte(t,"+n(max(0,start))+")*lt(t,"+n(min(start+dur,start+span))+")'["+held+"]")
        current=held
    opacity_value=float(clip.get("opacity",1))
    fi=float(clip.get("fadeIn",0)); fo=float(clip.get("fadeOut",0))
    incoming_opacity=n(opacity_value)
    if fi:
        incoming_opacity+="*min(1,max(0,"+clock+"/"+n(fi)+"))"
    if fo:
        incoming_opacity+="*min(1,max(0,("+n(span)+"-"+clock+")/"+n(fo)+"))"
    # Opacity, fades and the dissolve ramp are linear alpha scalings: the C fade
    # filter and a constant alpha mixer replace the former full-frame expression.
    alpha_chain=[]
    if opacity_value!=1:
        # Same lookup as static_composite so both paths round identically.
        alpha_chain.append("lut=a='val*"+n(opacity_value)+"'")
    if fi>0:
        alpha_chain.append("fade=t=in:st="+n(start)+":d="+n(fi)+":alpha=1")
    if fo>0:
        alpha_chain.append("fade=t=out:st="+n(start+span-fo)+":d="+n(fo)+":alpha=1")
    if name in ("cross","zoom") and dur>0:
        alpha_chain.append("fade=t=in:st="+n(start)+":d="+n(dur)+":alpha=1")
    sx="X"; sy="Y"; mask="1"
    if name=="wipe":
        mask="lt(X,"+n(w)+"*"+e+")"
    elif name=="wipeDown":
        mask="lt(Y,"+n(h)+"*"+e+")"
    elif name=="iris":
        mask="lt(hypot(X+0.5-"+n(w/2)+",Y+0.5-"+n(h/2)+"),"+e+"*"+n((w*w+h*h)**.5/2)+")"
    elif name in ("slide","push"):
        sx="(X-(1-"+e+")*"+n(w)+")"
    elif name=="zoom":
        z="(.6+.4*"+e+")"
        sx="((X-"+n(w/2)+")/"+z+"+"+n(w/2)+")"
        sy="((Y-"+n(h/2)+")/"+z+"+"+n(h/2)+")"
    if name in ("slide","push","zoom"):
        mask="gte("+sx+",0)*lt("+sx+","+n(w)+")*gte("+sy+",0)*lt("+sy+","+n(h)+")"
    layer=prefix+"incoming"
    geometric=name in ("wipe","wipeDown","iris","slide","push","zoom") and dur>0
    chain=list(alpha_chain)
    if geometric:
        # The sampling expression only runs while the transition is in progress.
        window="between(t,"+n(start)+","+n(start+min(dur,span))+")"
        chain.append("geq=r='r("+sx+","+sy+")':g='g("+sx+","+sy+")':b='b("+sx+","+sy+")':a='alpha("+sx+","+sy+")*("+mask+")':interpolation=bilinear:enable='"+window+"'")
    graph.append("["+full_layer+"]"+(",".join(chain) if chain else "null")+"["+layer+"]")
    mixed=prefix+"mixed" if name in ("dipBlack","dipWhite") else output
    composite(graph,current,layer,mixed,prefix,dict(blend=clip.get("blend","source-over"),x="0",y="0",enable=enable),w,h,fps,n(extent))
    if name in ("dipBlack","dipWhite"):
        # Exact immutable resolved dip RGBA is supplied by the graph orchestrator.
        rgba=clip.get("_transition_rgba")
        if rgba is None:
            raise ValueError("Resolved frozen dip color is required.")
        enable+="*gt("+incoming_opacity.replace("T","t")+",0.001)"
        dip=prefix+"dip"; faded=prefix+"dipfade"
        # The dip is a uniform colour whose alpha follows the clock: evaluate it on a
        # 2x2 source and scale up, instead of a per-pixel expression over the frame.
        graph.append("color=c="+color_literal(rgba)+":s=2x2:r="+str(fps)+":d="+n(extent)+",format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='alpha(X,Y)*(1-("+k+"))'["+dip+"]")
        graph.append("["+dip+"]scale="+str(w)+":"+str(h)+":flags=neighbor["+faded+"]")
        graph.append("["+mixed+"]["+faded+"]overlay=0:0:format=auto:eof_action=pass:repeatlast=0:enable='"+enable+"'["+output+"]")
    return output
