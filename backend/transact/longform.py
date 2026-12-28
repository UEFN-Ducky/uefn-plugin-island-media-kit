"""Plans for recipes and for videos longer than a trailer (up to three hours), built from the same scene rows.

Shots play at their own speed and no moment is used twice: a part that runs out of footage gets
shorter and says what still has to be recorded, instead of being filled with slow motion or repeats.
"""
import math
import random

from ..edit import trailer as t
from ..edit.export_transitions import TRANSITIONS
from .recipes import ONE_TAKE, RECIPES, SHORT_TRAILER

MAX_SECONDS = 10800.
CLASSIC_SECONDS = 90.
HOOK_SECONDS = 20.
END_SECONDS = 10.
CHAPTER_SECONDS = 60.
MIN_CHAPTER = 10.
MAX_CHAPTERS = 40
MAX_SHOTS = 600
ENERGY = {"hook": .9, "feature": .5, "chapter": .55, "montage": .9, "end": 0.}
OPENINGS = {"action": "Straight into the action", "reveal": "Reveal the place", "payoff": "The payoff first"}


def wanted(brief, target, draft=None):
    """Whether this plan is made here instead of by the short trailer planner."""
    if isinstance(draft, dict) and draft.get("story"):
        return True
    recipe = brief.get("recipe") or SHORT_TRAILER
    if recipe not in (SHORT_TRAILER, ONE_TAKE):
        return True
    try:
        return float(target) > CLASSIC_SECONDS
    except (TypeError, ValueError):
        return False


def chapter_rows(brief):
    """Chapters as the brief gives them: names, or {title, length}."""
    out = []
    for row in brief.get("chapters") or []:
        row = row if isinstance(row, dict) else dict(title=row)
        title = " ".join(str(row.get("title") or "").split())[:80]
        if title:
            out.append(dict(title=title, length=t.number(row.get("length"), 0., 0., MAX_SECONDS)))
    return out[:MAX_CHAPTERS]


def skeleton(brief, target):
    """The recipe's sections with lengths that add up to the target. The opening and the ending
    stay short however long the video is; the parts between them share what is left."""
    recipe = RECIPES[brief.get("recipe") or SHORT_TRAILER]
    rows = [dict(id=i, name=n, role=r, length=share * target) for i, n, r, share in recipe["sections"]
            if not (r == "end" and brief["style"]["type"] == t.CLEAN)]
    for row in rows:
        cap = HOOK_SECONDS if row["role"] == "hook" else END_SECONDS if row["role"] == "end" else None
        if cap and row["length"] > cap:
            row["length"] = cap
    fixed = sum(r["length"] for r in rows if r["role"] in ("hook", "end"))
    free = sum(r["length"] for r in rows if r["role"] not in ("hook", "end"))
    for row in rows:
        if row["role"] not in ("hook", "end"):
            row["length"] *= (target - fixed) / free
    out = []
    for row in rows:
        if row["role"] != "chapter":
            out.append(row)
            continue
        given = chapter_rows(brief)
        count = len(given) or int(t.clamp(round(row["length"] / CHAPTER_SECONDS), 1, MAX_CHAPTERS))
        asked = sum(c["length"] for c in given)
        open_rows = sum(1 for c in given if not c["length"]) if given else count
        # Named lengths are kept in proportion; chapters without one share the rest evenly.
        share = max(0., row["length"] - asked) / open_rows if open_rows else 0.
        if open_rows and share < MIN_CHAPTER:
            share = row["length"] / count
        lengths = [(given[i]["length"] if given else 0.) or share for i in range(count)]
        scale = row["length"] / sum(lengths)
        for i in range(count):
            title = given[i]["title"] if given else ""
            out.append(dict(id="ch" + str(i + 1), name=title[:40] or row["name"] + " " + str(i + 1), role="feature", chapter=True,
                            title=title, length=lengths[i] * scale))
    for row in out:
        row["length"] = round(max(.5, row["length"]), 1)
    # Rounding goes into the longest part, so the plan is as long as it was asked to be.
    longest = max(out, key=lambda r: r["length"])
    longest["length"] = round(longest["length"] + target - sum(r["length"] for r in out), 1)
    return out


