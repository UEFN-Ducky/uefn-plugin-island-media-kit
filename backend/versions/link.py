"""A version is a video that follows another one: the same edit in another format or language.

It is an ordinary sequence with version = {of, states, lang, base}. of is the main video. states says per part
(cuts, crop, titles, captions, sound, look) "override" (its own values stay) or "locked" (never touched); a part
without a state follows. A clip keeps its id in every version. base remembers, per clip and part, a fingerprint of
what was last taken from the main video: that tells a change made there from one made here, and both together are a
conflict, which is shown and never settled silently. ui/versions.js has the same parts and the same fingerprint.
"""
from __future__ import annotations

from copy import deepcopy
import math

from ..edit import timeline as tl
from ..edit.presets import ASPECTS

PARTS = ("cuts", "crop", "titles", "captions", "sound", "look")
STATES = ("follow", "override", "locked")
CUTS = frozenset(("start", "in", "out", "speed", "track", "rev", "ramp", "hold", "sampling", "trans", "transDur", "transOut", "transOutDur",
                  "mediaId", "kind", "seqId", "group", "link", "takes", "take"))
SOUND = frozenset(("volume", "muted", "fadeIn", "fadeOut", "gainDb", "pan", "inserts", "fadeInCurve", "fadeOutCurve"))
CROP = frozenset(("fit", "scale", "x", "y", "rot", "flip", "crop", "sx", "sy", "ax", "ay", "skx", "sky", "corners", "anim", "layout"))
TITLES = frozenset(("text", "font", "weight", "size", "color", "outline", "outlineColor", "bg", "align", "glow", "ty", "x", "y", "scale", "rot",
                    "anim", "tanim", "gradient", "tracking", "leading", "shadows", "fit", "flip"))
# The video's own values; everything else on it (name, format, checks) belongs to the version.
VIDEO = dict(markers="cuts", inPt="cuts", outPt="cuts", target="cuts", audio="sound", captions="captions")
WHOLE = "video"


def part_of(key, clip):
    if key in CUTS:
        return "cuts"
    if key in SOUND:
        return "sound"
    if clip.get("kind") == "text":
        return "titles" if key in TITLES else "look"
    return "crop" if key in CROP else "look"


def _text(value):
    if value is None:
        return "n"
    if isinstance(value, bool):
        return "t" if value else "f"
    if isinstance(value, (int, float)):
        return "%d" % math.floor(value * 1e6 + .5)
    if isinstance(value, str):
        return '"' + value + '"'
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(map(_text, value)) + "]"
    return "{" + ",".join(k + ":" + _text(value[k]) for k in sorted(value) if value[k] is not None) + "}"


def fingerprint(value):
    """FNV-1a over UTF-16 units, the same number the panel makes."""
    raw, h = _text(value).encode("utf-16-le"), 2166136261
    for i in range(0, len(raw), 2):
        h = ((h ^ (raw[i] | raw[i + 1] << 8)) * 16777619) & 0xffffffff
    return "%x" % h


def values(clip, part):
    # Marked boxes (keep) are no edit: a version reads the main video's.
    return {k: v for k, v in clip.items() if k not in ("id", "keep") and v is not None and part_of(k, clip) == part}


def prints(clip):
    parts = ("cuts", "titles" if clip.get("kind") == "text" else "crop", "sound", "look")
    return {p: fingerprint(values(clip, p)) for p in parts}


def video_values(q, part):
    return {k: q[k] for k, p in VIDEO.items() if p == part and q.get(k) is not None}


def video_prints(q):
    return {p: fingerprint(video_values(q, p)) for p in ("cuts", "sound", "captions")}


def base_of(q):
    """What a version made of q has taken from it."""
    out = {c["id"]: prints(c) for c in q.get("clips") or []}
    out.update({"lane:" + l["id"]: dict(cuts=fingerprint(l)) for l in q.get("lanes") or []})
    out[WHOLE] = video_prints(q)
    return out


def state_of(q, part):
    return ((q.get("version") or {}).get("states") or {}).get(part, "follow")


def versions_of(sequences, main_id):
    return [q for q in sequences if (q.get("version") or {}).get("of") == main_id]


