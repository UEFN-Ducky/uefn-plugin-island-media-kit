"""Canvas blend modes over the opaque composed timeline backdrop."""
BLEND_EXPRESSIONS = {
    "multiply": "A*B/255",
    "screen": "255-(255-A)*(255-B)/255",
    "overlay": "if(lte(A,127.5),2*A*B/255,255-2*(255-A)*(255-B)/255)",
    "lighten": "max(A,B)",
    "darken": "min(A,B)",
    "difference": "abs(A-B)",
    "color-dodge": "if(eq(A,0),0,if(eq(B,255),255,min(255,A*255/(255-B))))",
}
SUPPORTED_BLENDS = ("source-over", *BLEND_EXPRESSIONS)

def composite(graph, current, layer, output, index, geometry, w, h, fps, extent):
    """Blend RGB, then source-over with source alpha; never blend alpha as color."""
    mode=geometry["blend"]
    if mode not in SUPPORTED_BLENDS:
        raise ValueError("Unsupported Canvas blend mode: "+str(mode))
    position="x='"+geometry["x"]+"':y='"+geometry["y"]+"'"
    options=":format=auto:eof_action=pass:repeatlast=0:enable='"+geometry["enable"]+"'"
    if mode == "source-over":
        graph.append("["+current+"]["+layer+"]overlay="+position+options+"["+output+"]")
        return
    prefix="b"+str(index)
    graph.append("color=c=black@0:s="+str(w)+"x"+str(h)+":r="+str(fps)+":d="+str(extent)+",format=rgba["+prefix+"blank]")
    graph.append("["+prefix+"blank]["+layer+"]overlay="+position+options+"["+prefix+"full]")
    graph.append("["+prefix+"full]split=2["+prefix+"rgb]["+prefix+"alpha]")
    graph.append("["+prefix+"alpha]alphaextract["+prefix+"mask]")
    graph.append("["+prefix+"rgb]format=gbrp["+prefix+"source]")
    graph.append("["+current+"]format=gbrp,split=2["+prefix+"back]["+prefix+"keep]")
    expression=BLEND_EXPRESSIONS[mode]
    graph.append("["+prefix+"back]["+prefix+"source]blend=all_expr='"+expression+"':shortest=1:enable='"+geometry["enable"]+"'["+prefix+"mixed]")
    graph.append("["+prefix+"keep]["+prefix+"mixed]["+prefix+"mask]maskedmerge=planes=7:enable='"+geometry["enable"]+"',format=rgba["+output+"]")
