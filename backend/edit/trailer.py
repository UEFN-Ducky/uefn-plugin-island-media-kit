"""Auto Trailer: a reviewed section plan built from scene rows, laid onto a sequence.

A plan is plain data the panel, an MCP agent or an LLM draft can edit before it is
built: ordered sections (hook, features, action montage, end card) with a length, a
cut cadence, an energy target, a transition into the section, a text line and the
picked shots. ``plan`` makes or repairs one from the sequence's media rows; ``apply``
lays it on the sequence state. Both are pure functions over the video state dict.

A brief with a recipe, or a target above 90 seconds, is planned by transact/longform.py; the
plan has the same shape (``story`` is set) and is laid out by the same ``apply``.
"""
from __future__ import annotations
from copy import deepcopy
import math
import random
import re
from .presets import ASPECTS, CLIP0, EFFECTS, FILTERS, TEXTP
from .export_transitions import TRANSITIONS
from .timeline import clamp, main_id, new_lane, uid

STRUCTURES = {
    "gameplay": (("hook", "Hook", .105), ("f1", "Feature 1", .115), ("f2", "Feature 2", .115),
                 ("f3", "Feature 3", .115), ("montage", "Action montage", .40), ("end", "End card", .15)),
    "cinematic": (("hook", "Hook", .13), ("f1", "Feature 1", .14), ("f2", "Feature 2", .14),
                  ("f3", "Feature 3", .14), ("montage", "Montage", .29), ("end", "End card", .16)),
    "short": (("hook", "Hook", .18), ("f1", "Feature", .24), ("montage", "Action montage", .40), ("end", "End card", .18)),
    # Epic's Discover trailer: clean picture from start to end, so no text, logo or end card.
    "discover": (("hook", "Hook", .13), ("f1", "Feature 1", .14), ("f2", "Feature 2", .14),
                 ("f3", "Feature 3", .14), ("montage", "Action montage", .45)),
}
CLEAN = "discover"
ROLES = {"hook": "hook", "f1": "feature", "f2": "feature", "f3": "feature", "montage": "montage", "end": "end"}
ROLE_DEFAULTS = {
    "hook": dict(cut_every=.85, energy=.9),
    "feature": dict(cut_every=1.4, energy=.55),
    "montage": dict(cut_every=.7, energy=.95),
    "end": dict(cut_every=0., energy=0.),
}
MOOD_TRANSITIONS = {
    "hype": ("none", "wipe", "zoom", "push", "none", "dipBlack"),
    "chill": ("cross", "cross", "dipBlack", "cross", "cross", "dipBlack"),
    "epic": ("dipBlack", "zoom", "iris", "cross", "none", "dipBlack"),
    "funny": ("push", "wipeDown", "slide", "zoom", "none", "dipWhite"),
}
LOOK_FILTERS = {"vibrant": "vivid", "cinema": "cinema", "warm": "warm", "night": "cool", "punchy": "punch",
                "faded": "fade", "mono": "mono", "bleach": "bleach", "noir": "noir", "dream": "dream", "original": "orig"}
HIGH_ENERGY_EFFECTS = ("crash", "shake", "pulse", "crash", "panLeft", "crash", "panRight")
MID_ENERGY_EFFECTS = ("panRight", "slow", "panLeft", "none", "panUp", "slow")
SKIP_TAGS = ("Lobby", "Idle / menus")
EFFECT_IDS = {row[0] for row in EFFECTS}
FILTER_BY_ID = {row[0]: row[2] for row in FILTERS}
TEXT_BY_ID = {row["id"]: row for row in TEXTP}
MIN_SHOT = .4
MAX_SHOTS_PER_SECTION = 12
SPREAD_SECONDS = 20.
SLICE_SECONDS = 2.
SLICE_ABOVE = 3.
# Voice-over lines: about 2.6 spoken words a second; an island code is read digit by digit.
WORDS_PER_SECOND = 2.6
SECONDS_PER_DIGIT = .32
MAX_LINES = 200
MAX_LINE_TEXT = 400


def number(value, default, low, high):
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(v):
        return default
    return clamp(v, low, high)


