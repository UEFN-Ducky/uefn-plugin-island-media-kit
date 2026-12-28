"""What an agent plans with: the project's brief, the recipes, the openings and the check of its own cut."""
from copy import deepcopy

from ..edit import timeline as tl
from ..edit.presets import ASPECTS
from . import longform, review
from .recipes import RECIPES, describe

TEXT_FIELDS = {"goal": 400, "audience": 200, "language": 40, "platform": 60, "style": 200, "delivery": 200, "brand_kit": 120, "notes": 1000}
LIST_FIELDS = {"avoid": 200, "sources": 80}


def clean_brief(values, old=None):
    """The project brief with ``values`` changed. An empty value removes the field; an unknown one is an error."""
    if not isinstance(values, dict):
        raise ValueError("brief must be an object")
    unknown = set(values) - set(TEXT_FIELDS) - set(LIST_FIELDS) - {"duration", "budget", "recipe", "aspect", "chapters"}
    if unknown:
        raise ValueError("The brief has no field called " + ", ".join(sorted(unknown)))
    out = dict(old or {})
    for key, value in values.items():
        if value in (None, "", [], 0) or value is False:
            out.pop(key, None)
        elif key in TEXT_FIELDS:
            out[key] = " ".join(str(value).split())[:TEXT_FIELDS[key]]
        elif key in LIST_FIELDS:
            if not isinstance(value, list):
                raise ValueError(key + " must be a list")
            out[key] = [" ".join(str(v).split())[:LIST_FIELDS[key]] for v in value if str(v or "").strip()][:100]
        elif key == "recipe":
            if value not in RECIPES:
                raise ValueError("Unknown recipe. Recipes: " + ", ".join(RECIPES))
            out[key] = value
        elif key == "aspect":
            if value not in ASPECTS:
                raise ValueError("Unknown aspect. Use " + ", ".join(ASPECTS))
            out[key] = value
        elif key == "chapters":
            rows = longform.chapter_rows(dict(chapters=value if isinstance(value, list) else []))
            if not rows:
                raise ValueError("chapters must be a list of names or {title, length}")
            out[key] = rows
        else:
            value = tl.number(value, key)
            if value < 0 or key == "duration" and not 5 <= value <= longform.MAX_SECONDS:
                raise ValueError("duration must be 5 to 10800 seconds" if key == "duration" else "budget must be zero or more")
            out[key] = value
    return out


def brief_key(project_id):
    return "brief." + project_id


def build(api, core):
    def fail(exc):
        return dict(ok=False, code="invalid_brief" if isinstance(exc, ValueError) else "failed", error=str(exc))

    def project(project_id):
        pid = core.safe_id(project_id)
        doc = core.get_project(pid)
        if not doc:
            raise ValueError("Project unavailable")
        return pid, doc

    def sequence(doc, sequence_id):
        v = deepcopy(doc.get("video") or {})
        if not v.get("seqs"):
            v = tl.normalize_video(v)
        rows = tl.sequence_list(v)
        q = next((r for r in rows if r["id"] == (sequence_id or v.get("seqCur"))), None)
        if q is None:
            raise ValueError("Unknown sequence")
        return tl.load_sequence(v, rows, q)

    def imk_brief_get(project_id="", sequence_id=""):
        """Read the project brief together with what a plan depends on: revision, current video, its length,
        aspect, locked tracks and the footage with its analysed moments. Read it before you plan."""
        try:
            pid, doc = project(project_id)
            v = sequence(doc, sequence_id)
            footage = [dict(media_id=m["id"], name=m.get("name", ""), kind=m.get("kind", ""), duration=m.get("duration"), moments=len(m.get("scenes") or []))
                       for m in v.get("media", [])]
            brief = core.data.get(brief_key(pid)) or {}
            allowed = set(brief.get("sources") or [])
            return dict(ok=True, item=brief, revision=doc.get("revision"), sequence_id=v.get("seqCur"), duration=round(tl.duration(v), 3),
                        aspect=v.get("aspect") or "16:9", locked_tracks=[l["id"] for l in v["lanes"] if l.get("lock")],
                        footage=[f for f in footage if not allowed or f["media_id"] in allowed])
        except (ValueError, KeyError, TypeError, PermissionError) as exc:
            return fail(exc)

    def imk_brief_set(project_id="", brief=None, replace=False):
        """Keep the project's brief: goal, audience, language, platform, style, delivery, brand_kit, notes, duration (seconds),
        budget, aspect, recipe, chapters (names or {title, length}), sources (the only media_ids to use) and avoid
        (edits that are not allowed). Given fields change, an empty value removes one, replace=true starts over."""
        try:
            pid, doc = project(project_id)
            if api.data.scope().get("readOnly"):
                raise PermissionError("This project can only be read")
            item = clean_brief(brief or {}, None if replace else core.data.get(brief_key(pid)))
            known = {m["id"] for m in (doc.get("video") or {}).get("media", [])}
            missing = [s for s in item.get("sources") or [] if s not in known]
            if missing:
                raise ValueError("Not in this project: " + ", ".join(missing[:5]))
            core.data.put(brief_key(pid), item)
            return dict(ok=True, item=item)
        except (ValueError, KeyError, TypeError, PermissionError) as exc:
            return fail(exc)

    def imk_recipe_list(recipe=""):
        """The 15 recipes (kinds of video): usual length, aspect, parts and what to check at the end. Give a recipe id for one.
        Use one with imk_trailer_plan(brief={recipe, chapters, ...}, target=<seconds, up to 10800>)."""
        if recipe and recipe not in RECIPES:
            return dict(ok=False, code="not_found", error="Unknown recipe. Recipes: " + ", ".join(RECIPES))
        return dict(ok=True, items=[describe(r) for r in ([recipe] if recipe else RECIPES)])

    def imk_plan_opening(plan=None, opening=""):
        """Put another of a plan's three openings (action, reveal, payoff) in its hook and leave the rest of the edit
        as it is. Returns the changed plan for imk_trailer_build; nothing is placed."""
        try:
            if not isinstance(plan, dict):
                raise ValueError("plan must be the plan imk_trailer_plan returned")
            return dict(ok=True, item=longform.use_opening(plan, opening))
        except (ValueError, KeyError, TypeError) as exc:
            return fail(exc)

    def imk_video_check(project_id="", sequence_id="", restart=False):
        """Check a finished cut: gaps, repeated or too short shots, moments that are not allowed, texts that overlap or
        cannot be read, music over the voice, sound after the end, length and chapter marks. Every problem has its time;
        the ones with a fix come as {action, payload} in ``fixes``: make them the commands of one imk_edit_batch, in this order. Check again
        afterwards: a problem gets two tries, then it is listed under ``for_person``. restart=true counts from zero."""
        try:
            pid, doc = project(project_id)
            v = sequence(doc, sequence_id)
            key = "check." + pid + "." + v["seqCur"]
            plan = core.data.get("trailer." + pid + "." + v["seqCur"])
            report, tries = review.review(v, plan, None if restart else core.data.get(key))
            if not api.data.scope().get("readOnly"):
                core.data.put(key, tries)
            return dict(ok=True, item=report, revision=doc.get("revision"), sequence_id=v["seqCur"])
        except (ValueError, KeyError, TypeError, PermissionError) as exc:
            return fail(exc)

    return dict(imk_brief_get=imk_brief_get, imk_brief_set=imk_brief_set, imk_recipe_list=imk_recipe_list,
                imk_plan_opening=imk_plan_opening, imk_video_check=imk_video_check)