def from_draft(rows):
    """A draft's own section list: any number of parts in the given order."""
    out, seen = [], set()
    for index, d in enumerate(rows[:200]):
        if not isinstance(d, dict):
            continue
        ident = str(d.get("id") or "part" + str(index + 1))[:40]
        if ident in seen:
            continue
        seen.add(ident)
        role = d.get("role") if d.get("role") in t.ROLE_DEFAULTS else t.ROLES.get(ident, "feature")
        row = dict(id=ident, name=str(d.get("name") or ident)[:40], role=role, length=t.number(d.get("length"), 0., 0., MAX_SECONDS))
        if d.get("chapter"):
            row["chapter"] = True
        out.append(row)
    return out


class Footage:
    """The usable moments, each handed out once."""

    def __init__(self, rows):
        self.rows = rows
        self.used = set()

    def take(self, media_id, a, b):
        for i, r in enumerate(self.rows):
            if r["media_id"] == media_id and min(b, r["end"]) - max(a, r["start"]) > .05:
                self.used.add(i)

    def pick(self, seconds, energy, longest, rng, pool=None, cost=None, straight=False):
        """Moments that add up to ``seconds``, best match first, spread out while there is a choice.
        ``straight`` takes them one after the other instead, so talk stays in one piece."""
        free = [i for i in (pool if pool is not None else range(len(self.rows))) if i not in self.used]
        cost = cost or (lambda r: abs(r["score"] - energy))
        if not straight:
            free.sort(key=lambda i: cost(self.rows[i]) + rng.random() * .05)
        picks, left = [], seconds
        for spread in ((False,) if straight else (True, False)):
            for i in free:
                if left < t.MIN_SHOT or len(picks) >= MAX_SHOTS:
                    break
                if i in self.used:
                    continue
                r = self.rows[i]
                if spread and any(j in self.used and self.rows[j]["media_id"] == r["media_id"] for j in (i - 1, i + 1) if 0 <= j < len(self.rows)):
                    continue
                a, b = t.shot_window(r, min(left, longest))
                if b - a < t.MIN_SHOT - 1e-6:
                    continue
                self.used.add(i)
                left -= b - a
                picks.append(dict(media_id=r["media_id"], **{"in": a, "out": b}, use=True, score=round(r["score"], 3), tag=r["tag"]))
        return picks


def in_time_order(picks, order, join):
    """Shots in the order they were recorded; ``join`` keeps an unbroken stretch as one shot, so talk is not cut."""
    out = []
    for s in sorted(picks, key=lambda s: (order.get(s["media_id"], 0), s["in"])):
        if join and out and out[-1]["media_id"] == s["media_id"] and abs(out[-1]["out"] - s["in"]) < .01:
            out[-1] = dict(out[-1], out=s["out"], score=round(max(out[-1].get("score") or 0, s.get("score") or 0), 3))
        else:
            out.append(s)
    return out


def seconds_of(shots):
    return round(sum(s["out"] - s["in"] for s in shots if s.get("use", True)), 3)


def openings(footage, hook, rng, longest):
    """Up to three openings with different moments: the one in the plan and others from footage the
    plan does not use. Each is as long as the hook, so trying one leaves the rest of the edit alone."""
    if not hook or not hook.get("shots"):
        return []
    current = hook.get("opening") or "action"
    out = [dict(id=current, name=OPENINGS[current], current=True, shots=[dict(s) for s in hook["shots"]])]
    length = seconds_of(hook["shots"])
    ends = {}
    for r in footage.rows:
        ends[r["media_id"]] = max(ends.get(r["media_id"], 0.), r["end"])
    late = lambda r: 1 - r["end"] / (ends[r["media_id"]] or 1)
    costs = {"action": lambda r: 1 - r["score"],
             "reveal": lambda r: r["score"] + .3 * (1 - late(r)),
             "payoff": lambda r: late(r) + .5 * (1 - r["score"])}
    for ident in OPENINGS:
        if ident == current:
            continue
        shots = footage.pick(length, 0, longest, rng, cost=costs[ident])
        if shots and abs(seconds_of(shots) - length) < t.MIN_SHOT:
            out.append(dict(id=ident, name=OPENINGS[ident], current=False, shots=shots))
    return out