def structure(target, kind="gameplay"):
    """Section skeleton for a target length; lengths are tenths of a second summing to the target."""
    rows = STRUCTURES.get(kind) or STRUCTURES["gameplay"]
    total = round(float(target), 1)
    lengths = [round(total * share, 1) for _, _, share in rows]
    m = next(i for i, row in enumerate(rows) if row[0] == "montage")
    lengths[m] = round(total - sum(lengths) + lengths[m], 1)  # the montage absorbs rounding
    return [dict(id=ident, name=name, length=max(.5, length)) for (ident, name, _), length in zip(rows, lengths)]


def flagged(m, a, b):
    """Whether a stretch of a recording touches a scene marked as not allowed."""
    return any(sc.get("flag") and float(sc.get("start", 0)) < b and float(sc.get("end", 0)) > a for sc in m.get("scenes") or [])


def candidates(state, media_ids=None, slice_seconds=SLICE_SECONDS):
    """Usable shots from the scene rows of analysed video media; GA-flagged and lobby/idle rows are skipped."""
    rows = []
    skipped = dict(flagged=0, idle=0, unanalysed=[])
    wanted = set(media_ids or [])
    for m in state.get("media", []):
        if m.get("kind") != "video" or (wanted and m["id"] not in wanted):
            continue
        scenes = m.get("scenes")
        if not scenes:
            skipped["unanalysed"].append(m["id"])
            continue
        duration = float(m.get("duration") or 0)
        for sc in scenes:
            try:
                a = float(sc["start"]); b = float(sc["end"])
            except (KeyError, TypeError, ValueError):
                continue
            if duration:
                a = clamp(a, 0, duration); b = clamp(b, 0, duration)
            if b - a < MIN_SHOT:
                continue
            if sc.get("flag"):
                skipped["flagged"] += 1; continue
            if sc.get("tag") in SKIP_TAGS:
                skipped["idle"] += 1; continue
            score = sc.get("score", 50)
            score = float(score) / 100 if isinstance(score, (int, float)) and score > 1 else float(score or 0)
            tag = sc.get("tag") or "Scene"
            # Gameplay recordings rarely have hard cuts: a long scene is offered as 3 s slices
            # so a trailer can draw several moments from it instead of one.
            if b - a > slice_seconds * SLICE_ABOVE / SLICE_SECONDS:
                count = int(math.ceil((b - a) / slice_seconds))
                step = (b - a) / count
                for i in range(count):
                    rows.append(dict(media_id=m["id"], start=round(a + i * step, 3), end=round(a + (i + 1) * step, 3),
                                     score=clamp(score, 0, 1), tag=tag))
            else:
                rows.append(dict(media_id=m["id"], start=a, end=b, score=clamp(score, 0, 1), tag=tag))
    rows.sort(key=lambda r: (r["media_id"], r["start"]))
    return rows, skipped


def shot_window(row, length):
    span = row["end"] - row["start"]
    take = min(length, span)
    mid = (row["start"] + row["end"]) / 2
    a = clamp(mid - take / 2, row["start"], row["end"] - take)
    return round(a, 3), round(a + take, 3)


def pick_shots(rows, section, used, rng, last_media=None):
    """Greedy pick: closest energy first, penalising shots near ones already used and the same source twice in a row."""
    length = float(section["length"]); cadence = float(section.get("cut_every") or 0)
    if length <= 0 or cadence <= 0 or not rows:
        return []
    count = int(clamp(round(length / cadence), 1, MAX_SHOTS_PER_SECTION))
    each = length / count
    energy = float(section.get("energy", .5))
    picks = []
    for _ in range(count):
        best = None; best_cost = None
        for row in rows:
            key = (row["media_id"], round(row["start"], 2))
            if key in used:
                continue
            cost = abs(row["score"] - energy)
            for u_media, u_start in used:
                if u_media == row["media_id"] and abs(u_start - row["start"]) < SPREAD_SECONDS:
                    cost += .35
            if last_media == row["media_id"]:
                cost += .08
            cost += rng.random() * .05
            if best_cost is None or cost < best_cost:
                best, best_cost = row, cost
        if best is None:
            break
        picks.append(best)
        used.add((best["media_id"], round(best["start"], 2)))
        last_media = best["media_id"]
    # Fewer moments than cuts: each picked shot stays on screen longer so the section keeps its length.
    each = length / max(1, len(picks))
    result = []
    for row in picks:
        a, b = shot_window(row, each)
        result.append(dict(media_id=row["media_id"], **{"in": a, "out": b}, use=True, score=round(row["score"], 3), tag=row["tag"]))
    return result