def main_of(sequences, sequence_id):
    row = next((q for q in sequences if q["id"] == sequence_id), None)
    if row is None:
        raise ValueError("Unknown sequence")
    return next((q for q in sequences if q["id"] == (row.get("version") or {}).get("of")), row)


def _picture(clip):
    return clip.get("kind") not in ("text", "adjust", "audio")


def fill(clip, main, aspect):
    """A picture in another format fills it from the middle until someone frames it."""
    if _picture(clip) and aspect != main.get("aspect", "16:9") and clip.get("fit") != "cover":
        clip["fit"] = "cover"
    return clip


def create(main, aspect="", lang="", name="", make_id=tl.uid):
    aspect = aspect or main.get("aspect", "16:9")
    if aspect not in ASPECTS:
        raise ValueError("Choose a format: " + ", ".join(ASPECTS))
    lang = str(lang or "").strip()[:20]
    if (main.get("version") or {}).get("of"):
        raise ValueError("Make versions of the main video, not of another version")
    if aspect == main.get("aspect", "16:9") and not lang:
        raise ValueError("Give another format or a language")
    q = deepcopy(main)
    q.update(id=make_id(), aspect=aspect, ga={}, name=str(name or "").strip()[:120] or " · ".join(x for x in (main.get("name") or "Video", aspect if aspect != main.get("aspect", "16:9") else "", lang) if x))
    for c in q.get("clips") or []:
        fill(c, main, aspect)
    states = {}
    if aspect != main.get("aspect", "16:9"):
        states["crop"] = "override"
    if lang:
        # Other words: they are translated once and stay.
        states.update(titles="override", captions="override")
    q["version"] = dict(of=main["id"], base=base_of(q), **(dict(states=states) if states else {}), **(dict(lang=lang) if lang else {}))
    return q


def set_states(q, states):
    if not q.get("version"):
        raise ValueError("This is a main video; states belong to its versions")
    if not isinstance(states, dict) or not states:
        raise ValueError("Give states like {\"titles\": \"locked\"}")
    now = dict(q["version"].get("states") or {})
    for part, state in states.items():
        if part not in PARTS or state not in STATES:
            raise ValueError("Parts: %s. States: %s" % (", ".join(PARTS), ", ".join(STATES)))
        now.pop(part, None)
        if state != "follow":
            now[part] = state
    q["version"] = {k: v for k, v in dict(q["version"], states=now).items() if k != "states" or v}
    return q


def _name(clip, media):
    return (clip.get("text") or "").split("\n")[0][:60] if clip.get("kind") == "text" else next((m.get("name") for m in media if m["id"] == clip.get("mediaId")), "") or clip.get("kind") or "clip"


def _end(clips):
    return max([0.] + [tl.end(c) for c in clips])


