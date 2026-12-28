"""What an edit changed in one video: the difference as data, put on or taken off again, the time it touches,
and whether a part of the picture (a timer, a map) stays visible.

A difference holds only what changed, each as ``[before, after]`` with ``[]`` for "was not there"."""
from copy import deepcopy
import json
import math

from ..edit import anim
from ..edit import timeline as tl
from ..edit.presets import ASPECTS, EFFECTS, SK
from ..render import hooks
from ..transform import shape

SILENT = {"markers", "inPt", "outPt", "target", "ga", "name", "vMode"}  # sequence fields nobody sees or hears
SILENT_LANE = {"id", "main", "lock", "name", "height", "color", "sync"}
INTO = ("trans", "transDur", "transAlign", "transDir", "transEase", "transSoft", "transAudio", "transColor")
TIMED = {"id", "start", "in", "out", "anim", "fadeIn", "fadeOut", "transOut", "transOutDur", "group", "link", *INTO}
MAX_SAMPLES = 20000


def sequence(doc, sequence_id):
    """One video's own fields and clips."""
    video = doc.get("video") or {}
    row = next((q for q in tl.sequence_list(video) if q["id"] == (sequence_id or video.get("seqCur"))), None)
    if row is None:
        raise ValueError("Unknown sequence")
    row["clips"], row["lanes"] = row.get("clips") or [], row.get("lanes") or tl.lanes0()
    return row


def state_of(row, media):
    return dict(row, media=media)


def _pairs(before, after):
    same = lambda k: k in before and k in after and before[k] == after[k]
    return {k: [[before[k]] if k in before else [], [after[k]] if k in after else []]
            for k in dict.fromkeys(list(before) + list(after)) if not same(k)}


def _by_id(rows):
    return {r["id"]: r for r in rows or []}


def between(before, after):
    """The difference of two versions of one video."""
    fields = lambda row: {k: v for k, v in row.items() if k != "clips"}
    return dict(row=_pairs(fields(before), fields(after)), clips=_pairs(_by_id(before["clips"]), _by_id(after["clips"])), media={},
                order=[[c["id"] for c in before["clips"]], [c["id"] for c in after["clips"]]])


def difference(before, after, sequence_id):
    """The difference of two versions of a project, which may only touch this video and the media list."""
    def rest(doc):
        video = doc.get("video") or {}
        # A None is the same as a field that is not there.
        return ({k: v for k, v in doc.items() if k not in ("video", "revision", "updated") and v is not None},
                {k: v for k, v in video.items() if k not in SK and k not in ("seqs", "media", "exports") and v is not None},
                [q for q in tl.sequence_list(video) if q["id"] != sequence_id])
    if rest(before) != rest(after):
        raise ValueError("One edit can only change one video. This also changes something else in the project.")
    out = between(sequence(before, sequence_id), sequence(after, sequence_id))
    out["media"] = _pairs(_by_id(before["video"].get("media")), _by_id(after["video"].get("media")))
    return out


def empty(diff):
    return not (diff["row"] or diff["clips"] or diff["media"])


def put(doc, sequence_id, diff, forward=True):
    """Put a difference on a project, or take it off. Returns (project, what was changed by someone since);
    when that list is not empty the project is not usable."""
    old, new = (0, 1) if forward else (1, 0)
    doc = deepcopy(doc)
    video = doc["video"]
    row = sequence(doc, sequence_id)
    clips, media = _by_id(row["clips"]), _by_id(video.get("media"))
    clash = []
    for name, now, pairs in (("clip_id", clips, diff["clips"]), ("field", row, diff["row"]), ("media_id", media, diff["media"])):
        for key, pair in pairs.items():
            if name == "media_id" and not forward and not pair[0]:
                continue  # footage that was added stays: something else may use it by now
            if ([now[key]] if key in now else []) != pair[old]:
                clash.append({name: key, "text": "This was changed afterwards."})
            elif pair[new]:
                now[key] = deepcopy(pair[new][0])
            else:
                now.pop(key, None)
    if clash:
        return doc, clash
    wanted = [i for i in diff["order"][new] if i in clips]
    row["clips"] = [clips[i] for i in wanted + [i for i in clips if i not in set(wanted)]]
    for ident in diff["clips"]:
        mine = clips.get(ident)
        for other in row["clips"] if mine else ():
            if other["id"] not in diff["clips"] and other["track"] == mine["track"] and min(tl.end(mine), tl.end(other)) - max(mine["start"], other["start"]) > .01:
                clash.append(dict(clip_id=ident, text="Another clip is in its place now."))
                break
    if clash:
        return doc, clash
    known = {q["id"]: q for q in video["seqs"]}
    before = known[sequence_id].get("vMode")
    known[sequence_id].clear()
    known[sequence_id].update(row)
    if video.get("seqCur") == sequence_id:
        video.update({k: deepcopy(row.get(k)) for k in SK})
    video["media"] = list(media.values())
    tl.validate(state_of(row, video["media"]))
    video["exports"] = {k: v for k, v in (video.get("exports") or {}).items() if k not in (before, row.get("vMode"))}
    return doc, []


