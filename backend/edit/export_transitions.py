"""Frame-local transition descriptors; apply AFTER rendering transformed full layers."""
from .export_timing import length, end, opacity, ordered_clips
from ..transitions.library import NAMES as LOOKS
TRANSITIONS=("none","cross","dipBlack","dipWhite","wipe","slide","zoom","iris","wipeDown","push","pixelate",
    # Pro pack (Nov 2026)
    "wipeLeft","wipeUp","split","diagonal","clock","slideRight","slideUp","slideDown","whip","zoomOut","spin","blurDissolve",
    # The families (Dec 2026), drawn by transitions/library.py
    *LOOKS)
# Alpha-masked reveals, moving layers, zooms (zoompan) and fades among the transitions.
MASKED=("wipe","wipeDown","iris","wipeLeft","wipeUp","split","diagonal","clock")
MOVING=("slide","push","slideRight","slideUp","slideDown","whip")
ZOOMING=("zoom","zoomOut","spin")
FADING=("cross","zoom","pixelate","zoomOut","spin","blurDissolve")
OUTROS=("none","cross","dipBlack","dipWhite","pixelate")

def pixel_block(width, height):
    """Pixelate transition block: ~1/24 of the short side (45 px at 1080p); shrinks to a third at 60%."""
    return max(4, int(round(min(width, height) / 24)))

