"""What each live service accepts, and how many encodes a stream needs so every service gets it.

A service's cap depends on the picture: ``caps`` rows are (height, fps, max video kbps), the first row
the picture fits in counts. Services with the same settings share one encode; the others get their own.
"""
from __future__ import annotations

PRESETS = {
    "720p30": dict(width=1280, height=720, fps=30, bitrate=4500),
    "1080p30": dict(width=1920, height=1080, fps=30, bitrate=6000),
    "1080p60": dict(width=1920, height=1080, fps=60, bitrate=9000),
}
AUDIO_KBPS = 160
HEADROOM = 1.25  # planning room on top of what is sent, so a dip in the connection does not drop frames
SHARE = ("auto", "separate", "common")

RULES = {
    # Twitch lists 6,000 kbps for its standard ingest at 1080p60.
    "twitch": dict(codecs=("h264",), rate="cbr", keyframe_s=2, audio_kbps=160,
                   caps=((720, 30, 4500), (1080, 60, 6000))),
    # Kick takes H.264 with a constant rate, never more than 8,000 kbps.
    "kick": dict(codecs=("h264",), rate="cbr", keyframe_s=2, audio_kbps=160, caps=((1080, 60, 8000),)),
    # YouTube's recommended H.264 rate per picture size; two-second keyframes.
    "youtube": dict(codecs=("h264",), rate="cbr", keyframe_s=2, audio_kbps=160,
                    caps=((720, 30, 4000), (720, 60, 6000), (1080, 30, 10000), (1080, 60, 12000))),
    # Unknown server: the safest common ground, and the panel says that the limit is not known.
    "custom": dict(codecs=("h264",), rate="cbr", keyframe_s=2, audio_kbps=160, caps=()),
}


def preset(name: str) -> dict:
    if name not in PRESETS:
        raise ValueError("Preset must be one of " + ", ".join(PRESETS) + ".")
    return PRESETS[name]


def limit(service: str, height: int, fps: int, max_kbps=None):
    """The most video kbps the service takes for this picture; None when nobody knows (custom server)."""
    if service not in RULES:
        raise ValueError("Service must be one of " + ", ".join(RULES) + ".")
    caps = RULES[service]["caps"]
    found = next((kbps for h, f, kbps in caps if height <= h and fps <= f), None)
    if found is None and caps:
        raise ValueError("%s does not take %dp%d." % (service.title(), height, fps))
    own = int(max_kbps or 0)
    if own > 0:
        return min(own, found) if found else own
    return found


def settings(service: str, name: str, max_kbps=None) -> dict:
    """What is sent to one service with this preset. ``max_kbps``: the person's own, lower limit."""
    p, rule = preset(name), RULES.get(service)
    top = limit(service, p["height"], p["fps"], max_kbps)
    return dict(width=p["width"], height=p["height"], fps=p["fps"], codec=rule["codecs"][0], rate=rule["rate"],
                video_kbps=min(p["bitrate"], top) if top else p["bitrate"], audio_kbps=rule["audio_kbps"],
                keyframe_s=rule["keyframe_s"])


def problems(service: str, sent: dict, max_kbps=None) -> list[str]:
    """Why the service would refuse these settings; [] when it takes them."""
    rule, out = RULES[service], []
    try:
        top = limit(service, sent["height"], sent["fps"], max_kbps)
    except ValueError as exc:
        return [str(exc)]
    if top and sent["video_kbps"] > top:
        out.append("%s takes at most %d kbps, not %d." % (service.title(), top, sent["video_kbps"]))
    if sent["codec"] not in rule["codecs"]:
        out.append("%s does not take %s." % (service.title(), sent["codec"]))
    if sent["rate"] != rule["rate"]:
        out.append("%s needs a constant bitrate." % service.title())
    if sent["keyframe_s"] > rule["keyframe_s"]:
        out.append("%s needs a keyframe every %d seconds." % (service.title(), rule["keyframe_s"]))
    return out


def plan(services, name: str = "1080p30", share: str = "auto", max_kbps=None) -> dict:
    """The encodes to run and what they need. ``max_kbps``: {service: own limit}.

    share: auto = one encode for the services whose settings are equal; separate = one each;
    common = one encode for all at the highest rate every service takes (less work for this PC).
    """
    if share not in SHARE:
        raise ValueError("share is auto, separate or common.")
    own = dict(max_kbps or {})
    services = list(dict.fromkeys(services))
    each = {s: settings(s, name, own.get(s)) for s in services}
    if share == "common" and each:
        least = min(each.values(), key=lambda e: e["video_kbps"])
        each = {s: dict(e, video_kbps=least["video_kbps"]) for s, e in each.items()}
    encodes, rows = [], []
    for service, sent in each.items():
        at = next((i for i, e in enumerate(encodes) if e["settings"] == sent), None) if share != "separate" else None
        if at is None:
            encodes.append(dict(settings=sent, services=[]))
            at = len(encodes) - 1
        encodes[at]["services"].append(service)
        top = limit(service, sent["height"], sent["fps"], own.get(service))
        rows.append(dict(service=service, encode=at, limit_kbps=top, limit_known=top is not None,
                         note="" if top else "This server's limits are not known; set its highest bitrate if it has one.",
                         problems=problems(service, sent, own.get(service)), **sent))
    upload = sum(r["video_kbps"] + r["audio_kbps"] for r in rows)
    return dict(preset=name, share=share, services=rows, encodes=encodes, upload_kbps=upload,
                upload_needed_kbps=int(round(upload * HEADROOM)))
