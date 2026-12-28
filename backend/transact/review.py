"""The check an agent runs on its own cut: pictures, texts and sound, each problem with its time and a fix.

Only what the timeline data proves is reported. A fix is one ``imk_timeline_apply`` action; every fix is
tried on a copy first, so one that a locked track or a neighbour refuses is never offered. After two
tries the same problem is left for the person.
"""
from ..edit import timeline as tl

MAX_TRIES = 2
GAP = .05
SHORTEST = .4
READ_CHARS = 20.  # characters a second people can still read
LOUD_UNDER_VOICE = .5


def stamp(seconds):
    seconds = max(0., float(seconds))
    return "%02d:%04.1f" % (int(seconds // 60), seconds % 60)


def overlap(a, b):
    return min(tl.end(a), tl.end(b)) - max(a["start"], b["start"])


def find(state, plan=None):
    """Problems of the sequence in time order."""
    out = []

    def add(code, clip, at, text, action="", payload=None):
        out.append(dict(id=code + ":" + (clip["id"] if clip else "video"), code=code, clip_id=clip["id"] if clip else "", at=round(at, 3), time=stamp(at),
                        text=text, fix=dict(action=action, payload=payload) if action else None))

    def patch(clip, **values):
        return "clip_patch", dict(clip_id=clip["id"], patch=values)

    lanes = {l["id"]: l for l in state.get("lanes", [])}
    media = {m["id"]: m for m in state.get("media", [])}
    main = tl.main_id(state)
    shown = [c for c in state.get("clips", []) if not lanes.get(c["track"], {}).get("hide")]
    if not shown:
        add("empty", None, 0, "The video is empty.")
        return out
    texts = sorted((c for c in shown if tl.kind(state, c) == "text"), key=lambda c: c["start"])
    pictures = sorted((c for c in shown if tl.kind(state, c) in ("video", "image")), key=lambda c: c["start"])
    sounds = [c for c in state["clips"] if tl.kind(state, c) == "audio" and not lanes.get(c["track"], {}).get("mute") and not c.get("muted")]
    total = max(tl.end(c) for c in shown + sounds)

    # Cuts. A text over black (an end card) is a picture too.
    covered = 0.
    for c in sorted(pictures + texts, key=lambda c: c["start"]):
        # A title card comes up out of black a moment after the last shot.
        if c["start"] - covered > (.25 if c in texts else GAP):
            row = c if c["track"] == main else None
            follows = row and any(abs(tl.end(p) - covered) < .001 and p["track"] == main for p in pictures)
            add("gap", c, covered, "Nothing is shown for " + format(c["start"] - covered, ".2f") + " s.",
                *(("close_gap", dict(track=main, start=covered, length=c["start"] - covered)) if follows else ()))
        covered = max(covered, tl.end(c))
    seen = []
    for c in (c for c in pictures if c["track"] == main):
        if tl.length(c) < SHORTEST - .01:
            add("short_shot", c, c["start"], "This shot is only " + format(tl.length(c), ".2f") + " s long.",
                "delete", dict(clip_ids=[c["id"]], ripple=True))
        m = media.get(c.get("mediaId")) or {}
        if m.get("kind") != "video":
            continue
        for scene in m.get("scenes") or []:
            if scene.get("flag") and scene["start"] < c["out"] - .001 and scene["end"] > c["in"] + .001:
                add("flagged", c, c["start"], "This shot shows a moment marked as " + str(scene["flag"]) + ".", "delete", dict(clip_ids=[c["id"]], ripple=True))
                break
        for other in seen:
            same = min(other["out"], c["out"]) - max(other["in"], c["in"])
            if other["mediaId"] == c["mediaId"] and same > .5 * min(c["out"] - c["in"], other["out"] - other["in"]):
                add("repeat", c, c["start"], "The same moment is already shown at " + stamp(other["start"]) + ".", "delete", dict(clip_ids=[c["id"]], ripple=True))
                break
        seen.append(c)

    # Texts.
    picture_end = max([tl.end(c) for c in pictures] or [0])
    for i, c in enumerate(texts):
        words = " ".join(str(c.get("text") or "").split())
        if not words:
            add("empty_text", c, c["start"], "This text is empty.", "delete", dict(clip_ids=[c["id"]], ripple=False))
            continue
        need = len(words) / READ_CHARS
        if tl.length(c) < need - .05:
            add("fast_text", c, c["start"], "\"" + words[:40] + "\" needs " + format(need, ".1f") + " s to read and has " + format(tl.length(c), ".1f") + " s.",
                *patch(c, out=round(c["in"] + need * c["speed"], 3)))
        y = float(c.get("ty", .5))
        if not .05 <= y <= .95:
            add("text_edge", c, c["start"], "\"" + words[:40] + "\" is cut off at the edge.", *patch(c, ty=min(.92, max(.08, y))))
        for other in texts[:i]:
            if overlap(other, c) > .05 and abs(float(other.get("ty", .5)) - y) < .08:
                room = c["start"] - other["start"]
                add("text_overlap", other, c["start"], "Two texts are on top of each other.",
                    *(patch(other, out=round(other["in"] + room * other["speed"], 3)) if room > .5 else ()))
                break

    # Sound.
    voices = [c for c in sounds if lanes.get(c["track"], {}).get("vo") or (media.get(c.get("mediaId")) or {}).get("vo")]
    for c in sounds:
        if pictures and tl.end(c) > max(picture_end, max([tl.end(x) for x in texts] or [0])) + .1:
            end = max(picture_end, max([tl.end(x) for x in texts] or [0]))
            add("long_sound", c, end, "The sound goes on after the picture ends.",
                *(patch(c, out=round(c["in"] + (end - c["start"]) * c["speed"], 3)) if end - c["start"] > .2 else ("delete", dict(clip_ids=[c["id"]], ripple=False))))
        if c not in voices and c.get("volume", 1) > LOUD_UNDER_VOICE and any(overlap(c, v) > .1 for v in voices):
            first = next(v for v in voices if overlap(c, v) > .1)
            add("loud_music", c, max(c["start"], first["start"]), "The music is as loud as the voice.", *patch(c, volume=.35))
    for i, c in enumerate(voices):
        if any(overlap(c, v) > .1 for v in voices[:i]):
            add("voices", c, c["start"], "Two voices speak at the same time.")
    heard = sounds or any((media.get(c.get("mediaId")) or {}).get("kind") == "video" and not c.get("muted") and c.get("volume", 1) > 0
                          and not lanes.get(c["track"], {}).get("mute") for c in pictures)
    if not heard:
        add("silent", None, 0, "The video has no sound.")

    # The plan it was made from.
    if isinstance(plan, dict):
        asked = float(plan.get("asked") or plan.get("target") or 0)
        if asked and abs(total - asked) > max(1.5, asked * .05):
            add("length", None, total, "The video is " + format(total, ".1f") + " s long, " + format(asked, ".0f") + " s were asked for.")
        marks = state.get("markers") or []
        for ch in plan.get("chapters") or []:
            if ch["at"] > total or not any(abs(m - ch["at"]) < .5 for m in marks):
                add("chapter", None, ch["at"], "The chapter \"" + str(ch.get("title"))[:60] + "\" has no mark at its time.")
                out[-1]["id"] = "chapter:" + str(ch["at"])
    return sorted(out, key=lambda r: r["at"])


def tried(state, fix):
    """The state after a fix, or None when it cannot be made."""
    try:
        # No snapping: a fix lands exactly where it says.
        return tl.reduce(state, fix["action"], fix["payload"], dict(snap=False))["state"]
    except (ValueError, KeyError, TypeError, ZeroDivisionError):
        return None


def review(state, plan=None, tries=None):
    """Check a cut and offer fixes that solve their problem without making a new one.
    ``tries`` counts the earlier offers per problem. Returns (report, tries to remember)."""
    tries = dict(tries or {})
    problems = find(state, plan)
    remember, work = {}, state
    known = {p["id"] for p in problems}
    for p in problems:
        done = int(tries.get(p["id"], 0))
        if p["fix"] and done < MAX_TRIES:
            after = tried(work, p["fix"])
            if after is not None:
                left = {q["id"] for q in find(after, plan)}
                if p["id"] not in left and not (left - known):
                    work = after
                    p["state"] = "fix"
                    p["try"] = remember[p["id"]] = done + 1
                    continue
        p["fix"] = None
        p["state"] = "person"
        if done:
            remember[p["id"]] = done
    fixes = [p["fix"] for p in problems if p["fix"]]
    return dict(clean=not problems, problems=problems, fixes=fixes, for_person=[p["time"] + " " + p["text"] for p in problems if not p["fix"]],
                duration=round(tl.duration(state), 3)), remember
