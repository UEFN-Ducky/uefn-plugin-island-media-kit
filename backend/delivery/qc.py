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
READING = 20  # characters a second a caption can be read at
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


def caption_tracks(sequence, start, end):
    """([{lang, cues: [{start, end, text}]}], unreadable) with cues cut to the exported range and counted from its start."""
    tracks, unreadable = [], 0
    stored = sequence.get("captions")
    for track in (stored.get("tracks") if isinstance(stored, dict) else None) or []:
        if not isinstance(track, dict) or track.get("hide"):
            continue
        try:
            cues = []
            for cue in track["cues"]:
                a, b, text = float(cue["start"]), float(cue["end"]), str(cue["text"]).strip()
                if text and b > start and a < end:
                    cues.append(dict(start=max(a, start) - start, end=min(b, end) - start, text=text))
        except (KeyError, TypeError, ValueError):
            unreadable += 1
            continue
        if cues:
            lang = re.sub(r"[^A-Za-z0-9-]", "", str(track.get("lang") or track.get("language") or ""))[:12]
            tracks.append(dict(lang=lang, cues=sorted(cues, key=lambda c: c["start"])))
    return tracks, unreadable


def check_captions(tracks, unreadable=0, offset=0.0):
    out = []
    if unreadable:
        out.append(finding("captions_unread", "%d caption track%s could not be read and %s not in the folder." % (unreadable, "" if unreadable == 1 else "s", "is" if unreadable == 1 else "are"), severity="block"))
    for track in tracks:
        name = " (%s)" % track["lang"] if track["lang"] else ""
        before = None
        for cue in track["cues"]:
            length = cue["end"] - cue["start"]
            if length <= 0:
                out.append(finding("caption_time", "A caption ends before it starts%s." % name, offset + cue["start"], "block"))
            elif len(cue["text"].replace("\n", " ")) / length > READING:
                out.append(finding("caption_speed", "This caption is gone before it can be read%s." % name, offset + cue["start"]))
            if before and cue["start"] < before["end"] - .001:
                out.append(finding("caption_overlap", "Two captions show at once%s." % name, offset + cue["start"]))
            if cue["text"].count("\n") > 1:
                out.append(finding("caption_lines", "A caption has more than two lines%s." % name, offset + cue["start"]))
            before = cue
    return out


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
