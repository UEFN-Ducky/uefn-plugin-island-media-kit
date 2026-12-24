"""Exact reference artwork dimensions, source controls and manual policy statements."""
import copy
import hashlib
import json
import math

SPECS = {
    "landLogo": dict(width=1920, height=1080, mime="image/jpeg", max_bytes=5*1048576, name="landscape_art-logo_1920x1080.jpg", required=True),
    "landArt": dict(width=1920, height=1080, mime="image/jpeg", max_bytes=5*1048576, name="landscape_art-only_1920x1080.jpg", required=True),
    "portLogo": dict(width=1440, height=1920, mime="image/jpeg", max_bytes=5*1048576, name="portrait_art-logo_1440x1920.jpg", required=True),
    "portArt": dict(width=1440, height=1920, mime="image/jpeg", max_bytes=5*1048576, name="portrait_art-only_1440x1920.jpg", required=True),
    "logo": dict(width=1440, height=608, mime="image/png", max_bytes=5*1048576, name="logo_1440x608.png", required=True),
    "lobby": dict(width=2048, height=1024, mime="image/jpeg", max_bytes=10*1048576, name="lobby_background_2048x1024.jpg", required=False),
    "preview": dict(width=384, height=216, mime="image/jpeg", max_bytes=1048576, name="preview.jpg", required=False),
}
POLICY = ["Suitable for a general audience", "No outside IP: third-party logos, brands or trademarks",
          "No photos of real people or identifiable personal info", "Accurately represents the actual island experience",
          "No weapon crosshairs over a character’s face or head",
          # Appended, never reordered: projects store their confirmations by position.
          "No guns pointed at the viewer", "No guns pointed at a character’s head",
          "No targeted gunfire: no bullet hits on a character, no bullet trails toward a head",
          "No blood of any kind, realistic or not", "No sexualized depictions of characters",
          "Nothing that feels like threat, dread or terror, such as grotesque creatures",
          "No realistic violence, crude humor, gambling or strong language"]
# Epic: tags and player counts cover about 200 px (15 %) at the top and bottom of a thumbnail.
UI_BAND = .15
MIN_LOGO_CONTRAST = 3
GA = ["No sexualized depictions of characters", "No jump scares, dread or grotesque creatures",
      "No realistic pain reactions (crying out, collapsing)", "No characters visibly hit or killed by gunfire/explosions",
      "No blood of any kind"]
GP = ["No text overlays, title or end slates", "Music only from Licensed Music Box; no outside SFX or voice",
      "No exploits or unofficial content", "Shows real gameplay incl. in-game UI"]
ADJ = dict(exp=100, con=100, sat=100, warm=0, vig=0, zoomL=100, zoomP=100, shadow=0, outline=0, lx=0, ly=0)
LIMITS = dict(exp=(50,150), con=(50,150), sat=(0,200), warm=(-100,100), vig=(0,100), zoomL=(100,200),
              zoomP=(100,200), shadow=(0,60), outline=(0,24), lx=(-25,25), ly=(-15,15))
TK = ("src", "srcName", "srcW", "srcH", "box", "keyBg", "threshold", "ownLogo", "ownArt",
      "logoPos", "logoScaleL", "logoScaleP", "focalL", "focalP", "focalLB", "lobbyLogo", "adj", "overlays")

def number(v, low, high):
    if isinstance(v, bool) or not isinstance(v, (int,float)) or not math.isfinite(v) or not low <= v <= high:
        raise ValueError("Artwork number is outside its supported range.")
    return v

def snapshot(t):
    return {k:copy.deepcopy(t[k]) for k in (*TK, "out", "crops", "contrast", "render_fingerprint") if k in t}

def fingerprint(t):
    doc = {k:t.get(k) for k in TK}
    return hashlib.sha256(json.dumps(doc, sort_keys=True, separators=(",",":"), allow_nan=False).encode()).hexdigest()

def warnings(t):
    """What Epic advises against in one variant's artwork, each with the call that repairs it."""
    rows = []
    adj = {**ADJ, **(t.get("adj") or {})}
    # The logo starts at the edge of the safe middle, so an offset toward that edge leaves it.
    top = t.get("logoPos") == "top"
    if (adj["ly"] < 0) if top else (adj["ly"] > 0):
        rows.append(dict(id="logo_in_ui_band",
                         message="The logo reaches into the " + ("top" if top else "bottom") + " 15 % of the thumbnail, where Fortnite shows tags and player counts.",
                         fix=dict(action="imk_artwork_adjust", adjustments=dict(ly=0))))
    for key, name in (("L", "landscape"), ("P", "portrait")):
        ratio = (t.get("contrast") or {}).get(key)
        if ratio is not None and ratio < MIN_LOGO_CONTRAST:
            rows.append(dict(id="logo_contrast_" + name,
                             message="Low logo contrast on the " + name + " thumbnail (" + format(ratio, ".1f") + ":1). A logo with its own bold outline can still read well: look at it small.",
                             fix=dict(action="imk_artwork_adjust", adjustments=dict(outline=8))))
    return rows

def variant_state(doc, variant):
    cur = doc.get("vCur", "A")
    t = doc.get("thumbs", {})
    if variant == cur:
        return t
    variants = doc.get("variants", {})
    return variants.get(variant) if isinstance(variants, dict) else None

def filename(spec, variant, has_b):
    name = SPECS[spec]["name"]
    base, ext = name.rsplit(".",1)
    return base + ("_" + variant if has_b else "") + "." + ext