def use_opening(plan, ident):
    """The plan with another of its openings in the hook. Everything after the hook stays as it is."""
    chosen = next((o for o in plan.get("openings") or [] if o.get("id") == ident), None)
    hook = next((s for s in plan.get("sections") or [] if s.get("role") == "hook"), None)
    if chosen is None or hook is None:
        raise ValueError("This plan has no opening called " + str(ident))
    old = seconds_of(hook["shots"])
    shots = [dict(s) for s in chosen["shots"]]
    patch = dict(shots=shots, opening=ident)
    if plan.get("story"):
        patch["length"] = seconds_of(shots) or old
    return dict(plan, sections=[dict(s, **patch) if s is hook else s for s in plan["sections"]],
                openings=[dict(o, current=o["id"] == ident) for o in plan["openings"]])


def chapters(sections):
    """Chapter marks at the times the finished video has them. The first is always 0:00."""
    if not any(s.get("chapter") for s in sections):
        return []
    starts, _ = t.section_starts(sections)
    out = []
    for s in sections:
        if s.get("chapter") and s["length"] > 0:
            out.append(dict(at=round(starts[s["id"]], 3), title=s["name"]))
    if out and out[0]["at"] > 0:
        first = sections[0]
        out.insert(0, dict(at=0., title=first["name"]))
    return out


