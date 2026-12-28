"""Turns a plain question ("jump", "loud action", "text victory") into short playable ranges.

Every hit names its source, where it plays, how sure it is and what was measured or read there.
Measurements never claim meaning: fast movement can be offered for "jump", but only as a
candidate, below everything that was said, written or marked."""
from __future__ import annotations
import difflib
import math
import re
import statistics

from .index import percentile

READ = ("words", "text", "marker")
MEASURED = ("scene", "motion", "calm", "loud", "quiet", "beat")
KINDS = READ + MEASURED
_NAMES = dict(
    words="said say says word words speech spoken talk", text="text hud title caption written screen",
    marker="marker markers marked", scene="scene scenes shot shots cut cuts",
    motion="action fast movement motion moving", calm="calm still slow static",
    loud="loud noise noisy", quiet="quiet silent silence pause pauses", beat="beat beats music rhythm bpm")
KIND_OF = {word: kind for kind, words in _NAMES.items() for word in words.split()}
# Things a camera or a microphone may hint at, never prove.
_HINTS = dict(
    motion="jump fall race drift chase drive run fight crash dance flip dash fly slide",
    loud="crash explosion explode boom bang shoot gunshot hit cheer scream")
SKIP = set("a an the of in on at to is are i me my it and or with when where find show search get every all "
           "part parts moment moments place places for".split())
LONGEST, SHORTEST = 8., 1.5


def tokens(text):
    return re.findall(r"\w+", str(text or "").casefold())


def stem(word):
    for tail in ("ing", "ed", "es", "s"):
        if word.endswith(tail) and len(word) - len(tail) >= 3:
            word = word[:-len(tail)]
            if len(word) > 3 and word[-1] == word[-2] and word[-1] not in "aeiouls":
                word = word[:-1]
            break
    return word


def alike(asked, found):
    """How well a read word answers an asked one, 0..1."""
    if asked == found:
        return 1.
    if stem(asked) == stem(found):
        return .95
    if len(asked) >= 5 and len(found) >= 5:
        ratio = difflib.SequenceMatcher(None, asked, found).ratio()
        if ratio >= .84:
            return round(ratio * .85, 3)
    return 0.


def share(asked, found):
    """Part of the asked words that are in ``found``, weighted by how alike they are."""
    return sum(max((alike(a, f) for f in found), default=0.) for a in asked) / len(asked) if asked else 0.


def understand(query, kinds=()):
    """dict(read, measured, asked, hints): where to look and for which words."""
    words = [w for w in tokens(query) if w not in SKIP]
    named = [KIND_OF[w] for w in words if w in KIND_OF]
    asked = [w for w in words if w not in KIND_OF]
    read = [k for k in READ if k in named]
    measured = [k for k in MEASURED if k in named]
    if kinds:
        read, measured = [k for k in READ if k in kinds], [k for k in MEASURED if k in kinds]
    elif not read and (asked or measured):
        read = list(READ)
    if "scene" in measured and len(measured) > 1:
        measured.remove("scene")   # "loud scenes" asks for loud moments
    listing = not asked and not measured      # "markers", "text": everything of that kind
    if not asked and not listing:
        asked = [w for w in words if KIND_OF.get(w) in MEASURED]   # somebody may have said "music"
        listing = bool(kinds) and not words
    hints = [k for k, names in _HINTS.items() if (not kinds or k in kinds) and k not in measured
             and any(stem(a) == stem(n) for a in asked for n in names.split())] if len(read) == 3 or kinds else []
    return dict(read=read, measured=measured, asked=asked, hints=hints, listing=listing)


def _runs(values, accept, gap=1):
    """[first, last] bins where accept holds, joined over short gaps."""
    rows = []
    for n, value in enumerate(values):
        if accept(value):
            if rows and n - rows[-1][1] <= gap + 1:
                rows[-1][1] = n
            else:
                rows.append([n, n])
    return rows


def _hit(kind, start, end, at, confidence, reason, **more):
    return dict(kind=kind, start=start, end=end, at=at, confidence=confidence, reason=reason, **more)


