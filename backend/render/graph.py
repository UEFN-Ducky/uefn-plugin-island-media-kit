"""Compile frozen timelines to managed FFmpeg; never consume preview proxies.

Unsupported Canvas operations are rejected before execution rather than omitted.
"""
from __future__ import annotations
import math
from fractions import Fraction
from . import fast, hooks
from .spec import CLIP_DEFAULTS
from .effects import SUPPORTED_EFFECTS, effect_filters, brightness_filter, effect_graph, TIME_GAIN_EFFECTS
from .composition import SUPPORTED_BLENDS, composite
from .theme import color_literal, theme_graph
from .geometry import MAX_LAYER_PIXELS, covers, drift, drift_reach, visible_part, zoom_bound, zoom_filter, zoom_scale
from ..media.export_audio import compile_audio
from ..edit.export_transitions import compile_transition, previous_hold, TRANSITIONS
from ..edit.export_timing import clip_window
from ..edit.anim import expression as anim_expression, bounds as anim_bounds

STATIC_STILL_EFFECTS=frozenset(("none","bw","comic","blur","chroma","vapor","filmic","vignette"))
# Each video/audio clip opens its own seeked input: a 3.7 h capture is read only
# around the seconds a clip uses, instead of being decoded from zero per segment.
SEEK_MARGIN=1.0
# Effects that step (glitch, strobe, shake, punch) read the clock a hair past the step, so rounding never
# decides which side a frame is on: a part of the video steps on the same frames as the whole.
PAST_STEP=1e-6

def clip_input_key(c):
    return "clip:"+str(c["id"])

# FFmpeg's built-in VP8/VP9 decoders ignore the WebM alpha plane (BlockAdditional), so a
# transparent overlay would composite as a black box. libvpx decodes it as yuva420p.
_ALPHA_DECODERS={"vp9":"libvpx-vp9","vp8":"libvpx"}

def source_decoder(m):
    """Input options (before -i) that keep a video source's alpha channel."""
    name=_ALPHA_DECODERS.get(str((m or {}).get("video_codec") or (m or {}).get("codec") or "").lower())
    return ["-c:v",name] if name and (m or {}).get("kind")=="video" else []

class UnsupportedComposition(ValueError):
    pass

def num(value):
    n = float(value)
    if not math.isfinite(n):
        raise ValueError("Nonfinite timeline value.")
    return format(n, ".12g")

def static_composite(graph,current,layer,output,c,index,w,h,fps,extent,origin):
    """An unmodified transition samples integer pixels and preserves alpha."""
    if c.get("trans","none")!="none" or c.get("transOut","none")!="none" or c.get("fadeIn",0) or c.get("fadeOut",0):
        return False
    opacity=float(c.get("opacity",1))
    alpha=min(1,max(0,opacity)) if opacity>.001 else 0
    if alpha!=1:
        adjusted=str(index)+"opacity"
        graph.append("["+layer+"]lut=a='val*"+num(alpha)+"'["+adjusted+"]")
        layer=adjusted
    start=float(c["start"])-origin
    span=hooks.clip_length(c)
    enable="gte(t,"+num(max(0,start))+")*lt(t,"+num(start+span)+")"
    composite(graph,current,layer,output,index,dict(blend=c.get("blend","source-over"),x="0",y="0",enable=enable),w,h,fps,num(extent))
    return True

def _clock(request):
    """(fps, video frames, audio samples, seconds, first second) of an export."""
    fps=Fraction(request["output"]["fps"])
    count=math.ceil(Fraction(str(float(request["range"]["duration"])))*fps)
    return fps,count,round(Fraction(count*48000,1)/fps),float(Fraction(count,1)/fps),float(request["range"]["start"])

def _clip_input(c, m, path):
    """A clip's own seeked input: (its first second in the source, FFmpeg arguments)."""
    offset=max(0.,float(c["in"])-SEEK_MARGIN)
    seek=["-ss",num(offset)] if offset>0 else []
    return offset,[*seek,"-t",num(float(c["out"])+SEEK_MARGIN-offset),*source_decoder(m),"-protocol_whitelist","file,pipe","-i",str(path)]

