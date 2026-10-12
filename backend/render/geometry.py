"""Bounded frame-local geometry for source crash and slow zoom effects."""
def zoom_bound(effect, length):
    if effect=="crash":
        return 1.3
    if effect=="slow":
        return 1+.035*length
    return 1.

def zoom_filter(effect, local, bound, render):
    if effect not in ("crash","slow"):
        return None
    clock="(T+"+render(local)+")"
    scale="(1+0.3*(1-pow(1-min(1,"+clock+"/0.25),3)))" if effect=="crash" else "(1+0.035*"+clock+")"
    ratio=render(bound)+"/"+scale
    x="((X-W/2)*"+ratio+"+W/2)"
    y="((Y-H/2)*"+ratio+"+H/2)"
    inside="gte("+x+",0)*lt("+x+",W)*gte("+y+",0)*lt("+y+",H)"
    return "geq=r='r("+x+","+y+")':g='g("+x+","+y+")':b='b("+x+","+y+")':a='alpha("+x+","+y+")*"+inside+"':interpolation=bilinear"