def _clock(seconds):
    return "%d:%04.1f" % (seconds // 60, seconds % 60)


def measured_hits(index, kind):
    """Every moment of one measured kind, in source seconds."""
    size, duration, rows = index["bin"], index["duration"], []
    if kind == "scene":
        if not index["has_video"]:
            return rows
        edges = [dict(at=0., score=.5)] + index["cuts"] + [dict(at=duration, score=0)]
        for n, (a, b) in enumerate(zip(edges, edges[1:])):
            if b["at"] - a["at"] >= .25:
                rows.append(_hit(kind, a["at"], b["at"], a["at"], .5 + .5 * a["score"],
                                 "The recording starts here." if n == 0 else "The picture changes here (%d%%)." % round(a["score"] * 100)))
        return rows
    if kind == "beat":
        for row in index["beats"]:
            step = 60 / row["bpm"]
            count = min(8, max(1, int((row["end"] - row["first"]) / step)))
            times = [round(row["first"] + k * step, 3) for k in range(count + 1) if row["first"] + k * step <= duration]
            rows.append(_hit(kind, times[0], times[-1], times[0], min(.95, row["strength"]),
                             "Steady beat, %g BPM, from %s to %s." % (row["bpm"], _clock(row["start"]), _clock(min(duration, row["end"]))),
                             bpm=row["bpm"], beats=times))
        return rows
    values = index["motion"] if kind in ("motion", "calm") else index["loud"]
    if not values:
        return rows
    usual, top = statistics.median(values), max(values)
    if kind == "motion":
        least = max(.02, usual * 1.5, min(percentile(values, .85), top * .9))
        found, accept = 0, lambda v: v >= least
    elif kind == "calm":
        found, accept = 2, lambda v: v <= max(.003, usual * .4)
    elif kind == "loud":
        least = max(-40., usual + 6)
        found, accept = 0, lambda v: v >= least
    else:
        found, accept = 1, lambda v: v <= max(-50., usual - 20)
    for first, last in _runs(values, accept, gap=1 if not found else 0):
        start, end = first * size, min(duration, (last + 1) * size)
        if end - start < found:
            continue
        peak = max(range(first, last + 1), key=values.__getitem__)
        value, at = values[peak], peak * size
        if kind == "motion":
            sure = .5 + .4 * (value - least) / max(1e-6, top - least)
            why = "Fast movement" + (", %.1f times the usual here." % (value / usual) if usual > .002 else " in a calm recording.")
        elif kind == "calm":
            at, sure = start, .8
            why = "The picture is almost still for %.1f s." % (end - start)
        elif kind == "loud":
            sure = .5 + min(.45, (value - usual) / 60)
            why = "Loud: %.0f dB, %.0f dB above the usual level." % (value, value - usual)
        else:
            at, sure = start, .85
            why = "Quiet for %.1f s." % (end - start)
        rows.append(_hit(kind, start, end, at, sure, why))
    return rows


def word_hits(words, asked):
    """words: [{start, end, text, confidence}] in source seconds."""
    rows = []
    for n, word in enumerate(words):
        if asked and not any(alike(a, f) for a in asked for f in tokens(word["text"])):
            continue
        part = words[n:n + max(1, len(asked) + 2)]
        while len(part) > 1 and (part[-1]["start"] - word["end"] > 4
                                 or not any(alike(a, f) for a in asked for f in tokens(part[-1]["text"]))):
            part = part[:-1]
        fit = share(asked, [t for w in part for t in tokens(w["text"])])
        if fit < .5:
            continue
        around = " ".join(w["text"] for w in words[max(0, n - 3):n + len(part) + 3] if abs(w["start"] - word["start"]) < 6)
        sure = sum(w["confidence"] for w in part) / len(part)
        rows.append(_hit("words", word["start"] - .5, part[-1]["end"] + 1., word["start"], sure * fit,
                         "Said at %s: “%s”" % (_clock(word["start"]), around), text=around))
    return rows


def text_hits(index, asked):
    rows = []
    for row in index["text"]:
        fit = share(asked, tokens(row["text"])) if asked else 1.
        if fit >= .5:
            rows.append(_hit("text", row["start"], max(row["end"], row["start"] + 2), row["start"],
                             (.85 if row["seen"] > 1 else .65) * fit,
                             "On screen from %s: “%s”" % (_clock(row["start"]), row["text"]), text=row["text"]))
    return rows


def markers_of(project, row):
    """Markers that fall on one source: its own, and those of every video that plays it there."""
    found = []

    def read(marker):
        if isinstance(marker, dict):
            at = next((marker[k] for k in ("t", "time", "at") if isinstance(marker.get(k), (int, float))), None)
            return at, str(marker.get("name") or marker.get("label") or "")
        return (marker if isinstance(marker, (int, float)) and not isinstance(marker, bool) else None), ""
    for marker in row.get("markers") or []:
        at, name = read(marker)
        if at is not None:
            found.append(dict(at=float(at), name=name, where="", exact=True))
    for sequence in (project.get("video") or {}).get("seqs") or []:
        for marker in sequence.get("markers") or []:
            at, name = read(marker)
            if at is None:
                continue
            for clip in sequence.get("clips") or []:
                if clip.get("mediaId") != row["id"]:
                    continue
                first, last, speed = float(clip.get("in") or 0), float(clip.get("out") or 0), float(clip.get("speed") or 1)
                inside = (at - float(clip.get("start") or 0)) * speed
                if 0 <= inside < last - first:
                    found.append(dict(at=last - inside if clip.get("rev") else first + inside, name=name,
                                      where=str(sequence.get("name") or ""), exact=not clip.get("ramp") and not clip.get("hold")))
    return found


def marker_hits(markers, asked):
    rows = []
    for mark in markers:
        fit = share(asked, tokens(mark["name"])) if asked else 1.
        if fit >= .5:
            why = "Marker" + (" “%s”" % mark["name"] if mark["name"] else "") + (" in %s." % mark["where"] if mark["where"] else ".")
            rows.append(_hit("marker", mark["at"] - 1, mark["at"] + 3, mark["at"], (1. if mark["exact"] else .6) * fit, why))
    return rows


def playable(hit, index, duration):
    """A short range inside the source that starts just before the moment."""
    start, end, at = hit["start"], hit["end"], hit["at"]
    if end - start > LONGEST:
        start = max(start, at - 2)
        end = min(end, start + LONGEST)
    if end - start < SHORTEST:
        start = min(start, at - .25)
        end = max(end, start + SHORTEST)
    # What is seen should not start on the shot before; what is heard may run over a cut.
    if index and hit["kind"] in ("motion", "calm", "text", "scene"):
        edges = [0.] + [c["at"] for c in index["cuts"]] + [duration]
        low = max((e for e in edges if e <= at + .01), default=0.)
        high = min((e for e in edges if e > at + .01), default=duration)
        if high - low >= .5:
            start, end = max(start, low), min(end, high)
    start = min(max(0., start), max(0., duration - .1))
    end = min(duration, max(end, start + .1))
    return dict(hit, start=round(start, 3), end=round(end, 3), at=round(min(max(at, start), end), 3))


def combine(hits):
    """One row per moment: near hits of different kinds back each other up."""
    rows = []
    for hit in sorted(hits, key=lambda h: (-h["confidence"], h["at"])):
        near = next((r for r in rows if abs(r["at"] - hit["at"]) <= (1.5 if hit["kind"] not in r["_kinds"] else 1.)
                     and (hit["kind"] not in r["_kinds"] or hit["kind"] in READ)), None)
        proof = dict((k, v) for k, v in hit.items() if k not in ("start", "end"))
        if near is None:
            rows.append(dict(start=hit["start"], end=hit["end"], at=hit["at"], confidence=hit["confidence"],
                             reason=hit["reason"], evidence=[proof], _kinds={hit["kind"]}))
        else:
            if hit["kind"] not in near["_kinds"]:
                near["confidence"] = 1 - (1 - near["confidence"]) * (1 - hit["confidence"] / 2)
                near["reason"] += " " + hit["reason"]
            near["evidence"].append(proof)
            near["_kinds"].add(hit["kind"])
    for row in rows:
        row.pop("_kinds")
        row["confidence"] = round(min(1., row["confidence"]), 2)
        for proof in row["evidence"]:
            proof["confidence"] = round(min(1., proof["confidence"]), 2)
    return rows


def search_source(plan, project, row, index, words):
    """All hits of one source, best first."""
    duration = float((index or {}).get("duration") or row.get("duration") or 0)
    if duration <= 0 or not math.isfinite(duration):
        return []
    hits, asked = [], plan["asked"]
    if asked or plan["listing"]:
        if "words" in plan["read"] and words and asked:
            hits += word_hits(words, asked)
        if "text" in plan["read"] and index:
            hits += text_hits(index, asked)
        if "marker" in plan["read"]:
            hits += marker_hits(markers_of(project, row), asked)
    if index:
        for kind in plan["measured"]:
            hits += measured_hits(index, kind)
        for kind in plan["hints"]:
            for hit in measured_hits(index, kind):
                hits.append(dict(hit, confidence=hit["confidence"] * .5,
                                 reason=hit["reason"] + " A candidate only: nobody said, wrote or marked it."))
    hits = [h for h in hits if -.01 <= h["at"] <= duration]
    return combine([playable(h, index, duration) for h in hits])