# What it looks like at one moment ----------------------------------------------------------------

def pose(clip, at):
    """Position, size, turn and opacity of a clip at a time of the video."""
    keys, local = clip.get("anim") or [], at - clip["start"]
    moved = {p: anim.value(keys, p, local) for p in anim.PROPS} if keys else anim.IDENTITY
    return dict(scale=round(clip.get("scale", 1) * moved["scale"], 4), x=round(clip.get("x", 0) + moved["x"], 3), y=round(clip.get("y", 0) + moved["y"], 3),
                rot=round(clip.get("rot", 0) + moved["rot"], 3), opacity=round(clip.get("opacity", 1) * moved["opacity"], 4))


def _into(clip):
    """The transition into a clip: (seconds before its start, seconds after it, how it looks). Only one that plays
    real frames of both clips starts before the cut."""
    if clip.get("trans", "none") == "none":
        return 0., 0., ()
    length = clip.get("transDur") or .5
    early = dict(center=length / 2, end=length).get(clip.get("transAlign"), 0.)
    return early, length - early, tuple(clip.get(k) for k in INTO)


def _beyond(state, clip, fixed):
    """What a clip shows outside its own time, lent to the transitions at its two cuts: [(from, to, what)]."""
    out, end = [], tl.end(clip)
    early = _into(clip)[0]
    if early:
        out.append((clip["start"] - early, clip["start"], (fixed, _into(clip), _look(clip, clip["start"]))))
    for other in state["clips"]:
        if other.get("transAlign") and other["track"] == clip["track"] and other["id"] != clip["id"] and abs(other["start"] - end) < .05 and _into(other)[1]:
            out.append((end, end + _into(other)[1], (fixed, _look(clip, end - .001))))
    return out


def _look(clip, at):
    local, left = at - clip["start"], tl.end(clip) - at
    edges = []
    for name, near in (("fadeIn", local), ("fadeOut", left)):
        if near < (clip.get(name) or 0):
            edges.append((name, clip[name], round(near, 3)))
    _, late, how = _into(clip)
    if local < late:
        edges.append((how, round(local, 3)))
    if clip.get("transOut", "none") != "none" and left < (clip.get("transOutDur") or .5):
        edges.append(("transOut", clip["transOut"], round(left, 3)))
    return round(hooks.source_at(clip, local), 3), tuple(pose(clip, at).values()), tuple(edges)


def _cues(captions):
    found = {}
    for t, track in enumerate((captions or {}).get("tracks") or []):
        for i, cue in enumerate(track.get("cues") or []):
            found[(track.get("id", t), cue.get("id", i))] = cue
    return found


def _captions_shown(state):
    from ..speech.captions import pieces
    return {(t.get("id"), json.dumps({k: v for k, v in t.items() if k != "cues"}, sort_keys=True), p["start"], p["end"], p["text"], p["speaker"], str(p["words"]))
            for t in (state.get("captions") or {}).get("tracks") or [] for p in pieces(state, t)}


def _whole_video(before, after, diff):
    """Whether a sequence or track setting changes everything, and the times of changed captions."""
    spans = []
    for key, (old, new) in diff["row"].items():
        if key in SILENT:
            continue
        if key == "lanes":
            a, b = _by_id(old[0] if old else []), _by_id(new[0] if new else [])
            loud = lambda lane: {k: v for k, v in lane.items() if k not in SILENT_LANE and v not in (False, None)}
            if any(loud(a[i]) != loud(b[i]) for i in set(a) & set(b)):
                return True, []
        elif key == "captions":
            spans += [(row[2], row[3]) for row in _captions_shown(before) ^ _captions_shown(after)]
        else:
            return True, []
    return False, spans