def plan(state, brief, target, seed=0, media_ids=None, draft=None):
    """Make or repair a plan for a recipe or a long video. ``brief`` is already normalized."""
    recipe_id = brief.get("recipe") or SHORT_TRAILER
    recipe = RECIPES[recipe_id]
    target = t.number(target, float(recipe["seconds"]), 5., MAX_SECONDS)
    draft = draft if isinstance(draft, dict) else {}
    drafts = {str(d["id"]): d for d in draft.get("sections") or [] if isinstance(d, dict) and d.get("id")}
    sections = skeleton(brief, target)
    if draft.get("story") or (drafts and not any(s["id"] in drafts for s in sections)):
        sections = from_draft(draft.get("sections") or []) or sections
    # Epic's clean type has no text and no end card, whatever the draft says.
    clean = brief["style"]["type"] == t.CLEAN
    if clean:
        sections = [s for s in sections if s["role"] != "end"]
    cut = recipe["cut"]
    if recipe_id == SHORT_TRAILER:
        cut = t.clamp(target / 60, 2., 6.)
    rows, skipped = t.candidates(state, media_ids, cut)
    media = {m["id"]: m for m in state.get("media", [])}
    order = {ident: i for i, ident in enumerate(media_ids or media)}
    rows.sort(key=lambda r: (order.get(r["media_id"], 0), r["start"]))
    footage = Footage(rows)
    rng = random.Random(int(seed or 0))
    result, asked = [], {}
    for index, section in enumerate(sections):
        d = drafts.get(section["id"], {})
        role = section["role"]
        shots = []
        if role != "end":
            for s in d.get("shots") or [] if isinstance(d.get("shots"), list) else []:
                m = media.get(s.get("media_id")) if isinstance(s, dict) else None
                if not m:
                    continue
                duration = float(m.get("duration") or 0) or 1e9
                a = t.number(s.get("in"), None, 0., duration)
                b = t.number(s.get("out"), None, 0., duration)
                if a is None or b is None or b - a < t.MIN_SHOT - 1e-6 or t.flagged(m, a, b):
                    continue
                shots.append(dict(media_id=m["id"], **{"in": round(a, 3), "out": round(b, 3)}, use=bool(s.get("use", True)),
                                  score=s.get("score") if isinstance(s.get("score"), (int, float)) else None, tag=str(s.get("tag") or "Scene")[:40]))
                footage.take(m["id"], a, b)
        if d.get("length") is not None:
            length = t.number(d["length"], section["length"], 0., MAX_SECONDS)
        else:
            length = round(sum(s["out"] - s["in"] for s in shots), 3) or section["length"]
        text = d.get("text")
        if text is None:
            text = section.get("title") or ("" if role == "feature" else t.default_text(section, brief) if role in ("hook", "end") else "")
        transition = d.get("transition")
        if transition not in TRANSITIONS:
            transition = "dipBlack" if role == "end" or section.get("chapter") else "none"
        row = dict(id=section["id"], name=str(d.get("name") or section["name"])[:40], role=role, length=length,
                   cut_every=t.number(d.get("cut_every"), cut, .5, 600.) if role != "end" else 0.,
                   energy=t.number(d.get("energy"), ENERGY.get(role, .5), 0., 1.), transition=transition,
                   text="" if clean else str(text)[:120], shots=shots)
        if section.get("chapter"):
            row["chapter"] = True
        if role == "hook":
            row["opening"] = d.get("opening") if d.get("opening") in OPENINGS else "action"
        asked[row["id"]] = length
        result.append(row)
    # Fill the parts. In time order each part has its own stretch of the recordings and borrows from the
    # rest only when that stretch is used up; the hook picks first because it needs the strongest moment.
    body = [s for s in result if s["role"] not in ("hook", "end")]
    whole = sum(s["length"] for s in body) or 1.
    at, pools = 0., {}
    for s in body:
        a = int(math.floor(at / whole * len(rows)))
        at += s["length"]
        pools[s["id"]] = range(a, int(math.floor(at / whole * len(rows) + 1e-6)))
    by_time = recipe["order"] == "time"
    for s in sorted(result, key=lambda s: s["role"] != "hook"):
        if s["role"] == "end":
            continue
        # Shots left out by hand still count: leaving one out makes the part shorter, it is not filled again.
        need = s["length"] - sum(x["out"] - x["in"] for x in s["shots"])
        talk = bool(recipe.get("talk")) and s["role"] != "hook"
        if need >= t.MIN_SHOT:
            picks = []
            if by_time and s["id"] in pools:
                picks = footage.pick(need, s["energy"], s["cut_every"], rng, pools[s["id"]], straight=talk)
                need -= seconds_of(picks)
            if need >= t.MIN_SHOT:
                picks += footage.pick(need, s["energy"], s["cut_every"], rng, straight=talk)
            s["shots"] += in_time_order(picks, order, talk) if by_time or s["role"] != "hook" else picks
        else:
            over = seconds_of(s["shots"]) - s["length"]
            while over > .01:
                last = [x for x in s["shots"] if x["use"]][-1]
                span = last["out"] - last["in"]
                if span - over >= t.MIN_SHOT:
                    last["out"] = round(last["out"] - over, 3)
                    over = 0
                elif sum(x["use"] for x in s["shots"]) > 1:
                    s["shots"].remove(last)
                    over -= span
                else:
                    break
        s["length"] = seconds_of(s["shots"])
    missing = []
    for s in result:
        short = asked[s["id"]] - sum(x["out"] - x["in"] for x in s["shots"])
        if s["role"] != "end" and short > 1.:
            missing.append(dict(section_id=s["id"], name=s["name"], seconds=round(short, 1),
                                ask="Record about " + str(int(math.ceil(short))) + " s more for \"" + s["name"] + "\"."))
    # A plan that comes back keeps the footage it already reported as missing.
    if draft.get("story") and not missing and isinstance(draft.get("missing"), list):
        missing = [m for m in draft["missing"] if isinstance(m, dict)][:MAX_CHAPTERS * 2]
    total = sum(s["length"] for s in result)
    doc = dict(version=1, brief=brief, target=round(total, 1), asked=round(t.number(draft.get("asked"), target, 5., MAX_SECONDS), 1), seed=int(seed or 0),
               kind=recipe_id, story=True, planner=str(draft.get("planner") or "built-in")[:60], sections=result,
               skipped=dict(flagged=skipped["flagged"], idle=skipped["idle"]), unanalysed=skipped["unanalysed"], candidates=len(rows),
               chapters=chapters(result), missing=missing, check=list(recipe["check"]))
    hook = next((s for s in result if s["role"] == "hook"), None)
    doc["openings"] = openings(footage, hook, rng, hook["cut_every"] if hook else cut)
    if brief["ai_voiceover"]:
        given = draft.get("voiceover")
        doc["voiceover"] = t.repair_voiceover(given, result, brief) if isinstance(given, list) else t.default_voiceover(result, brief)
        if draft.get("voiceover_writer"):
            doc["voiceover_writer"] = str(draft["voiceover_writer"])[:60]
    return doc
