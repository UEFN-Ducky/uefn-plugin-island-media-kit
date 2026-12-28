"""Checks of a finished file: what a viewer would notice, measured from the file itself.

A finding is ``{rule, field, severity, message, t}``; ``t`` is the second on the timeline it is about.
"""
from __future__ import annotations

import re
import subprocess

from ..render.runtime import _NO_WINDOW

BLACK_S, FREEZE_S, SILENCE_S = .5, 2, 2
LOUD = (-20, -11)  # LUFS; the MP4 export aims at -14
PEAK = -.5
EPIC_LINE = "not sponsored, endorsed, or administered by epic games"


def finding(rule, message, t=None, severity="suggestion", field=""):
    row = dict(rule=rule, field=field, severity=severity, message=message)
    return dict(row, t=round(t, 3)) if t is not None else row


def _seconds(value):
    return "%.1f s" % value


def inspect(ffmpeg, path, duration, has_audio=True, offset=0.0):
    """Black, frozen and silent parts and the loudness, from one decode of the file."""
    argv = [str(ffmpeg), "-nostdin", "-hide_banner", "-nostats", "-v", "info", "-i", str(path),
            "-vf", "blackdetect=d=%g:pix_th=0.10,freezedetect=n=-60dB:d=%g" % (BLACK_S, FREEZE_S)]
    if has_audio:
        argv += ["-af", "silencedetect=n=-50dB:d=%g,ebur128=peak=true:framelog=verbose" % SILENCE_S]
    run = subprocess.run(argv + ["-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                         timeout=1800, creationflags=_NO_WINDOW)
    if run.returncode != 0:
        return [finding("decode", "The file cannot be played to the end.", severity="block")], {}
    return read_log(run.stderr, duration, has_audio, offset)


def read_log(log, duration, has_audio=True, offset=0.0):
    out, measured = [], {}
    black = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", log)]
    for a, b in black:
        out.append(finding("black", "Black picture for %s." % _seconds(b - a), offset + a))

    def spans(name):
        starts = [max(0.0, float(v)) for v in re.findall(name + r"_start: (-?[\d.]+)", log)]
        ends = [float(v) for v in re.findall(name + r"_end: ([\d.]+)", log)]
        return [(a, ends[i] if i < len(ends) else duration) for i, a in enumerate(starts)]
    for a, b in spans("freeze"):
        # A black stretch also stands still: one finding is enough.
        if not any(x <= a + .2 and y >= b - .2 for x, y in black):
            out.append(finding("frozen", "The picture stands still for %s." % _seconds(b - a), offset + a))
    if not has_audio:
        out.append(finding("no_sound", "This file has no sound."))
        return out, measured
    quiet = spans("silence")
    if any(a <= .1 and b >= duration - .1 for a, b in quiet):
        out.append(finding("no_sound", "This video is silent from start to end."))
        return out, measured
    for a, b in quiet:
        out.append(finding("silence", "No sound for %s." % _seconds(b - a), offset + a))
    summary = log[log.rfind("Summary:"):] if "Summary:" in log else ""
    loud, peak = re.search(r"I:\s+(-?[\d.]+) LUFS", summary), re.search(r"Peak:\s+(-?[\d.]+) dBFS", summary)
    if loud:
        measured["loudness"] = float(loud[1])
        if not LOUD[0] <= measured["loudness"] <= LOUD[1]:
            out.append(finding("loudness", "The sound is too %s: %.1f LUFS, aim for about -14." % ("quiet" if measured["loudness"] < LOUD[0] else "loud", measured["loudness"])))
    if peak:
        measured["peak"] = float(peak[1])
        if measured["peak"] > PEAK:
            out.append(finding("peak", "The loudest moments reach %.1f dB and can crackle." % measured["peak"]))
    return out, measured


def captions(sequence, start, end):
    """([{lang, srt, vtt}], findings) of every caption track in the exported part; files count from its start."""
    from ..speech import captions as cc
    stored = (sequence.get("captions") or {}).get("tracks") or []
    tracks, out = [], []
    for track in stored:
        rows = [dict(r, start=max(start, r["start"]) - start, end=min(end, r["end"]) - start)
                for r in cc.pieces(sequence, track) if r["end"] > start and r["start"] < end]
        if not rows:
            continue
        tracks.append(dict(lang=track["lang"], srt=cc.write(rows, track["style"], "srt"), vtt=cc.write(rows, track["style"], "vtt")))
        base = next((t for t in stored if t["id"] == track.get("of")), None)
        name = " (%s)" % (track["lang"] or track["name"]) if len(stored) > 1 else ""
        for p in cc.problems(sequence, track, base):
            timed = bool(p["cue"]) or p["code"] == "backwards"
            if not timed or start <= p["at"] < end:
                out.append(finding("caption_" + p["code"], "Captions%s: %s." % (name, p["text"].rstrip(".")), p["at"] if timed else None))
    return tracks, out


def timeline_facts(request):
    """What only the edit knows (titles, takes, speed, added sound), from the frozen request the file was made of."""
    from ..render.hooks import clip_length
    seq, span = request["sequence"], request["range"]
    media = {m["id"]: m for m in request["media"]}
    lanes = {l["id"]: l for l in seq.get("lanes") or []}
    main = next((l["id"] for l in seq.get("lanes") or [] if l.get("main")), "V1")

    def kind(c):
        return c.get("kind") or (media.get(c.get("mediaId")) or {}).get("kind") or "video"
    used = [c for c in seq["clips"] if c["start"] < span["end"] - .001
            and c["start"] + clip_length({"speed": 1, "in": 0, **c}) > span["start"] + .001]
    shown = [c for c in used if not (lanes.get(c.get("track")) or {}).get("hide")]
    footage = [c for c in shown if kind(c) == "video"]
    changed = [c for c in footage if c.get("speed", 1) != 1 or c.get("rev") or c.get("ramp") or c.get("hold")]
    words = [" ".join(str(c.get("text") or "").split()).lower() for c in shown if kind(c) == "text"]
    return dict(overlays=any(kind(c) in ("text", "image") for c in shown),
        single_take=len(footage) == 1 and footage[0].get("track") == main,
        speed=1 if not changed else changed[0].get("speed", 1) if changed[0].get("speed", 1) != 1 else 0,
        extra_audio=any(kind(c) == "audio" and not c.get("muted") and not (lanes.get(c.get("track")) or {}).get("mute") for c in used),
        epic_line=any(EPIC_LINE in w for w in words), final=False)