def default_text(section, brief):
    role = ROLES.get(section["id"], "feature")
    title = (brief.get("title") or "").strip()
    if role == "hook":
        return title
    if role == "end":
        return (brief.get("island_code") or "").strip()
    if role == "montage":
        return ""
    return section["name"].upper()


VERTICAL = {"tiktok", "shorts", "youtube shorts", "reels", "instagram reels"}


def normalize_brief(brief):
    from ..transact.recipes import ONE_TAKE, RECIPES, SHORT_TRAILER
    brief = dict(brief or {})
    recipe = brief.get("recipe") if brief.get("recipe") in RECIPES else None
    if recipe == ONE_TAKE:
        brief["video_type"] = "gameplay_video"
    style = dict(brief.get("style") or {})
    # Only a trailer gets the vivid look unasked.
    look = "original" if recipe and recipe != SHORT_TRAILER else "vibrant"
    features = brief.get("features") if isinstance(brief.get("features"), list) else []
    models = brief.get("models") if isinstance(brief.get("models"), dict) else {}
    out = dict(
        video_type="gameplay_video" if brief.get("video_type") == "gameplay_video" else "trailer",
        voice_media_id=brief.get("voice_media_id") or None,
        ai_voiceover=brief.get("ai_voiceover") is True,
        voice=str(brief.get("voice") or "")[:200],
        features=[str(f).strip()[:80] for f in features if isinstance(f, str) and f.strip()][:6],
        models={k: str(models.get(k) or "")[:200] for k in ("plan", "script", "images")},
        gameplay_media_id=brief.get("gameplay_media_id") or None,
        gameplay_start=brief.get("gameplay_start"),
        title=str(brief.get("title") or "")[:80],
        idea=str(brief.get("idea") or "")[:600],
        island_code=str(brief.get("island_code") or "")[:20],
        style=dict(type=style.get("type") if style.get("type") in STRUCTURES else "gameplay",
                   mood=style.get("mood") if style.get("mood") in MOOD_TRANSITIONS else "hype",
                   look=style.get("look") if style.get("look") in LOOK_FILTERS else look),
        logo_media_id=brief.get("logo_media_id") or None,
        music_media_id=brief.get("music_media_id") or None,
    )
    # Fields of recipes and longer videos, kept only when they are used.
    if recipe:
        out["recipe"] = recipe
    if isinstance(brief.get("chapters"), list) and brief["chapters"]:
        out["chapters"] = [c for c in brief["chapters"] if isinstance(c, (str, dict))][:40]
    for key, limit in (("audience", 200), ("goal", 200), ("language", 40), ("platform", 60)):
        if brief.get(key):
            out[key] = str(brief[key])[:limit]
    aspect = brief.get("aspect") if brief.get("aspect") in ASPECTS else (RECIPES.get(recipe) or {}).get("aspect")
    if not aspect and out.get("platform", "").strip().lower() in VERTICAL:
        aspect = "9:16"
    if aspect:
        out["aspect"] = aspect
    return out