def transition(clip, local, width, height):
    name=clip.get("trans") or "none"
    if name not in TRANSITIONS:
        raise ValueError("Unknown transition.")
    duration=float(clip.get("transDur",.5))
    enabled=name!="none" and 0 <= local < duration
    k=local/duration if enabled else 1.
    name=name if enabled else "none"
    ease=1-(1-k)**3
    fast=1-(1-k)**5
    rects={"wipe":(0.,0.,width*ease,float(height)),"wipeDown":(0.,0.,float(width),height*ease),
        "wipeLeft":(width*(1-ease),0.,width*ease,float(height)),"wipeUp":(0.,height*(1-ease),float(width),height*ease),
        "split":(width*(1-ease)/2,0.,width*ease,float(height))}
    return dict(name=name,progress=k,ease=ease,
        alpha=k if name in FADING else 1.,
        clip_rect=rects.get(name),
        clip_radius=ease*(width**2+height**2)**.5/2 if name=="iris" else None,
        mask=name if name in ("diagonal","clock") else None,
        translate_x=(1-ease)*width if name in ("slide","push") else -(1-ease)*width if name=="slideRight" else (1-fast)*width if name=="whip" else 0.,
        translate_y=(1-ease)*height if name=="slideUp" else -(1-ease)*height if name=="slideDown" else 0.,
        previous_translate_x=-ease*width if name=="push" else -fast*width if name=="whip" else 0.,
        scale=.6+.4*ease if name in ("zoom","spin") else 1.5-.5*ease if name=="zoomOut" else 1.,
        rotate=-(1-ease)*90. if name=="spin" else 0.,
        blur=(1-k)*10. if name=="blurDissolve" else 8. if name=="whip" and k<.7 else 0.,
        scale_center=(width/2,height/2),
        dip_color="bg" if name=="dipBlack" else "fg-inverse" if name=="dipWhite" else None,
        dip_alpha=1-k if name in ("dipBlack","dipWhite") else 0.,
        pixel_block=(pixel_block(width,height) if k < .6 else max(2,pixel_block(width,height)//3)) if name=="pixelate" else 0)

def previous_hold(sequence, clip, local):
    if clip.get("_real"):
        return None  # the clip before is still playing under it (transitions/plan.py)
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

def fade(way,at,dur):
    """A straight fade of the alpha as a list of filters. An export of a part can begin after ``at``: the filter
    takes no time below zero, so the clock runs ahead for it by whole ticks."""
    def n(v):
        return format(float(v),".12g")
    if way=="in" and at+dur<=0:
        return []
    line="fade=t="+way+":st="+n(max(0.,at))+":d="+n(dur)+":alpha=1"
    if at>=0:
        return [line]
    ahead="round("+n(-at)+"/TB)"
    return ["setpts=PTS+"+ahead,line,"setpts=PTS-"+ahead]

def masked(graph,layer,output,tag,sw,sh,flags,alpha,w,h,fps,extent,start,dur):
    """Multiply the layer's alpha with a plane of sw x sh drawn from an expression (0..1) and scaled up."""
    def n(v):
        return format(float(v),".12g")
    mask,up,keep,base,plane,mixed_alpha=(tag+x for x in "mukbax")
    # The mask expression only runs across the transition window (plus two frames so the
    # last evaluated frame is already at e=1); outside it the white source passes through
    # untouched, which is the fully-revealed mask the layer needs after the transition.
    window="between(t,"+n(max(0,start))+","+n(start+dur+2/fps)+")"
    graph.append("color=c=white:s="+str(sw)+"x"+str(sh)+":r="+str(fps)+":d="+n(extent)+",format=gray,geq=lum='255*("+alpha+")':enable='"+window+"'["+mask+"]")
    graph.append("["+mask+"]scale="+str(w)+":"+str(h)+":flags="+flags+"["+up+"]")
    graph.append("["+layer+"]split=2["+base+"]["+keep+"]")
    graph.append("["+keep+"]alphaextract["+plane+"]")
    graph.append("["+plane+"]["+up+"]blend=all_mode=multiply:shortest=1["+mixed_alpha+"]")
    graph.append("["+base+"]["+mixed_alpha+"]alphamerge["+output+"]")
    return output

def compile_transition(graph,current,full_layer,output,clip,prefix,w,h,fps,extent,origin,previous_layer=None):
    """Inputs have GLOBAL output timestamps, canvas RGBA; source alpha not clip alpha.
    previous_layer is an already transformed frozen predecessor canvas stream;
    its opacity must be applied by caller (no fades). All labels consumed once.
    """
    from ..render.composition import composite
    from ..render.theme import color_literal
    from .export_timing import length
    from ..transitions import look, library
    def n(v):
        return format(float(v),".12g")
    name=clip.get("trans") or "none"
    if name not in TRANSITIONS:
        raise ValueError("Unknown transition.")
    start=float(clip["start"])-float(origin); span=length(clip)
    dur=float(clip.get("transDur",.5))
    clock="(T-"+n(start)+")"
    k="min(1,max(0,"+clock+"/"+n(dur)+"))" if dur>0 else "1"
    way=clip.get("transDir") or ""; curve=clip.get("transEase") or ""; soft=float(clip.get("transSoft") or 0)
    e=look.eased(k,curve) if curve else "(1-pow(1-("+k+"),3))"
    enable="gte(t,"+n(max(0,start))+")*lt(t,"+n(start+span)+")"
    family=name if name in LOOKS and dur>0 else ""
    if name in LOOKS:
        name="none"
    if family and previous_layer is not None:
        gone=prefix+"heldgo"; held=prefix+"held"
        gone_x,gone_y=map(library.whole,library.place(*library.leave(graph,previous_layer,gone,family,way,curve,start,dur,w,h,fps,extent)))
        graph.append("["+current+"]["+gone+"]overlay=x='"+gone_x+"':y='"+gone_y+"':format=auto:eof_action=pass:repeatlast=0:enable='gte(t,"+n(max(0,start))+")*lt(t,"+n(min(start+dur,start+span))+")'["+held+"]")
        current=held
    if previous_layer is not None and name not in ("none","dipBlack","dipWhite") and dur>0:
        held=prefix+"held"
        # A push carries the frozen predecessor out to the left as the incoming layer slides in.
        held_x=("-(1-pow(1-min(1,max(0,(t-"+n(start)+")/"+n(dur)+")),3))*"+n(w) if name=="push" else
                "-(1-pow(1-min(1,max(0,(t-"+n(start)+")/"+n(dur)+")),5))*"+n(w) if name=="whip" else "0")
        held_y="0"
        if (way or curve) and name in ("push","whip"):
            held_x,held_y=look.departure(name,way,look.eased(k.replace("T","t"),curve,5 if name=="whip" else 3),w,h)
        held_x,held_y=library.whole(held_x),library.whole(held_y)
        if name=="pixelate":
            # The outgoing frame breaks into the same blocks while the incoming one dissolves in.
            block=pixel_block(w,h); split=start+dur*.6
            pixel_prev=prefix+"heldpx"
            graph.append("["+previous_layer+"]pixelize=w="+str(block)+":h="+str(block)+":enable='between(t,"+n(max(0,start))+","+n(split)+")',"
                "pixelize=w="+str(max(2,block//3))+":h="+str(max(2,block//3))+":enable='between(t,"+n(split)+","+n(start+dur)+")'["+pixel_prev+"]")
            previous_layer=pixel_prev
        graph.append("["+current+"]["+previous_layer+"]overlay=x='"+held_x+"':y="+("0" if held_y=="0" else "'"+held_y+"'")+":format=auto:eof_action=pass:repeatlast=0:enable='gte(t,"+n(max(0,start))+")*lt(t,"+n(min(start+dur,start+span))+")'["+held+"]")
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
        alpha_chain+=fade("in",start,fi)
    if fo>0:
        alpha_chain+=fade("out",start+span-fo,fo)
    if name in FADING and dur>0 and curve:
        # The fade filter is a straight line: another curve comes from a plane of one grey.
        full_layer=masked(graph,full_layer,prefix+"fe",prefix+"f",2,2,"neighbor",e,w,h,fps,extent,start,dur)
    elif name in FADING and dur>0:
        alpha_chain+=fade("in",start,dur)
    if name=="blurDissolve" and dur>0:
        # Out of focus while it fades in; the panel's 10 px are those of its 1280 px wide preview.
        alpha_chain+=library.focus(prefix+"bd",start,dur,fps,extent,lambda q:(1-q)*10*max(w,h)/1280)
    if name=="whip" and dur>0:
        # Motion blur along the pan for its fast first 70 %: 28 px to each side at 1920.
        across=look.direction(name,way) in ("left","right"); reach=str(max(1,round(28*max(w,h)/1920)))
        alpha_chain.append("avgblur=sizeX="+(reach+":sizeY=1" if across else "1:sizeY="+reach)+":planes=15:enable='between(t,"+n(max(0,start))+","+n(start+dur*.7)+")'")
    if name=="pixelate" and dur>0:
        block=pixel_block(w,h); split=start+dur*.6
        alpha_chain.append("pixelize=w="+str(block)+":h="+str(block)+":enable='between(t,"+n(max(0,start))+","+n(split)+")'")
        alpha_chain.append("pixelize=w="+str(max(2,block//3))+":h="+str(max(2,block//3))+":enable='between(t,"+n(split)+","+n(start+dur)+")'")
    # Outro: how the clip leaves over its last transOutDur seconds.
    outro=clip.get("transOut") or "none"
    leaving=clip.get("_exit") if outro=="exit" else None  # pushed out by the clip after it (transitions/plan.py)
    if leaving:
        outro="none"
        leave_at=start+float(leaving["at"]); leave_for=float(leaving["d"])
        if leaving["name"]=="pixelate":
            block=pixel_block(w,h); split=leave_at+leave_for*.6
            for size,a,b in ((block,leave_at,split),(max(2,block//3),split,leave_at+leave_for)):
                alpha_chain.append("pixelize=w="+str(size)+":h="+str(size)+":enable='between(t,"+n(max(0,a))+","+n(max(0,b))+")'")
    if outro not in OUTROS:
        raise ValueError("Unknown outro.")
    out_dur=min(float(clip.get("transOutDur",.5)),span) if outro!="none" else 0.
    out_start=start+span-out_dur
    if outro in ("cross","pixelate") and out_dur>0:
        alpha_chain+=fade("out",out_start,out_dur)
    if outro=="pixelate" and out_dur>0:
        block=pixel_block(w,h); split=out_start+out_dur*.4
        alpha_chain.append("pixelize=w="+str(max(2,block//3))+":h="+str(max(2,block//3))+":enable='between(t,"+n(out_start)+","+n(split)+")'")
        alpha_chain.append("pixelize=w="+str(block)+":h="+str(block)+":enable='between(t,"+n(split)+","+n(start+span)+")'")
    layer=prefix+"incoming"
    geometric=name in MASKED+MOVING+ZOOMING and dur>0
    chain=list(alpha_chain)
    # Every geometric transition is C-speed: wipes and the iris multiply the layer
    # alpha with a mask drawn on a one-row, one-column or quarter-size plane; slides
    # and pushes move the overlay position; the zoom-in is a zoompan on a padded layer.
    # ``e`` already evaluates to 1 outside the window, so no enable gating is needed.
    position_x="0"; position_y="0"
    if geometric and name in MASKED:
        quarter_w,quarter_h=str(max(2,-(-w//4))),str(max(2,-(-h//4)))
        if name=="wipe":
            sw,sh,flags,alpha=str(w),1,"neighbor","lt((X+0.5)/W,"+e+")"
        elif name=="wipeDown":
            sw,sh,flags,alpha=1,str(h),"neighbor","lt((Y+0.5)/H,"+e+")"
        elif name=="wipeLeft":
            sw,sh,flags,alpha=str(w),1,"neighbor","gte((X+0.5)/W,1-"+e+")"
        elif name=="wipeUp":
            sw,sh,flags,alpha=1,str(h),"neighbor","gte((Y+0.5)/H,1-"+e+")"
        elif name=="split":
            sw,sh,flags,alpha=str(w),1,"neighbor","lt(abs((X+0.5)/W-0.5)*2,"+e+")"
        elif name=="diagonal":
            sw,sh,flags,alpha=quarter_w,quarter_h,"bilinear","lt(((X+0.5)/W+(Y+0.5)/H)/2,"+e+")"
        elif name=="clock":
            # Sweeps clockwise from the top: the angle from straight up, as a fraction of a turn.
            angle="mod(atan2(((X+0.5)/W-0.5)*"+n(w)+",-((Y+0.5)/H-0.5)*"+n(h)+")+2*PI,2*PI)/(2*PI)"
            sw,sh,flags,alpha=quarter_w,quarter_h,"bilinear","lt("+angle+","+e+")"
        else:
            sw,sh,flags,alpha=quarter_w,quarter_h,"bilinear","lt(hypot(((X+0.5)/W-0.5)*"+n(w)+",((Y+0.5)/H-0.5)*"+n(h)+"),"+e+"*"+n((w*w+h*h)**.5/2)+")"
        if way or soft:
            sw,sh,flags,alpha=look.mask(name,way,soft,e,w,h)
        if chain:
            pre=prefix+"wpre"
            graph.append("["+full_layer+"]"+",".join(chain)+"["+pre+"]")
            full_layer=pre
        masked(graph,full_layer,layer,prefix+"w",sw,sh,flags,alpha,w,h,fps,extent,start,dur)
    elif geometric and name in MOVING:
        et=e.replace("T","t"); fast="(1-pow(1-("+k.replace("T","t")+"),5))"
        if name in ("slide","push"):
            position_x="(1-"+et+")*"+n(w)
        elif name=="slideRight":
            position_x="-(1-"+et+")*"+n(w)
        elif name=="slideUp":
            position_y="(1-"+et+")*"+n(h)
        elif name=="slideDown":
            position_y="-(1-"+et+")*"+n(h)
        else:
            position_x="(1-"+fast+")*"+n(w)
        if way or curve:
            position_x,position_y=look.arrival(name,way,look.eased(k.replace("T","t"),curve,5 if name=="whip" else 3),w,h)
        graph.append("["+full_layer+"]"+(",".join(chain) if chain else "null")+"["+layer+"]")
    elif geometric and name in ZOOMING:
        # Content shrinks to 60% at the start and grows to 100%: pad to 1/0.6 of the frame,
        # then zoompan with zoom = z(t)/0.6 (always >= 1) back to the output size. Only the
        # transition window goes through the resampler; the rest of the clip is concatenated
        # untouched so frames after the zoom stay pixel-exact.
        window_end=start+min(dur,span)
        # An export range may begin inside the transition: count the part before it too.
        seen="(in/"+str(fps)+("+"+n(-start) if start<0 else "")+")"
        eased="(1-pow(1-min(1,max(0,"+seen+"/"+n(dur)+")),3))"
        if curve:
            eased=look.eased("min(1,max(0,"+seen+"/"+n(dur)+"))",curve)
        pre=prefix+"zpre"; head=prefix+"zhead"; tail=prefix+"ztail"; zoomed=prefix+"zz"; rest=prefix+"zr"
        graph.append("["+full_layer+"]"+(",".join(chain) if chain else "null")+"["+pre+"]")
        graph.append("["+pre+"]split=2["+head+"]["+tail+"]")
        if name=="zoomOut":
            # Starts 1.5x and settles to 1x: zoompan magnifies, no padding needed.
            framing="zoompan=z='(1.5-.5*"+eased+")':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':d=1:s="+str(w)+"x"+str(h)+":fps="+str(fps)
        else:
            pad_w=int(round(w/.6)); pad_h=int(round(h/.6))
            framing=("pad="+str(pad_w)+":"+str(pad_h)+":"+str((pad_w-w)//2)+":"+str((pad_h-h)//2)+":color=black@0,"
                "zoompan=z='(.6+.4*"+eased+")/0.6':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':d=1:s="+str(w)+"x"+str(h)+":fps="+str(fps))
        spin=""
        if name=="spin":
            # A quarter turn in about the frame centre while it grows and fades in.
            spin=",rotate=a='-pow(1-min(1,max(0,(t-"+n(start)+")/"+n(dur)+")),3)*PI/2':c=black@0"
            if curve:
                spin=",rotate=a='-(1-"+e.replace("T","t")+")*PI/2':c=black@0"
        graph.append("["+head+"]trim=end="+n(window_end)+","+framing+",setpts=PTS+"+n(max(0,start))+"/TB"+spin+",setpts=PTS-STARTPTS["+zoomed+"]")
        # concat only joins without a gap when both parts start at 0; the clip's own start comes after.
        graph.append("["+tail+"]trim=start="+n(window_end)+",setpts=PTS-STARTPTS["+rest+"]")
        graph.append("["+zoomed+"]["+rest+"]concat=n=2:v=1:a=0,setpts=PTS+"+n(max(0,start))+"/TB["+layer+"]")
    else:
        graph.append("["+full_layer+"]"+(",".join(chain) if chain else "null")+"["+layer+"]")
    resized=False
    if family:
        came=prefix+"came"
        current,position_x,position_y,resized=library.enter(graph,layer,came,current,family,clip,prefix,start,dur,w,h,fps,extent,masked)
        layer=came
    if leaving and leaving["name"] in LOOKS:
        away=prefix+"away"
        x,y,turned=library.leave(graph,layer,away,leaving["name"],leaving.get("transDir") or "",leaving.get("transEase") or "",leave_at,leave_for,w,h,fps,extent)
        position_x,position_y=(own if move=="0" else move if own=="0" else own+"+"+move for own,move in ((position_x,x),(position_y,y)))
        layer=away; resized=resized or turned
    position_x,position_y=library.place(position_x,position_y,resized)
    if leaving and leaving["name"] in ("push","whip"):
        gone="min(1,max(0,(t-"+n(leave_at)+")/"+n(leave_for)+"))"
        away=look.departure(leaving["name"],leaving.get("transDir") or "",look.eased(gone,leaving.get("transEase") or "",5 if leaving["name"]=="whip" else 3),w,h)
        position_x,position_y=(own if move=="0" else move if own=="0" else own+"+"+move for own,move in zip((position_x,position_y),away))
    position_x,position_y=library.whole(position_x),library.whole(position_y)
    outro_dip=outro in ("dipBlack","dipWhite") and out_dur>0
    after_in=prefix+"outpre" if outro_dip else output
    veiled=family and "veil" in library.LOOKS[family]
    mixed=prefix+"mixed" if name in ("dipBlack","dipWhite") or veiled else after_in
    composite(graph,current,layer,mixed,prefix,dict(blend=clip.get("blend","source-over"),x=position_x,y=position_y,enable=enable),w,h,fps,n(extent))
    if veiled:
        library.veil(graph,mixed,after_in,family,clip,prefix,start,dur,w,h,fps,extent)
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
        graph.append("["+mixed+"]["+faded+"]overlay=0:0:format=auto:eof_action=pass:repeatlast=0:enable='"+enable+"'["+after_in+"]")
    if outro_dip:
        rgba=clip.get("_outro_rgba")
        if rgba is None:
            raise ValueError("Resolved frozen outro color is required.")
        ko="min(1,max(0,(T-"+n(out_start)+")/"+n(out_dur)+"))"
        dip=prefix+"odip"; faded=prefix+"odipfade"
        graph.append("color=c="+color_literal(rgba)+":s=2x2:r="+str(fps)+":d="+n(extent)+",format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='alpha(X,Y)*("+ko+")'["+dip+"]")
        graph.append("["+dip+"]scale="+str(w)+":"+str(h)+":flags=neighbor["+faded+"]")
        graph.append("["+after_in+"]["+faded+"]overlay=0:0:format=auto:eof_action=pass:repeatlast=0:enable='gte(t,"+n(max(0,out_start))+")*lt(t,"+n(start+span)+")'["+output+"]")
    return output