def grid_shift(request, c):
    """Seconds a clip's frames run ahead of its clock. A clip starting between two frames is drawn from the frame
    before, and a part of the video (range.grid = the whole export's start) keeps the frames it has there."""
    window=request["range"]
    if "grid" not in window or float(c["start"])>=float(window["start"]):
        return 0.
    late=(float(c["start"])-max(0.,float(window["grid"])))*float(Fraction(request["output"]["fps"]))
    # A clip already running when the export starts begins on its first frame.
    return 0. if late<=0 else (late-math.floor(late+PAST_STEP))/float(Fraction(request["output"]["fps"]))

def compile_sound(request, paths):
    """The export's sound alone, ending in [aout]; the picture's parts are joined to it without encoding again."""
    request=hooks.prepared(request)
    _,count,samples,extent,_=_clock(request)
    media={m["id"]:m for m in request["media"]}
    clips=[{**CLIP_DEFAULTS,**c} for c in request["sequence"]["clips"]]
    clips=[c for c in clips if (media.get(c.get("mediaId")) or {}).get("kind") in ("video","audio")]
    loudness=request["output"].get("loudness")
    heard={row["clip_id"] for row in compile_audio(request,{clip_input_key(c):0 for c in clips},samples,extent)["clip_observations"]}
    argv,inputs,offsets=["-copyts"],{},{}
    for c in clips:
        if c["id"] in heard:
            key=clip_input_key(c); inputs[key]=len(inputs)
            offsets[key],more=_clip_input(c,media[c["mediaId"]],paths[c["mediaId"]])
            argv+=more
    plan=compile_audio(request,inputs,samples,extent,input_offsets=offsets,loudness=loudness)
    return dict(input_arguments=argv,inputs=len(inputs),filter_complex=";".join(plan["graph"]),frame_count=count,sample_count=samples,
        duration=extent,audio_observations=plan["clip_observations"])

