"""Pure timeline clock and stable paint order copied from the mounted panel."""
from __future__ import annotations
import math

def length(clip):
    speed = float(clip["speed"])
    if not math.isfinite(speed) or speed <= 0:
        raise ValueError("Clip speed must be positive and finite.")
    return (float(clip["out"])-float(clip["in"]))/speed

def end(clip):
    return float(clip["start"])+length(clip)

def source_time(clip, timeline_time):
    return float(clip["in"])+(float(timeline_time)-float(clip["start"]))*float(clip["speed"])

def ordered_clips(sequence):
    """Bottom lane first; ties preserve frozen clip order (JS stable sort)."""
    clips = sequence.get("clips", [])
    return [c for lane in reversed(sequence.get("lanes", [])) if not lane.get("hide")
            for c in sorted((c for c in clips if c["track"] == lane["id"]),
                            key=lambda c: c["start"])]

def window(clip, origin, extent):
    a=max(float(origin),float(clip["start"]))
    b=min(float(origin)+float(extent),end(clip))
    if b <= a:
        return None
    return dict(start=a, end=b, local=a-float(clip["start"]),
                source_start=source_time(clip,a), source_end=source_time(clip,b),
                length=length(clip), output_start=a-float(origin))

def active(clip, timeline_time):
    p=float(timeline_time)-float(clip["start"])
    return 0 <= p < length(clip)

def opacity(clip, local):
    span=length(clip)
    a=float(clip.get("opacity",1))
    fi=float(clip.get("fadeIn",0)); fo=float(clip.get("fadeOut",0))
    if fi and local < fi:
        a *= local/fi
    if fo and span-local < fo:
        a *= (span-local)/fo
    return a

def browser_hold_source(clip, timeline_time):
    """sync() holds a decoded video at out-.04; renderClip's requested clock differs."""
    p=float(timeline_time)-float(clip["start"])
    span=length(clip)
    if 0 <= p < span:
        return source_time(clip,timeline_time)
    if span <= p < span+2:
        return float(clip["out"])-.04
    if -2 < p < 0:
        return float(clip["in"])
    return None

def clip_window(clip, range_start, extent):
    value=window(clip,range_start,extent)
    if value is None:
        return None
    return dict(a=value["start"],b=value["end"],local=value["local"],
        source_start=value["source_start"],source_end=value["source_end"],
        length=value["length"],speed=float(clip["speed"]))