def time_range(before, after, diff, fps):
    """(start, end, exactness) in seconds of everything that looks or sounds different, or None."""
    length = max(tl.duration(before), tl.duration(after))
    whole, spans = _whole_video(before, after, diff)
    if whole:
        return 0., length, 1 / fps
    sides = [[c for pair in diff["clips"].values() for c in pair[i]] for i in (0, 1)]
    clips = sides[0] + sides[1]
    step = 1
    if clips:
        first, last = math.floor(min(c["start"] for c in clips) * fps), math.ceil(max(tl.end(c) for c in clips) * fps)
        step = max(1, math.ceil((last - first) / MAX_SAMPLES))
        fixed = {id(c): json.dumps({k: v for k, v in c.items() if k not in TIMED}, sort_keys=True) for c in clips}
        hits = []
        for f in range(first, last, step):
            at = f / fps + .0005
            a, b = (sorted((fixed[id(c)],) + _look(c, at) for c in side if c["start"] <= at < tl.end(c)) for side in sides)
            if a != b:
                hits.append(f)
        if hits:
            spans.append((hits[0] / fps, (hits[-1] + step) / fps))
        for pair in diff["clips"].values():
            rows = [_beyond(state, side[0], fixed[id(side[0])]) if side else [] for state, side in zip((before, after), pair)]
            spans += [row[:2] for a, b in (rows, rows[::-1]) for row in a if row not in b]
    if not spans:
        return None
    return max(0., min(s for s, _ in spans)), min(length, max(e for _, e in spans)), step / fps


# Protected things --------------------------------------------------------------------------------

def _cropped(clip, rect):
    left, top, right, bottom = shape.crop_of(clip)
    x, y, w, h = rect
    return x < left - 1e-6 or y < top - 1e-6 or x + w > 1 - right + 1e-6 or y + h > 1 - bottom + 1e-6


def _inside(clip, m, rect, frame, at, cap=None):
    w, h = frame
    sw, sh = float(m.get("w") or w), float(m.get("h") or h)
    p = pose(clip, at)
    zoom = next((row[3] for row in EFFECTS if row[0] == clip.get("effect") and len(row) > 3), 1)
    scale = min(p["scale"], cap or p["scale"]) * zoom * (max if clip.get("fit") == "cover" else min)(w / sw, h / sh)
    x, y, rw, rh = rect
    if _cropped(clip, rect):
        return False
    flip, turn, placed = -1 if clip.get("flip") else 1, math.radians(p["rot"]), shape.matrix(clip, sw, sh)
    for cx, cy in ((x, y), (x + rw, y), (x, y + rh), (x + rw, y + rh)):
        dx, dy = shape.at(placed, cx, cy)
        dx, dy = dx * scale * flip, dy * scale
        px = w / 2 + p["x"] * w / 100 + dx * math.cos(turn) - dy * math.sin(turn)
        py = h / 2 + p["y"] * h / 100 + dx * math.sin(turn) + dy * math.cos(turn)
        if not (-1 <= px <= w + 1 and -1 <= py <= h + 1):
            return False
    return True


def hidden(before, after, diff, area, fps):
    """Where a part of the footage's picture leaves the frame because of the edit, on every frame.
    ``area`` = {name, rect: [x, y, w, h] as parts of the picture from 0 to 1, media_id?, clip_id?}."""
    frame = ASPECTS.get(after.get("aspect") or "16:9", ASPECTS["16:9"])
    old_frame = ASPECTS.get(before.get("aspect") or "16:9", ASPECTS["16:9"])
    was, out = _by_id(before["clips"]), []
    hidden_lanes = {l["id"] for l in after["lanes"] if l.get("hide")}
    for clip in after["clips"]:
        if (clip["id"] not in diff["clips"] and frame == old_frame) or clip["track"] in hidden_lanes or tl.kind(after, clip) not in ("video", "image"):
            continue
        if area.get("clip_id", clip["id"]) != clip["id"] or area.get("media_id", clip.get("mediaId")) != clip.get("mediaId"):
            continue
        m, old = tl.media(after, clip.get("mediaId")) or {}, was.get(clip["id"])
        first, last = math.floor(clip["start"] * fps), math.ceil(tl.end(clip) * fps)
        step = max(1, math.ceil((last - first) / MAX_SAMPLES))
        times = [f / fps for f in range(first, last, step)]
        shown = lambda at: old is None or not old["start"] <= at < tl.end(old) or _inside(old, m, area["rect"], old_frame, at)
        bad = [at for at in times if not _inside(clip, m, area["rect"], frame, at) and shown(at)]
        if not bad:
            continue
        if _cropped(clip, area["rect"]):
            out.append(dict(protect=area["name"], clip_id=clip["id"], start=round(bad[0], 3), end=round(bad[-1] + step / fps, 3),
                            text="The crop cuts \"%s\" off. Crop less on that side, or show it as an inset." % area["name"]))
            continue
        low, high = 0., max(pose(clip, at)["scale"] for at in bad)
        for _ in range(16):
            middle = (low + high) / 2
            low, high = (middle, high) if all(_inside(clip, m, area["rect"], frame, at, middle) for at in bad) else (low, middle)
        best = math.floor(low * 100) / 100
        row = dict(protect=area["name"], clip_id=clip["id"], start=round(bad[0], 3), end=round(bad[-1] + step / fps, 3), highest_scale=best)
        row["text"] = "\"%s\" leaves the picture. " % area["name"] + (
            "Scale at most %s keeps it, or show it as an inset." % best if best >= 1 else "Move the picture less, or show it as an inset.")
        out.append(row)
    return out