def compile_graph(request, paths, text_resources=None, defer_text_resources=False, sound=True):
    """``sound=False`` leaves [aout] and everything only heard out. A part of a video brings the whole
    one along as request["whole"]: features look up captions and tracked clips there."""
    request = hooks.prepared(request)
    whole = dict(request["whole"],range=request["range"]) if request.get("whole") else request
    spec, seq = request["output"], request["sequence"]
    w, h = int(spec["width"]), int(spec["height"])
    fps,count,samples,extent,origin = _clock(request)
    media = {m["id"]:m for m in request["media"]}
    context=request.get("render_context")
    colors=context["colors"] if context else None
    lanes = seq.get("lanes") or []
    clips = [{**CLIP_DEFAULTS, **c} for c in seq["clips"]]
    text_resources=text_resources or {}
    paths=dict(paths)
    animations={}
    raster_text_ids=set()
    clips=[c for c in clips if c.get("kind")!="text" or clip_window(c,origin,extent) is not None]
    for c in clips:
        if c.get("kind")!="text":
            continue
        if not context:
            raise UnsupportedComposition("Text needs frozen font and line metrics.")
        resource=text_resources.get(c["id"])
        if resource is None:
            if not defer_text_resources:
                raise UnsupportedComposition("Prepared exact text resource is missing.")
            resource=dict(path="deferred-text-input",width=w,height=h,metrics_basis="output-base",zoom=1.)
        if (resource.get("width")!=w or resource.get("height")!=h
                or resource.get("metrics_basis")!="output-base" or resource.get("zoom")!=1.
                or not resource.get("path")):
            raise UnsupportedComposition("Text resource must be a full-output static RGBA layer.")
        if not defer_text_resources and (len(str(resource.get("sha256","")))!=64
                or any(ch not in "0123456789abcdef" for ch in str(resource.get("sha256","")))):
            raise UnsupportedComposition("Text resource hash identity is missing.")
        animation=resource.get("animation")
        if animation:
            animations["text:"+c["id"]]=animation
        elif c.get("effect") in ("slow","crash") and not defer_text_resources:
            raise UnsupportedComposition("Animated text needs a prepared frame sequence.")
        raster_text_ids.add(c["id"])
        mid="text:"+c["id"]
        media[mid]=dict(id=mid,kind="image",w=w,h=h)
        paths[mid]=resource["path"]
        align=c.get("align") or "center"
        anchor_x=(.07 if align=="left" else .93 if align=="right" else .5)*w+float(c.get("x") or 0)*w/100-w/2
        anchor_y=float(c["ty"] if c.get("ty") is not None else .5)*h+float(c.get("y") or 0)*h/100-h/2
        c.update(mediaId=mid,kind="image",scale=1,x=0,y=0,rot=0,flip=False,fit="contain",_pivot=(anchor_x,anchor_y))
    visual_seq={**seq,"clips":clips}
    # -copyts keeps absolute source timestamps on seeked inputs, so every trim
    # and clock expression below stays in source seconds.
    argv, graph, source_inputs, input_offsets = ["-copyts"], [], {}, {}
    for mid, m in media.items():
        if mid not in paths or m.get("demo") or m.get("kind") not in ("video","audio","image"):
            raise UnsupportedComposition("Every source needs a verified original file.")
        if m["kind"] != "image":
            continue
        source_inputs[mid] = len(source_inputs)
        if mid in animations:
            argv += ["-framerate",str(animations[mid]["fps"]),"-start_number",str(animations[mid].get("first",0))]
            paths[mid]=animations[mid]["pattern"]
        else:
            argv += ["-framerate",str(fps)]
        argv += ["-protocol_whitelist","file,pipe","-i",str(paths[mid])]
    for c in clips:
        m=media.get(c.get("mediaId"))
        if not m or m["kind"] not in (("video","audio") if sound else ("video",)):
            continue
        key=clip_input_key(c)
        source_inputs[key]=len(source_inputs)
        input_offsets[key],more=_clip_input(c,m,paths[m["id"]])
        argv += more
    graph.append("color=c="+(color_literal(colors["bg"]) if colors else "black")+":s="+str(w)+"x"+str(h)+":r="+str(fps)+":d="+num(extent)+",format=rgba[base]")
    ordered = []
    for lane in reversed(lanes):
        if not lane.get("hide"):
            ordered += sorted([c for c in clips if c["track"]==lane["id"]],key=lambda c:c["start"])
    # Fan out repeated inputs explicitly; a stream label must never be consumed twice.
    video_uses = {}
    held_clips = {}
    for c in clips:
        mid=c.get("mediaId")
        m=media.get(mid)
        if c.get("kind")=="text":
            raise UnsupportedComposition("Native text font/theme parity is not yet available.")
        if not m:
            raise UnsupportedComposition("Frozen clip source is missing.")
        lane=next((l for l in lanes if l["id"]==c["track"]),None)
        if lane is None:
            raise UnsupportedComposition("Frozen clip lane is missing.")
        length=hooks.clip_length(c)
        a=max(origin,float(c["start"]))
        b=min(origin+extent,float(c["start"])+length)
        if b<=a:
            continue
        if not lane.get("hide") and m["kind"] in ("video","image"):
            if c.get("blend","source-over") not in SUPPORTED_BLENDS:
                raise UnsupportedComposition("Unknown original blend mode: "+str(c.get("blend"))+".")
            if c.get("trans","none") not in TRANSITIONS:
                raise UnsupportedComposition("Unknown original transition.")
            if c.get("trans") in ("dipBlack","dipWhite") and not colors:
                raise UnsupportedComposition("Capture render context before dip export.")
            if c.get("effect","none") not in SUPPORTED_EFFECTS:
                raise UnsupportedComposition("Unsupported original effect: "+str(c.get("effect"))+". Available: "+", ".join(SUPPORTED_EFFECTS)+".")
            if (c.get("temp",0) or c.get("effect") in ("flash", "vhs", "vapor", "filmic", "vignette", "letterbox")) and not colors:
                raise UnsupportedComposition("Capture version 1 render context before Appearance-dependent export.")
            video_uses.setdefault(clip_input_key(c) if m["kind"]=="video" else mid,[]).append(c["id"])
    for c in ordered:
        if c["id"] not in {cid for ids in video_uses.values() for cid in ids}:
            continue
        held = previous_hold(visual_seq, c, 0)
        if held and float(c.get("transDur", .5)) > 0:
            prev = {**CLIP_DEFAULTS, **held["clip"]}
            mid = prev.get("mediaId")
            if mid not in media or media[mid]["kind"] not in ("video", "image"):
                raise UnsupportedComposition("Held predecessor needs a verified visual original.")
            key = "held_" + c["id"]
            held_clips[c["id"]] = (prev, key)
            video_uses.setdefault(clip_input_key(prev) if media[mid]["kind"]=="video" else mid, []).append(key)
    video_labels = {}
    for uses, labels, stream, split in ((video_uses,video_labels,"v","split"),):
        for mid, ids in uses.items():
            outs=["s"+stream+str(source_inputs[mid])+"_"+str(i) for i in range(len(ids))]
            graph.append("["+str(source_inputs[mid])+":"+stream+":0]"+split+"="+str(len(ids))+"".join("["+s+"]" for s in outs))
            labels.update(zip(ids,outs))
    def own_input(path, *options):
        # A feature's own picture or table, after every source of the timeline.
        index=len(source_inputs); source_inputs["hook:"+str(index)]=index
        argv.extend([*map(str,options),"-protocol_whitelist","file,pipe","-i",str(path)])
        return "["+str(index)+":v]"
    def make_layer(c, source_label, prefix, held=False, hold_start=0., hold_duration=None):
        """held: the predecessor's last frame, frozen only across [hold_start, hold_start+hold_duration]
        (the transition window) instead of the whole timeline, so eleven frozen layers do not each
        push 1,500 graded frames through the graph."""
        mid=c["mediaId"]
        m=media[mid]
        if held and hold_duration is None:
            hold_duration=extent
        hold_frames=(math.ceil(Fraction(str(hold_duration))*fps)+1) if held else 0
        hold_span=float(Fraction(hold_frames,1)/fps) if held else 0.
        first_hold_frame=math.ceil(Fraction(str(hold_start))*fps) if held else 0
        seeked=input_offsets.get(clip_input_key(c),0.)>0 if m["kind"]=="video" else False
        speed=float(c["speed"])
        window=clip_window(c,float(c["start"]), hooks.clip_length(c)) if held else clip_window(c,origin,extent)
        length=window["length"]; a=window["a"]; b=window["b"]; local=window["local"]
        start=window["source_start"]; end=window["source_end"]
        clock=hooks.clock_of(c); own=hooks.touched(c)
        if not held:
            ahead=grid_shift(request,c)
            local+=ahead; start+=ahead*speed
        if held:
            local=max(0,length-.001)
            start=max(float(c["in"]),float(c["out"])-1)
            end=max(start+.000001,float(c["out"])-.04+.000001)
            if clock:
                # Backwards or after a freeze, the last picture is not the one before the out point.
                last=hooks.source_at(c,max(0,length-1/float(fps)))
                start,end=max(0.,last-1),last+.000001
            a=origin
        sw,sh=int(m["w"]),int(m["h"])
        ctx=hooks.Context(prefix=prefix,w=w,h=h,fps=fps,extent=extent,origin=origin,length=length,local=local,clock="(T+"+num(local if held else origin-float(c["start"]))+")",
            colors=colors,media=m,held=held,num=num,input=own_input,request=whole)
        factor=max(w/sw,h/sh) if c["fit"]=="cover" else min(w/sw,h/sh)
        baked_text=c["id"] in raster_text_ids
        # Keyframed motion (edit/anim.py): scale, rotation and opacity on the layer below,
        # position on its overlay. A frozen held predecessor keeps its last pose.
        anim=[] if held else list(c.get("anim") or [])
        moving=anim_bounds(anim) if anim else None
        bound=1 if baked_text else zoom_bound(c["effect"],length)
        fit_w,fit_h=sw*factor,sh*factor
        sw,sh,area_w,area_h=hooks.picture(c,sw,sh)
        tw=max(1,round(fit_w*area_w*float(c["scale"])*bound))
        th=max(1,round(fit_h*area_h*float(c["scale"])*bound))
        shift=(0.,0.); resize="scale="+str(tw)+":"+str(th)+":flags=bilinear"
        if tw>2*w or th>2*h:
            if not baked_text and not anim and not float(c["rot"]) and (c["effect"] or "none")=="none":
                (cw,ch,cx,cy),(ow,oh),shift=visible_part(sw,sh,tw,th,w,h,float(c["x"])*w/100,float(c["y"])*h/100,bool(c["flip"]))
                resize="crop="+str(cw)+":"+str(ch)+":"+str(cx)+":"+str(cy)+":exact=1,scale="+str(ow)+":"+str(oh)+":flags=bilinear"
            elif tw*th>MAX_LAYER_PIXELS:
                raise UnsupportedComposition("A clip is scaled to "+str(tw)+"x"+str(th)+", too big to export together with rotation, an animation or an effect. Lower its scale or remove those.")
        # RGB stages preserve CSS brightness -> contrast -> saturation order. The mixer takes factors up
        # to 2, so a stronger saturation is reached in equal steps.
        bright=num(c["exp"]); contrast=num(c["con"]); sat=float(c["sat"])
        sat_steps=math.ceil(math.log2(sat)) if sat>2 else 1; sat**=1/sat_steps
        rr=.213*(1-sat)+sat; rg=.715*(1-sat); rb=.072*(1-sat)
        gr=.213*(1-sat); gg=.715*(1-sat)+sat; gb=.072*(1-sat)
        br=.213*(1-sat); bg=.715*(1-sat); bb=.072*(1-sat)+sat
        # Retain the frame preceding a fractional trim clock. FPS timestamps
        # round upward so output clocks hold the last source PTS at/before them.
        # STARTPTS after trim would silently move that clock to the next frame.
        # A seeked input keeps absolute timestamps (-copyts); only unseeked inputs rebase.
        exposure_stage=brightness_filter(c["exp"],c["effect"],local,num)
        filters=[("trim=end=" if seeked else "setpts=PTS-STARTPTS,trim=end=")+num(end),
            "settb=AVTB,setpts=(PTS-"+num(start)+"/TB)/"+num(speed),
            "fps="+str(fps)+":round=up:start_time=0",
            resize,"format=rgba",
            exposure_stage,
            "lutrgb=r='clip((val-127.5)*"+contrast+"+127.5,0,255)':g='clip((val-127.5)*"+contrast+"+127.5,0,255)':b='clip((val-127.5)*"+contrast+"+127.5,0,255)'",
            ",".join(["colorchannelmixer=rr="+num(rr)+":rg="+num(rg)+":rb="+num(rb)+":gr="+num(gr)+":gg="+num(gg)+":gb="+num(gb)+":br="+num(br)+":bg="+num(bg)+":bb="+num(bb)]*sat_steps)]
        if baked_text:
            filters[:2]=["trim=start=0:duration="+num(b-a),"setpts=PTS-STARTPTS"]
        if held:
            if baked_text:
                text_duration=float(animations.get(mid,{}).get("duration",length))
                start=max(0,text_duration-1/float(fps))
                end=text_duration+.000001
            # Seek the decoded frame at/before the browser hold clock, including low-fps originals.
            filters[:3]=["trim=start="+num(start)+":end="+num(end),
                "reverse", "trim=end_frame=1", "setpts=PTS-STARTPTS",
                "tpad=stop_mode=clone:stop_duration="+num(hold_span), "fps="+str(fps)]
        if clock and clock["video"] and not held and not baked_text:
            filters[:2]=[("trim=end=" if seeked else "setpts=PTS-STARTPTS,trim=end=")+num(max(end,float(c["out"]))),*clock["video"](c,ctx)]
        filters[filters.index(resize):filters.index(resize)]=hooks.items("source",c,ctx)
        filters.extend(hooks.items("grade",c,ctx))
        cached_still=(m["kind"]=="image" and not own and mid not in animations and not held and not anim
            and c["effect"] in STATIC_STILL_EFFECTS
            and (Fraction(str(a-origin))*fps).denominator==1
            and (Fraction(str(b-origin))*fps).denominator==1)
        if cached_still:
            # Time-invariant composition is rendered once, then repeated after
            # geometry, Appearance grading and static post-effects.
            filters[:3]=["trim=end_frame=1","setpts=PTS-STARTPTS"]
        elif m["kind"]=="image" and mid not in animations:
            filters[:0]=["loop=loop=-1:size=1:start=0","setpts=N/("+str(fps)+"*TB)"]
        filters.extend(fast.filters(c["effect"],local+PAST_STEP,num,tw,th,prefix+"tone") or effect_filters(c["effect"],local+PAST_STEP,num))
        # A zoomed clip grows. Where its edges can't be seen, the same picture is cut out of it instead.
        grows=None if baked_text else zoom_scale(c["effect"],"(t+"+num(local+PAST_STEP)+")")
        if grows and not anim and covers(tw/bound,th/bound,float(c["x"])*w/100,float(c["y"])*h/100,float(c["rot"]),w,h):
            grows=None
        zoom=None if baked_text or grows else zoom_filter(c["effect"],local+PAST_STEP,bound,num,length=length,size=(tw,th),fps=str(fps),prefix=prefix)
        if zoom:
            filters.append(zoom)
        if zoom or grows:
            tw,th=max(1,round(tw/bound)),max(1,round(th/bound))
        if grows:
            moving={**(moving or anim_bounds([])),"size":True}
            moving["scale"]*=bound
        moved=None if baked_text else drift(c["effect"],num(local+PAST_STEP) if held else "(t+"+num(origin-float(c["start"])+PAST_STEP)+")",length,w,h,num)
        reach_x,reach_y=drift_reach(c["effect"],w,h) if moved else (0,0)
        if c["flip"]:
            filters.append("hflip")
        if moving:
            clock="(t+"+num(local)+")"
            if moving["opacity"]:
                filters.append(fast.fade(prefix+"fade",anim_expression(anim,"opacity","(T+"+num(local)+")",num)))
            if moving["size"]:
                size="("+(anim_expression(anim,"scale",clock,num) or "1")+")"+("*"+grows if grows else "")
                filters.append("scale=w='max(2,round("+str(tw)+"*"+size+"/2)*2)':h='max(2,round("+str(th)+"*"+size+"/2)*2)':eval=frame:flags=bilinear")
            if moving["rot"] or float(c["rot"]):
                side=int(math.ceil(math.hypot(tw,th)*moving["scale"]))+2
                side+=side%2
                turn="rotate=a='("+num(c["rot"])+"+("+(anim_expression(anim,"rot",clock,num) or "0")+"))*PI/180':c=black@0"
                if moving["size"]:
                    filters.append("pad="+str(side)+":"+str(side)+":'(ow-iw)/2':'(oh-ih)/2':color=black@0:eval=frame")
                else:
                    # A layer that stays in place needs no more than the frame around its centre.
                    still=not moving["move"] and not c.get("_pivot")
                    fit=lambda frame,shift: min(side,frame+2*math.ceil(abs(shift))+2+frame%2) if still else side
                    turn+=":ow="+str(fit(w,abs(float(c["x"]))*w/100+reach_x))+":oh="+str(fit(h,abs(float(c["y"]))*h/100+reach_y))
                filters.append(turn)
        affine=bool(c["rot"]) and not moving
        if affine:
            spread=40 if c["effect"]=="blur" else 0  # the halo turns with the layer
            turn,*shift=fast.turned(tw+spread,th+spread,float(c["rot"]),float(c["x"])*w/100,float(c["y"])*h/100,w+2*reach_x,h+2*reach_y)
            filters.append(turn)
        if held:
            filters.append("trim=end_frame=1")
        layer_start=(float(Fraction(math.ceil(Fraction(str(a-origin))*fps),1)/fps)
            if cached_still else float(Fraction(first_hold_frame,1)/fps) if held else a-origin)
        filters.append("setpts=PTS+"+num(layer_start+PAST_STEP)+"/TB")  # setpts cuts off: 95.9999 is frame 96
        layer="layer"+prefix; output="mix"+prefix
        if c["effect"] in TIME_GAIN_EFFECTS and not baked_text:
            # Brightness gain sits between exposure and contrast, as on the canvas.
            split_at=filters.index(exposure_stage)+1
            filters.insert(split_at,fast.gain(c["effect"],local+PAST_STEP,num,prefix+"gain"))
        hooks.chain(graph,source_label,filters,layer,ctx.label)
        blank="canvas"+prefix; full="full"+prefix; graded="graded"+prefix
        # Match the original global canvas frame lattice for fractional starts.
        first_canvas_frame=math.ceil(Fraction(str(a-origin))*fps)
        last_canvas_frame=math.ceil(Fraction(str(b-origin))*fps)
        canvas_duration=hold_span if held else float(Fraction(max(1,last_canvas_frame-first_canvas_frame),1)/fps)
        if cached_still:
            canvas_duration=float(1/fps)
        canvas_clock=",setpts=PTS+"+str(first_hold_frame if held else first_canvas_frame)
        graph.append("color=c=black@0:s="+str(w)+"x"+str(h)+":r="+str(fps)+":d="+num(canvas_duration)+",format=rgba"+canvas_clock+"["+blank+"]")
        if affine:
            c={**c,"x":0,"y":0}
        offset_x,offset_y=num(float(c["x"])*w/100+shift[0]),num(float(c["y"])*h/100+shift[1])
        if anim:
            # Output clock -> clip-local seconds for the keyframes.
            clip_clock="(t-"+num(float(c["start"])-origin)+")"
            dx=anim_expression(anim,"x",clip_clock,num); dy=anim_expression(anim,"y",clip_clock,num)
            if dx:
                offset_x+="+("+dx+")*"+num(w/100)
            if dy:
                offset_y+="+("+dy+")*"+num(h/100)
            pivot=c.get("_pivot")
            if pivot and (moving["size"] or moving["rot"]):
                # A title's raster spans the frame: keep its anchor still while it scales/turns.
                px,py=num(pivot[0]),num(pivot[1])
                size="("+(anim_expression(anim,"scale",clip_clock,num) or "1")+")"
                turn="(("+(anim_expression(anim,"rot",clip_clock,num) or "0")+")*PI/180)"
                offset_x+="+"+px+"-"+size+"*(cos("+turn+")*"+px+"-sin("+turn+")*"+py+")"
                offset_y+="+"+py+"-"+size+"*(sin("+turn+")*"+px+"+cos("+turn+")*"+py+")"
        left,top="(W-w)/2+"+offset_x,"(H-h)/2+"+offset_y
        if moved or anim:
            left,top=("floor("+at+"+"+by+"+0.5)" for at,by in zip((left,top),moved or ("0","0")))
        graph.append("["+blank+"]["+layer+"]overlay=x='"+left+"':y='"+top+"':eof_action=pass:repeatlast=0:format=auto["+full+"]")
        if not held:
            # Preserve global PTS for theme/effect expressions while skipping
            # transparent frames outside the compositor-enabled clip interval.
            active=prefix+"active"
            graph.append("["+full+"]trim=start="+num(a-origin)+":end="+num(b-origin)+"["+active+"]")
            full=active
        if colors:
            theme_graph(graph,full,graded,"th"+prefix,c,(local if held else origin-float(c["start"]))+PAST_STEP,colors,num,w,h,fps,extent,
                None if held else (a-origin,b-origin))
        else:
            graph.append("["+full+"]null["+graded+"]")
        effected="effected"+prefix
        effect_clock=(local if held else origin-float(c["start"]))+PAST_STEP
        if not fast.post(graph,graded,effected,"fx"+prefix,c["effect"],effect_clock,num,w,h):
            effect_graph(graph,graded,effected,"fx"+prefix,c["effect"],effect_clock,num)
        graded=effected
        placed=hooks.items("placed",c,ctx)
        if placed:
            graded=prefix+"placed"
            hooks.chain(graph,effected,placed,graded,ctx.label)
        if cached_still:
            repeated=prefix+"cached"
            graph.append("["+graded+"]loop=loop=-1:size=1:start=0,setpts=N/("+str(fps)+"*TB)+"+str(first_canvas_frame)+"/("+str(fps)+"*TB),trim=end_frame="+str(max(1,last_canvas_frame-first_canvas_frame))+"["+repeated+"]")
            graded=repeated
        if held:
            frozen=prefix+"frozen"
            graph.append("["+graded+"]trim=end_frame=1,tpad=stop_mode=clone:stop_duration="+num(hold_span)+",setpts=PTS-STARTPTS+"+num(layer_start)+"/TB,colorchannelmixer=aa="+num(c["opacity"])+"["+frozen+"]")
            return frozen
        return graded
    current="base"
    for index,c in enumerate(ordered):
        if c["id"] not in video_labels:
            continue
        layer=make_layer(c,video_labels[c["id"]],str(index))
        predecessor=None
        if c["id"] in held_clips:
            prev,key=held_clips[c["id"]]
            incoming_length=hooks.clip_length(c)
            predecessor=make_layer(prev,video_labels[key],"held"+str(index),held=True,
                hold_start=max(0.,float(c["start"])-origin),
                hold_duration=min(float(c.get("transDur",.5)),incoming_length))
        if c.get("trans") in ("dipBlack","dipWhite"):
            c={**c,"_transition_rgba":colors["bg" if c["trans"]=="dipBlack" else "fg-inverse"]}
        if c.get("transOut") in ("dipBlack","dipWhite"):
            c={**c,"_outro_rgba":colors["bg" if c["transOut"]=="dipBlack" else "fg-inverse"]}
        output="mix"+str(index)
        if not static_composite(graph,current,layer,output,c,"tr"+str(index),w,h,fps,extent,origin):
            compile_transition(graph,current,layer,output,c,"tr"+str(index),w,h,fps,extent,origin,previous_layer=predecessor)
        current=output
    ctx=hooks.Context(prefix="over",w=w,h=h,fps=fps,extent=extent,origin=origin,length=extent,local=0.,clock="T",colors=colors,media=None,held=False,num=num,input=own_input,request=whole)
    above=hooks.overlay_items(whole,ctx)
    if above:
        hooks.chain(graph,current,above,"overlaid",ctx.label)
        current="overlaid"
    audio_plan=dict(graph=[],clip_observations=[])
    if sound:
        audio_plan=compile_audio(request,source_inputs,samples,extent,input_offsets=input_offsets,loudness=spec.get("loudness"))
        graph.extend(audio_plan["graph"])
    pixel_format={"webm":"yuv444p","mp4":"yuv420p"}.get(spec["container"],"yuv422p10le")
    graph.append("["+current+"]trim=end_frame="+str(count)+",setpts=PTS-STARTPTS,scale=out_color_matrix=bt709:out_range=tv,format="+pixel_format+"[vout]")
    # Planar RGB+alpha avoids packed/planar conversions between overlays,
    # expression filters and RGB blends; channel values remain unchanged.
    compiled=";".join(graph).replace("format=rgba","format=gbrap")
    return dict(input_arguments=argv,filter_complex=compiled,frame_count=count,
        audio_observations=audio_plan["clip_observations"],sample_count=samples,duration=extent,renderer="managed-ffmpeg-original-timeline",
        supported=dict(transforms=True,adjustments=True,clip_fades=True,audio_mix=True,
            reverse_visible_lanes=True,hidden_lane_audio=True,text=True,text_candidate=True,animated_text_zoom=True,effects=list(SUPPORTED_EFFECTS),transitions=list(TRANSITIONS),blends=list(SUPPORTED_BLENDS)))
