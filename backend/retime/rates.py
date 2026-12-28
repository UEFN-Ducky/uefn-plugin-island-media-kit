"""One frame rate per video, whatever its recordings have. Every source runs on its own timestamps in seconds, so
24, 29.97, 30, 59.94, 60 and a phone's changing rate stay in sync on any of them."""
from __future__ import annotations

from fractions import Fraction

STANDARD = {"23.976": Fraction(24000, 1001), "24": Fraction(24), "25": Fraction(25), "29.97": Fraction(30000, 1001), "30": Fraction(30),
            "48": Fraction(48), "50": Fraction(50), "59.94": Fraction(60000, 1001), "60": Fraction(60)}
CHOICES = ("",) + tuple(STANDARD)
STRICT = ("prores",)   # Epic's Discover trailer keeps the rate it was recorded at


def exact(value):
    fps = Fraction(str(value))
    if fps <= 0:
        raise ValueError("A frame rate must be above zero.")
    return fps


def name(value):
    """"29.97" for 30000/1001; a rate of its own (a phone's average) as a rounded number."""
    fps = exact(value)
    return next((k for k, v in STANDARD.items() if v == fps), format(float(fps), ".5g"))


def nearest(value):
    """The standard rate a measured one stands for: a phone's 29.83 on average is 29.97."""
    fps = exact(value)
    return min(STANDARD.values(), key=lambda v: (abs(v - fps), v))


def steady(value):
    """The rate a recording is meant to have: whole and broadcast rates as they are, an average in between (a phone's
    29.83) as the standard one it stands for. No file can hold such an average exactly."""
    fps = exact(value)
    if fps.denominator in (1, 1001):
        return fps
    near = nearest(fps)
    return near if abs(near - fps) * 50 <= fps else Fraction(max(1, round(fps)))


def output_rate(sources, chosen="", kind="mp4"):
    """The frame rate to export at, as the text ffmpeg takes. ``sources``: the rates of the recordings used.

    One rate among them is kept (see ``steady``). Several: the video's own rate when the person chose one, else the highest
    of them, so no recording loses frames. Epic's trailer file refuses several and never changes the rate."""
    found = {steady(v) for v in sources}
    if chosen and chosen not in STANDARD:
        raise ValueError("Choose a frame rate: " + ", ".join(STANDARD) + ".")
    if kind in STRICT:
        if len(found) > 1:
            raise ValueError("Epic wants the trailer at the rate it was recorded at, and these clips have different ones (" +
                             ", ".join(name(v) for v in sorted(found)) + " fps). Use recordings with one frame rate, or export an MP4.")
        if found and chosen and STANDARD[chosen] != next(iter(found)):
            raise ValueError("Epic wants the trailer at the rate it was recorded at: " + name(next(iter(found))) +
                             " fps. Set this video's frame rate back to automatic, or export an MP4.")
        return str(next(iter(found))) if found else str(STANDARD[chosen] if chosen else 30)
    if chosen:
        return str(STANDARD[chosen])
    if len(found) == 1:
        return str(next(iter(found)))
    return str(max(nearest(v) for v in found)) if found else "30"


def report(clips, media, chosen=""):
    """Which rates a video's recordings have, what it exports at, and what that does to each."""
    used = {c.get("mediaId") for c in clips}
    rows, rates = [], []
    for m in media:
        if m.get("id") not in used or m.get("kind") != "video" or not m.get("fps"):
            continue
        rates.append(m["fps"])
        rows.append((m, exact(m["fps"])))
    out, found = Fraction(output_rate(rates, chosen)), {steady(v) for v in rates}
    return dict(fps=name(out), chosen=chosen, mixed=len(found) > 1, epic_ok=len(found) < 2 and (not chosen or found <= {STANDARD[chosen]}),
                sources=[dict(media_id=m["id"], name=m.get("name", ""), fps=name(fps),
                              effect="kept" if steady(fps) == out else "some frames show longer" if fps < out else "some frames are left out") for m, fps in rows])
