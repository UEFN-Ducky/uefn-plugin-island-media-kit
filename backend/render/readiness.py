"""Source submission checks derived from persisted state, never progress or flags."""
from __future__ import annotations
from .spec import CLIP_DEFAULTS

def video_readiness(request):
    seq, span = request["sequence"], request["range"]
    media = {m["id"]: m for m in request["media"]}
    clips = [{**CLIP_DEFAULTS, **c} for c in seq["clips"]]
    clips = [c for c in clips if c["start"] < span["end"]-.001
             and c["start"]+(c["out"]-c.get("in",0))/c["speed"] > span["start"]+.001]
    used = {c.get("mediaId") for c in clips}
    videos = [m for mid,m in media.items() if mid in used and m.get("kind")=="video"]
    def check(ident, ok):
        return dict(id=ident, ok=bool(ok))
    checks = [
        check("length_15_30", 15 <= span["duration"] <= 30),
        check("project_16_9", seq.get("aspect","16:9")=="16:9"),
        check("sources_16_9", videos and all(
            m.get("w") and m.get("h") and abs(m["w"]/m["h"]-16/9)<.02 for m in videos))]
    trailer = seq.get("vMode","trailer")=="trailer"
    def kind(c):
        return c.get("kind") or media.get(c.get("mediaId"),{}).get("kind") or "video"
    if trailer:
        # Scene analysis is visual cut detection; it never interprets content, so an
        # unanalysed source is not a failure. Only flagged moments inside used clips block.
        flagged = sum(1 for c in clips for s in (media.get(c.get("mediaId"),{}).get("scenes") or [])
                      if s.get("flag") and s["end"]>c.get("in",0) and s["start"]<c["out"])
        checks += [check("no_ga_flagged_moments", flagged==0),
                   # Epic: clean visuals, no overlaid text, logos, legal lines or end slates.
                   check("no_text_or_logos", not any(kind(c) in ("text","image") for c in clips))]
    else:
        lanes = seq.get("lanes") or []
        main = next((l["id"] for l in lanes if l.get("main")), "V1")
        takes = [c for c in clips if c.get("track")==main]
        overlays = [c for c in clips if c.get("track")!=main and kind(c)!="audio"]
        unedited = len(takes)==1 and not overlays and all(
            c["speed"]==1 and c["trans"]=="none" and not c["fadeIn"] and not c["fadeOut"]
            and c["exp"]==c["con"]==c["sat"]==c["scale"]==1
            and not c["temp"] and c["effect"]=="none" for c in takes)
        checks += [check("single_unedited_take", unedited),
                   check("capture_start_lobby", takes and takes[0].get("in",0)<1),
                   check("no_text_overlays", not any(kind(c)=="text" for c in clips))]
    ga = seq.get("ga") or {}
    count = 5 if trailer else 4
    # JSON object keys are strings; direct in-process callers may use integer keys.
    checks.append(check("manual_rules", all(ga.get(str(i),ga.get(i)) is True for i in range(count))))
    return dict(ok=True, ready=bool(clips) and all(c["ok"] for c in checks),
                checks=checks, mode="trailer" if trailer else "gameplay",
                request_sha256=request["sha256"])

def required_items(project, verified_asset):
    """Root supplies a trusted byte-verification predicate; persisted flags never suffice."""
    thumbs = project.get("thumbs") or {}
    variants = thumbs.get("variants") or {}
    b = variants.get("B") if isinstance(variants,dict) else None
    sets = [("A",variants.get("A") or thumbs)] if b else [("",thumbs)]
    if b:
        sets.append(("B",b))
    rows = []
    for variant,t in sets:
        for key in ("landLogo","landArt","portLogo","portArt","logo"):
            ref = (t.get("out") or {}).get(key)
            rows.append(dict(id=key, variant=variant, required=True,
                             ready=bool(ref and verified_asset(ref,key))))
    ref = (project.get("video",{}).get("exports") or {}).get("gameplay")
    rows.append(dict(id="gameplay", required=True, ready=bool(ref and verified_asset(ref,"gameplay"))))
    return dict(ok=True, ready=all(r["ready"] for r in rows), items=rows)