def broken(before, diff, protect):
    """What the edit changes although it is protected (tracks locked at the start always are)."""
    out = []
    locked = {l["id"] for l in before["lanes"] if l.get("lock")}
    lanes = [_by_id(side[0]) if side else {} for side in diff["row"].get("lanes", [[], []])]
    for ident in locked:
        if "lanes" in diff["row"] and lanes[0].get(ident) != lanes[1].get(ident):
            out.append(dict(protect="track.locked", track=ident, text="This track is locked."))
    tracks = {p[6:] for p in protect if p.startswith("track:")}
    for ident, pair in diff["clips"].items():
        on = {c["track"] for side in pair for c in side}
        if on & locked:
            out.append(dict(protect="track.locked", clip_id=ident, text="This clip is on a locked track."))
        elif "clip:" + ident in protect or on & tracks:
            out.append(dict(protect="clip:" + ident if "clip:" + ident in protect else "track:" + sorted(on & tracks)[0], clip_id=ident, text="This clip is protected."))
    if "captions" in diff["row"] and {"captions", "captions.manual"} & set(protect):
        old, new = diff["row"]["captions"]
        for key, (cue, _) in _pairs(_cues(old[0] if old else {}), _cues(new[0] if new else {})).items():
            own = cue and cue[0].get("lock")  # a caption is locked when it is changed by hand
            if "captions" in protect or own:
                out.append(dict(protect="captions" if "captions" in protect else "captions.manual", caption=str(key[1]),
                                text="A person wrote or locked this caption." if own else "Captions are protected."))
    return out


# In words ----------------------------------------------------------------------------------------

def _short(value):
    return value if len(json.dumps(value, default=str)) <= 400 else "(long)"


def describe(diff, media, fps=30.):
    """The difference as a list a person or an agent can read."""
    names, out = {m["id"]: m.get("name") for m in media or []}, []
    for ident, (old, new) in diff["clips"].items():
        clip = (new or old)[0]
        row = dict(clip_id=ident, name=str(clip.get("text") or names.get(clip.get("mediaId")) or "")[:60], track=clip["track"],
                   what="changed" if old and new else "added" if new else "removed", start=round(clip["start"], 3), end=round(tl.end(clip), 3))
        if old and new:
            row["fields"] = {k: [_short(p[0][0]) if p[0] else None, _short(p[1][0]) if p[1] else None] for k, p in _pairs(old[0], new[0]).items()}
        if new and clip.get("kind") != "text":
            keyed = [clip["start"] + k["t"] for k in clip.get("anim") or [] if k["t"] <= tl.length(clip)]
            sizes = [pose(clip, at)["scale"] for at in [clip["start"], tl.end(clip)] + keyed]
            row["scale"] = [min(sizes), max(sizes)]
        out.append(row)
    for key, (old, new) in diff["row"].items():
        out.append(dict(field=key, what="changed", fields={key: [_short(old[0]) if old else None, _short(new[0]) if new else None]}))
    for ident, (old, new) in diff["media"].items():
        out.append(dict(media_id=ident, name=(new or old)[0].get("name", ""), what="changed" if old and new else "added" if new else "removed"))
    return out


def at_frame(state, frame, fps):
    """What is on screen at one frame, from the timeline: every clip with its place and its time in the footage."""
    at, lanes = frame / fps, {l["id"]: i for i, l in enumerate(state["lanes"]) if not l.get("hide")}
    rows = []
    for c in sorted((c for c in state["clips"] if c["track"] in lanes), key=lambda c: lanes[c["track"]]):
        if c["start"] <= at + 1e-6 < tl.end(c) and tl.kind(state, c) != "audio":
            row = dict(clip_id=c["id"], **pose(c, at))
            row.update(dict(text=str(c.get("text"))[:80]) if tl.kind(state, c) == "text" else
                       dict(media_id=c.get("mediaId"), source_time=round(hooks.source_at(c, at - c["start"]), 3)))
            rows.append(row)
    return dict(frame=frame, time=round(at, 3), clips=rows)