def spoken_seconds(text):
    """About how long a voice takes to say ``text``."""
    text = str(text or "")
    words = len(re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?", text))
    digits = sum(ch.isdigit() for ch in text)
    return words / WORDS_PER_SECOND + digits * SECONDS_PER_DIGIT + .3


# A shortened line never ends on one of these ("Grab golden eggs and.").
DANGLING = {"a", "an", "and", "the", "or", "but", "of", "to", "with", "across", "into", "onto", "on", "in",
            "at", "for", "from", "over", "through", "your", "our", "its", "their", "my", "by", "as"}


def fit_words(text, seconds):
    """Shorten a line to what can be said in ``seconds`` (whole words, never below three, never
    ending on a word like "and" or "the")."""
    text = " ".join(str(text or "").split())
    if spoken_seconds(text) <= seconds:
        return text
    words = text.split(" ")
    while len(words) > 3 and spoken_seconds(" ".join(words)) > seconds:
        words.pop()
    while len(words) > 2 and words[-1].strip(",;:-").lower() in DANGLING:
        words.pop()
    return " ".join(words).rstrip(",;:-") + ("" if words[-1][-1:] in ".!?" else ".")


def brief_points(brief):
    """Short selling points from the brief: its features, else the clauses of its idea."""
    if brief.get("features"):
        return list(brief["features"])
    idea = str(brief.get("idea") or "")
    # Clauses: sentences, commas and "and" ("grab golden eggs and claim the crown" is two points).
    parts = re.split(r"[.!?;\n]+|,\s*(?:and\s+)?|\s+-\s+|\s+and\s+", idea)
    return [p.strip(" .!?,") for p in parts if len(p.strip(" .!?,").split()) >= 2]


def sentence(text):
    text = str(text or "").strip()
    if not text:
        return ""
    text = text[0].upper() + text[1:]
    return text if text[-1] in ".!?" else text + "."


def section_starts(sections):
    starts, t = {}, 0.
    for s in sections:
        starts[s["id"]] = t
        t += float(s.get("length") or 0)
    return starts, t


def default_voiceover(sections, brief):
    """Built-in voice-over: the title over the hook, one selling point per feature, the montage left
    to the action, and the title and island code over the end card. Times are seconds from the start."""
    title = (brief.get("title") or "").strip()
    code = (brief.get("island_code") or "").strip()
    points = brief_points(brief)
    starts, total = section_starts(sections)
    lines, used = [], 0
    for s in sections:
        role, length, start = s.get("role") or ROLES.get(s["id"], "feature"), float(s.get("length") or 0), starts[s["id"]]
        text, at, whole = "", start + .25, False
        if role == "hook":
            if title:
                # A name is never cut short: a hook too short for "Welcome to ..." says the title alone.
                text, whole = "Welcome to " + title + ".", True
                if spoken_seconds(text) > max(1.2, length - .45):
                    text = sentence(title)
            elif points:
                text, used = sentence(points[0]), 1
            at = start + .3
        elif role == "feature" and used < len(points):
            text, used = sentence(points[used]), used + 1
        elif role == "end":
            full = ("Play " + title + " now. " if title else "") + ("Island code " + code + "." if code else "")
            text = full.strip() or ("Play now." if not title else "")
            if code and spoken_seconds(text) > length + 1.5:
                text = "Island code " + code + "."
            # The end line may begin a little before the end card so the code is said in full.
            at = clamp(total - spoken_seconds(text) - .3, max(0., start - 2.), start + .2)
        if not text:
            continue
        if role != "end" and not whole:
            text = fit_words(text, max(1.2, length))
        lines.append(dict(id="vo-" + s["id"], section_id=s["id"], text=text, at=round(at, 2), voice=brief.get("voice") or ""))
    return lines


def repair_voiceover(rows, sections, brief):
    """Validate voice-over lines from a draft, an LLM or a person: text, a start inside the video,
    the section it belongs to, a voice, and the media row of audio already spoken for it."""
    starts, total = section_starts(sections)
    order = [s["id"] for s in sections]
    out, ids = [], set()
    for index, d in enumerate(rows[:MAX_LINES]):
        if not isinstance(d, dict):
            continue
        text = " ".join(str(d.get("text") or "").split())[:MAX_LINE_TEXT]
        if not text:
            continue
        sid = str(d.get("section_id") or "")
        at = number(d.get("at"), None, 0., max(0., total - .3))
        if at is None:
            if sid not in starts:
                continue
            at = starts[sid] + .25
        if sid not in starts:
            sid = next((i for i in reversed(order) if starts[i] <= at + 1e-6), order[0] if order else "")
        ident = str(d.get("id") or "vo-" + (sid or str(index)))[:40]
        while ident in ids:
            ident = ident[:36] + "-" + str(index)
        ids.add(ident)
        line = dict(id=ident, section_id=sid, text=text, at=round(at, 2), voice=str(d.get("voice") or brief.get("voice") or "")[:200])
        if isinstance(d.get("media_id"), str) and d["media_id"]:
            line["media_id"] = d["media_id"][:48]
        out.append(line)
    out.sort(key=lambda r: r["at"])
    return out


def gameplay_plan(state, brief, target, media_ids, draft):
    """A Discover gameplay video: one unedited take of real gameplay, opening at the start of the
    capture (the lobby) unless a start is chosen. No cuts, text, music or transitions."""
    media = [m for m in state.get("media", []) if m.get("kind") == "video" and (not media_ids or m["id"] in media_ids)]
    by_id = {m["id"]: m for m in media}
    d = (draft or {}).get("take") if isinstance(draft, dict) else None
    d = d if isinstance(d, dict) else {}
    chosen = by_id.get(d.get("media_id")) or by_id.get(brief.get("gameplay_media_id"))
    if chosen is None and media:
        chosen = max(media, key=lambda m: float(m.get("duration") or 0))
    take = None
    if chosen is not None:
        duration = float(chosen.get("duration") or 0)
        start = number(d.get("in", brief.get("gameplay_start")), 0., 0., max(0., duration - 1)) if duration else 0.
        length = number(target, 30., 5., 600.)
        take = dict(media_id=chosen["id"], **{"in": round(start, 3), "out": round(min(duration, start + length), 3) if duration else round(start + length, 3)},
                    use=True, tag="Gameplay take")
    shots = [take] if take else []
    section = dict(id="take", name="Gameplay take", role="take", length=round((take["out"] - take["in"]) if take else 0, 1),
                   cut_every=0., energy=0., transition="none", text="", shots=shots)
    return dict(version=1, brief=brief, target=section["length"], seed=0, kind="gameplay_video",
                planner=str((draft or {}).get("planner") or "built-in")[:60] if isinstance(draft, dict) else "built-in",
                sections=[section], skipped=dict(flagged=0, idle=0), unanalysed=[], candidates=len(media))


def plan(state, brief=None, target=24., seed=0, media_ids=None, draft=None):
    """Make a plan (or repair ``draft``) for the sequence state. Never raises on bad draft data."""
    brief = normalize_brief(brief)
    if brief["video_type"] == "gameplay_video":
        return gameplay_plan(state, brief, target, media_ids, draft)
    from ..transact import longform
    if longform.wanted(brief, target, draft):
        return longform.plan(state, brief, target, seed, media_ids, draft)
    target = number(target, 24., 5., 90.)
    rng = random.Random(int(seed or 0))
    rows, skipped = candidates(state, media_ids)
    kind = brief["style"]["type"]
    sections = structure(target, kind)
    moods = MOOD_TRANSITIONS[brief["style"]["mood"]]
    media_by_id = {m["id"]: m for m in state.get("media", [])}
    row_index = {}
    for row in rows:
        row_index.setdefault(row["media_id"], []).append(row)
    draft_sections = {}
    if isinstance(draft, dict):
        for d in draft.get("sections") or []:
            if isinstance(d, dict) and d.get("id"):
                draft_sections[str(d["id"])] = d
    used = set(); result = []; last_media = None
    for index, section in enumerate(sections):
        role = ROLES.get(section["id"], "feature")
        defaults = ROLE_DEFAULTS[role]
        d = draft_sections.get(section["id"], {})
        row = dict(
            id=section["id"], name=str(d.get("name") or section["name"])[:40], role=role,
            length=number(d.get("length"), section["length"], .5, 60.),
            cut_every=number(d.get("cut_every"), defaults["cut_every"], 0., 20.) if role != "end" else 0.,
            energy=number(d.get("energy"), defaults["energy"], 0., 1.),
            transition=d.get("transition") if d.get("transition") in TRANSITIONS else moods[min(index, len(moods) - 1)],
            text="" if kind == CLEAN else str(d.get("text") if d.get("text") is not None else default_text(section, brief))[:120],
            shots=[],
        )
        if role != "end":
            kept = []
            for s in (d.get("shots") or []) if isinstance(d.get("shots"), list) else []:
                if not isinstance(s, dict) or s.get("media_id") not in media_by_id:
                    continue
                m = media_by_id[s["media_id"]]
                duration = float(m.get("duration") or 0)
                a = number(s.get("in"), None, 0., duration or 1e9); b = number(s.get("out"), None, 0., duration or 1e9)
                if a is None or b is None or b - a < MIN_SHOT:
                    continue
                # A shot inside a flagged or skipped scene is dropped even when the draft asks for it.
                scene = next((r for r in row_index.get(m["id"], []) if r["start"] <= a and b <= r["end"] + 1e-6), None)
                if flagged(m, a, b):
                    continue
                kept.append(dict(media_id=m["id"], **{"in": round(a, 3), "out": round(b, 3)}, use=bool(s.get("use", True)),
                                 score=round(scene["score"], 3) if scene else None, tag=(scene or {}).get("tag") or "Scene"))
                used.add((m["id"], round(scene["start"], 2) if scene else round(a, 2)))
            row["shots"] = kept
            if not any(s["use"] for s in kept):
                row["shots"] = kept + pick_shots(rows, row, used, rng, last_media)
            if row["shots"]:
                last_media = row["shots"][-1]["media_id"]
        if role == "hook" and d.get("opening") in longform.OPENINGS:
            row["opening"] = d["opening"]
        result.append(row)
    total = sum(float(s["length"]) for s in result)
    doc = dict(version=1, brief=brief, target=round(total, 1), seed=int(seed or 0), kind=kind,
                planner=str((draft or {}).get("planner") or "built-in")[:60] if isinstance(draft, dict) else "built-in",
                sections=result, skipped=dict(flagged=skipped["flagged"], idle=skipped["idle"]),
                unanalysed=skipped["unanalysed"], candidates=len(rows))
    footage = longform.Footage(rows)
    for section in result:
        for s in section["shots"]:
            footage.take(s["media_id"], s["in"], s["out"])
    doc["openings"] = longform.openings(footage, result[0], rng, max(MIN_SHOT, result[0]["cut_every"]))
    if brief["ai_voiceover"]:
        # Lines from the draft (an LLM's, a person's edits) are kept, an empty list included;
        # without any the built-in writer speaks the title, the selling points and the island code.
        given = draft.get("voiceover") if isinstance(draft, dict) else None
        doc["voiceover"] = repair_voiceover(given, result, brief) if isinstance(given, list) else default_voiceover(result, brief)
        if isinstance(draft, dict) and draft.get("voiceover_writer"):
            doc["voiceover_writer"] = str(draft["voiceover_writer"])[:60]
    return doc


def text_clip(preset_id, text, start, length, make_id, ty=None, size=None):
    q = deepcopy(TEXT_BY_ID.get(preset_id) or TEXTP[0])
    c = deepcopy(CLIP0)
    c.update({"id": make_id(), "mediaId": None, "kind": "text", "text": text, "font": q.get("font") or "Geist",
              "weight": q.get("weight") or 800, "size": size or q.get("size") or 56, "color": q.get("color") or TEXTP[0]["color"],
              "outline": q.get("outline") or 0, "outlineColor": q.get("outlineColor") or TEXTP[6]["color"],
              "bg": q.get("bg"), "align": q.get("align") or "center", "ty": q.get("ty", .5) if ty is None else ty,
              "glow": bool(q.get("glow")), "start": round(start, 3), "in": 0, "out": round(length, 3), "track": None,
              "fadeIn": min(.3, length / 3), "fadeOut": min(.3, length / 3)})
    return c


def apply(state, plan_doc, make_id=uid):
    """Lay the plan on the sequence state: shots on the main track, text on an overlay lane,
    music on a bottom lane, end card last. Replaces the sequence's clips."""
    state = deepcopy(state)
    brief = normalize_brief(plan_doc.get("brief"))
    if plan_doc.get("kind") == "gameplay_video" or brief["video_type"] == "gameplay_video":
        lanes = [l for l in state.get("lanes", []) if l.get("main")] or [dict(id="V1", main=True, hide=False, mute=False, lock=False)]
        main = main_id(dict(lanes=lanes))
        media_by_id = {m["id"]: m for m in state.get("media", [])}
        clips = []
        for section in plan_doc.get("sections") or []:
            for s in section.get("shots") or []:
                m = media_by_id.get(s.get("media_id"))
                if not m or not s.get("use", True):
                    continue
                duration = float(m.get("duration") or 0)
                a = number(s.get("in"), 0., 0., duration or 1e9); b = number(s.get("out"), a + 30, 0., duration or 1e9)
                if b - a < MIN_SHOT:
                    continue
                c = deepcopy(CLIP0)
                c.update({"id": make_id(), "mediaId": m["id"], "track": main, "start": 0, "in": round(a, 3), "out": round(b, 3)})
                clips.append(c)
                break
            if clips:
                break
        state.update(lanes=lanes, clips=clips, inPt=None, outPt=None, vMode="gameplay",
                     target=round(sum((c["out"] - c["in"]) for c in clips), 1) or state.get("target", 30))
        return state
    story = bool(plan_doc.get("story"))
    lively = not story or brief.get("recipe") in (None, "island_trailer", "montage", "vertical_short")
    look = FILTER_BY_ID.get(LOOK_FILTERS.get(brief["style"]["look"], "orig"), FILTER_BY_ID["orig"])
    media_by_id = {m["id"]: m for m in state.get("media", [])}
    lanes = [l for l in state.get("lanes", []) if l.get("main")] or [dict(id="V1", main=True, hide=False, mute=False, lock=False)]
    main = main_id(dict(lanes=lanes))
    overlay = new_lane(make_id); overlay["id"] = make_id()
    clips = []
    t = 0.
    shot_count = 0
    clean = brief["style"]["type"] == CLEAN
    sections = plan_doc.get("sections") or []
    for index, section in enumerate(sections):
        role = section.get("role") or ROLES.get(section.get("id"), "feature")
        if clean and role == "end":
            continue
        length = number(section.get("length"), 3., .5, 10800. if story else 60.)
        transition = section.get("transition") if section.get("transition") in TRANSITIONS else "none"
        energy = number(section.get("energy"), .5, 0., 1.)
        section_start = t
        if role == "end":
            title = brief["title"] or ("Play now" if lively else "Thanks for watching")
            code = (brief["island_code"] or "").strip()
            logo = media_by_id.get(brief.get("logo_media_id"))
            if logo and logo.get("kind") == "image":
                c = deepcopy(CLIP0)
                c.update({"id": make_id(), "mediaId": logo["id"], "track": main, "start": round(t, 3), "in": 0, "out": round(length, 3),
                          "scale": .55, "y": -14, "fit": "contain", "trans": transition, "transDur": .5, "fadeOut": .4})
                clips.append(c)
                clips.append(text_clip("code" if code else "sub", code or title, t + .2, length - .2, make_id, ty=.82))
            else:
                clips.append(text_clip("title", title, t + .1, length - .1, make_id, ty=.42, size=88))
                clips[-1].update(transOut="dipBlack", transOutDur=min(.8, length / 3))
                if code:
                    clips.append(text_clip("code", code, t + .4, length - .4, make_id, ty=.68))
            t += length
            continue
        shots = [s for s in section.get("shots") or [] if s.get("use", True) and s.get("media_id") in media_by_id]
        if not shots:
            t += 0
            continue
        each = length / len(shots)
        for i, s in enumerate(shots):
            m = media_by_id[s["media_id"]]
            duration = float(m.get("duration") or 0)
            a = number(s.get("in"), 0., 0., duration or 1e9); b = number(s.get("out"), a + each, 0., duration or 1e9)
            if b - a < MIN_SHOT - 1e-6:
                b = min(duration or (a + each), a + max(MIN_SHOT, each))
            # Every shot on screen for the planned slice; faster source when the shot is longer than its slice.
            # Longer videos and recipes keep every shot at its own speed.
            speed = 1. if story else clamp((b - a) / each, .5, 4.) if each > 0 else 1.
            c = deepcopy(CLIP0)
            c.update({"id": make_id(), "mediaId": m["id"], "track": main, "start": round(t, 3), "in": round(a, 3), "out": round(b, 3),
                      "speed": round(speed, 3), "trans": transition if i == 0 else "none", "transDur": .35 if i == 0 else .5})
            c.update(look)
            if story and (not lively or i):
                pass  # one accent at the start of a part at most: a long video full of zooms is tiring
            elif energy >= .85:
                c["effect"] = HIGH_ENERGY_EFFECTS[shot_count % len(HIGH_ENERGY_EFFECTS)]
            elif energy >= .5:
                c["effect"] = MID_ENERGY_EFFECTS[shot_count % len(MID_ENERGY_EFFECTS)]
            if c["effect"] not in EFFECT_IDS:
                c["effect"] = "none"
            if index == 0 and i == 0 and transition == "none":
                c["trans"] = "dipBlack"; c["transDur"] = .4
            clips.append(c)
            t += (b - a) / speed
            shot_count += 1
        text = (section.get("text") or "").strip()
        if text and not clean:
            preset = "title" if role == "hook" else "lower"
            visible = min(length, 2.6 if role == "hook" else 2.2)
            tc = text_clip(preset, text, section_start + .15, visible, make_id)
            tc["track"] = overlay["id"]
            clips.append(tc)
    total = t
    # Voice-over: one whole recording (brief.voice_media_id) and/or the plan's spoken lines, each at
    # its time, on the voice-over track right under the main track. A line never talks over the one
    # before it and never runs past the end of the video.
    voice = media_by_id.get(brief.get("voice_media_id"))
    spoken = []
    if voice and voice.get("kind") == "audio" and total > 0:
        spoken.append((.3, voice, float(voice.get("duration") or total)))
    for line in plan_doc.get("voiceover") or []:
        m = media_by_id.get(line.get("media_id")) if isinstance(line, dict) else None
        if m and m.get("kind") == "audio" and m.get("duration"):
            spoken.append((number(line.get("at"), 0., 0., max(0., total)), m, float(m["duration"])))
    voice_on = False
    if spoken:
        vlane = new_lane(make_id)
        vlane["vo"] = True
        cursor = 0.
        for at, m, duration in sorted(spoken, key=lambda row: row[0]):
            start = max(at, cursor)
            length = min(duration, total - start)
            if length < .3:
                continue
            c = deepcopy(CLIP0)
            c.update({"id": make_id(), "mediaId": m["id"], "track": vlane["id"], "start": round(start, 3), "in": 0,
                      "out": round(length, 3), "volume": 1, "fadeOut": .2 if length < duration - 1e-3 else 0})
            clips.append(c)
            cursor = start + length + .1
            voice_on = True
        if voice_on:
            lanes = lanes + [vlane]
    music = media_by_id.get(brief.get("music_media_id"))
    if music and music.get("kind") == "audio" and total > 0:
        lane = new_lane(make_id)
        duration = float(music.get("duration") or total)
        # A long video starts the track again when it ends; a trailer plays it once.
        at = 0.
        while at < total - (.5 if at else 0):
            c = deepcopy(CLIP0)
            c.update({"id": make_id(), "mediaId": music["id"], "track": lane["id"], "start": round(at, 3) if at else 0, "in": 0, "out": round(min(duration, total - at), 3),
                      "volume": .35 if voice_on else .9, "fadeIn": .4, "fadeOut": min(1.5, total / 4)})
            clips.append(c)
            at += duration
            if not story or duration < 1:
                break
        lanes = lanes + [lane]
    for c in clips:
        if c.get("kind") == "text" and not c.get("track"):
            c["track"] = overlay["id"]
        m = media_by_id.get(c.get("mediaId"))
        if m and m.get("kind") in ("video", "audio") and m.get("duration"):
            # Rounding a window to milliseconds must never end past the file (5.7829 s -> 5.783).
            c["out"] = min(float(c["out"]), float(m["duration"]))
            c["in"] = min(float(c["in"]), max(0., c["out"] - .001))
    if any(c["track"] == overlay["id"] for c in clips):
        lanes = [overlay] + lanes
    state["lanes"] = lanes
    state["clips"] = clips
    state["inPt"] = None; state["outPt"] = None
    if brief.get("aspect"):
        state["aspect"] = brief["aspect"]
    if story and plan_doc.get("chapters"):
        state["markers"] = [c["at"] for c in plan_doc["chapters"]]
    state["vMode"] = "trailer"
    state["target"] = round(total, 1) or state.get("target", 24)
    return state