def update(main, child, media=(), parts=(), resolve=""):
    """The version with the main video's changes, and what was done or left.

    resolve settles conflicts: "main" takes the main video's side, "mine" keeps this one's and stops asking,
    "" leaves them open. parts limits it to some parts and also takes over the ones that are its own; a locked
    part is never touched."""
    if resolve not in ("", "main", "mine"):
        raise ValueError('resolve is "main", "mine" or empty')
    if any(p not in PARTS for p in parts):
        raise ValueError("Parts: " + ", ".join(PARTS))
    q, rows = deepcopy(child), []
    base = q["version"].setdefault("base", {})
    known = bool(base)

    def follows(part):
        state = state_of(q, part)
        return part in parts and state != "locked" if parts else state == "follow"

    def note(kind, clip, part, **more):
        rows.append(dict(kind=kind, part=part, clip_id=clip.get("id", ""), name=clip.get("name", "") if clip.get("id", "") in ("", WHOLE) else _name(clip, media), **more))

    def merge(key, part, theirs, mine, take, clip):
        """One part of one thing, three ways: what was taken last, the main video now, this version now."""
        last = base.setdefault(key, {})
        a, b = fingerprint(theirs), fingerprint(mine)
        if not follows(part):
            return
        if a == b:
            last[part] = a
            return
        changed_there = last.get(part) != a
        changed_here = part in last and last[part] != b
        if not changed_there and not (parts and resolve == "main"):
            note("own", clip, part)
        elif changed_here and not (resolve == "main"):
            if resolve == "mine":
                last[part] = a
                note("own", clip, part)
            else:
                note("conflict", clip, part, why="Changed in the main video and here")
        else:
            take()
            last[part] = a
            note("update", clip, part)

    # Tracks first: the clips stand on them.
    lanes, wanted = {l["id"]: l for l in q.get("lanes") or []}, []
    for lane in main.get("lanes") or []:
        key = "lane:" + lane["id"]
        if lane["id"] in lanes:
            row = lanes.pop(lane["id"])
            merge(key, "cuts", lane, row, lambda row=row, lane=lane: (row.clear(), row.update(deepcopy(lane))), dict(id="", name="Track " + (lane.get("name") or lane["id"])))
            wanted.append(row)
        elif key not in base or any(c["track"] == lane["id"] for c in main.get("clips") or []):
            wanted.append(deepcopy(lane))
            base[key] = dict(cuts=fingerprint(lane))

    ours = {c["id"]: c for c in q.get("clips") or []}
    end_before = _end(c for c in ours.values() if c["id"] in base or not known)
    result = []
    for theirs in main.get("clips") or []:
        ident, mine = theirs["id"], ours.pop(theirs["id"], None)
        text = theirs.get("kind") == "text"
        if mine is None:
            if ident in base:
                if follows("cuts"):
                    note("own", theirs, "cuts", why="Removed here")
            elif follows("cuts") and (not text or state_of(q, "titles") != "locked"):
                new = deepcopy(theirs)
                if state_of(q, "crop") != "follow":
                    fill(new, main, q.get("aspect", "16:9"))
                result.append(new)
                base[ident] = prints(new)
                note("add", new, "cuts")
            continue
        if mine.get("kind") != theirs.get("kind"):
            result.append(mine)
            note("conflict", mine, "cuts", why="Another kind of clip in the main video")
            continue
        for part in prints(theirs):
            def take(part=part, mine=mine, theirs=theirs):
                fresh = deepcopy(values(theirs, part))
                for k in list(values(mine, part)):
                    del mine[k]
                mine.update(fresh)
            merge(ident, part, values(theirs, part), values(mine, part), take, mine)
        result.append(mine)
    shared_end = _end(result)
    for mine in ours.values():
        last = base.get(mine["id"])
        if last is None:
            # Only in this version: an ending of its own stays behind the edit it follows.
            if known and mine["start"] >= end_before - 1e-3 and abs(shared_end - end_before) > 1e-6:
                mine["start"] = max(0, mine["start"] + shared_end - end_before)
                note("move", mine, "cuts", why="Stays at the end")
            result.append(mine)
        elif not follows("cuts") or resolve == "mine":
            result.append(mine)
            if resolve == "mine" and follows("cuts"):
                del base[mine["id"]]
                note("own", mine, "cuts", why="Removed in the main video")
        elif resolve != "main" and any(last.get(p) != h for p, h in prints(mine).items()):
            result.append(mine)
            note("conflict", mine, "cuts", why="Removed in the main video, edited here")
        else:
            del base[mine["id"]]
            note("remove", mine, "cuts")

    used = {c["track"] for c in result}
    have = {l["id"] for l in wanted}
    wanted += [l for ident, l in lanes.items() if ident not in have and (ident in used or "lane:" + ident not in base)]
    for part in ("cuts", "sound", "captions"):
        def take(part=part):
            for k, p in VIDEO.items():
                if p == part:
                    q.pop(k, None)
                    if main.get(k) is not None:
                        q[k] = deepcopy(main[k])
        merge(WHOLE, part, video_values(main, part), video_values(q, part), take, dict(id="", name={"cuts": "Markers and range", "sound": "Sound mix", "captions": "Captions"}[part]))
    for key in ("markers",):
        q.setdefault(key, [])
    for key in ("inPt", "outPt"):
        q.setdefault(key, None)
    changed = any(r["kind"] in ("update", "add", "remove", "move") for r in rows)
    q["lanes"] = wanted or q.get("lanes")
    q["clips"] = tl.resolve(result) if changed else result
    return q, rows


def summary(rows):
    return dict(changes=sum(r["kind"] in ("update", "add", "remove", "move") for r in rows), conflicts=sum(r["kind"] == "conflict" for r in rows), own=sum(r["kind"] == "own" for r in rows))
