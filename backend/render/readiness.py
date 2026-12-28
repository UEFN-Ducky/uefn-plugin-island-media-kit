"""Source submission checks derived from persisted state, never progress or flags."""
from __future__ import annotations
from .hooks import clip_length
from .spec import CLIP_DEFAULTS

# Added clip fields that change the picture, and the effects that write on it; ui/editor/model.js has the same lists.
RETOUCHES = ("fx", "masks", "key", "stab", "tracked", "rev", "ramp", "hold", "crop", "corners", "sx", "sy", "skx", "sky", "layout")
TEXT_FX = ("timecode", "badge")
# Sound, and settings that do nothing on their own.
UNSEEN = ("volume", "muted", "fit", "transDur", "transOutDur")

def _changes(name, value):
    if name in ("sx", "sy"):
        return value not in (None, 1)
    if name == "tracked":
        return bool(value and (value.get("zoom") or value.get("follow")))
    if isinstance(value, dict):
        return bool(value) and value.get("on") is not False
    if isinstance(value, list):
        return any(not isinstance(row, dict) or row.get("on") is not False for row in value)
    return bool(value)

def retouched(clip):
    """Whether the clip shows anything but the picture as it was recorded."""
    return (any(clip.get(k, v) != v for k, v in CLIP_DEFAULTS.items() if k not in UNSEEN) or bool(clip.get("anim"))
            or any(_changes(name, clip.get(name)) for name in RETOUCHES))

def captioned(seq, span):
    """Whether a caption track shows words in this part of the video."""
    tracks = [t for t in (seq.get("captions") or {}).get("tracks") or [] if t.get("show") is True and t.get("cues")]
    if not tracks:
        return False
    from ..speech.captions import pieces
    return any(row["end"] > span["start"] and row["start"] < span["end"] for t in tracks for row in pieces(seq, t))

def video_readiness(request):
    seq, span = request["sequence"], request["range"]
    media = {m["id"]: m for m in request["media"]}
    clips = [{**CLIP_DEFAULTS, **c} for c in seq["clips"]]
    clips = [c for c in clips if c["start"] < span["end"]-.001
             and c["start"]+clip_length(c) > span["start"]+.001]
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
    hidden = {l["id"] for l in seq.get("lanes") or [] if l.get("hide")}
    shown = [c for c in clips if c.get("track") not in hidden and kind(c)!="audio"]
    words = captioned(seq, span) or any(
        kind(c)=="text" or any(e.get("id") in TEXT_FX and e.get("on") is not False for e in c.get("fx") or []) for c in shown)
    if trailer:
        # Scene analysis is visual cut detection; it never interprets content, so an
        # unanalysed source is not a failure. Only flagged moments inside used clips block.
        flagged = sum(1 for c in clips for s in (media.get(c.get("mediaId"),{}).get("scenes") or [])
                      if s.get("flag") and s["end"]>c.get("in",0) and s["start"]<c["out"])
        checks += [check("no_ga_flagged_moments", flagged==0),
                   # Epic: clean visuals, no overlaid text, logos, legal lines or end slates.
                   check("no_text_or_logos", not words and not any(kind(c)=="image" for c in shown))]
    else:
        lanes = seq.get("lanes") or []
        main = next((l["id"] for l in lanes if l.get("main")), "V1")
        takes = [c for c in shown if c.get("track")==main]
        unedited = len(takes)==len(shown)==1 and not retouched(takes[0])
        checks += [check("single_unedited_take", unedited),
                   check("capture_start_lobby", takes and takes[0].get("in",0)<1),
                   check("no_text_overlays", not words)]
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
