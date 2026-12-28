"""Storyboards: a brief, a script or a long recording as scene cards, and the cards as an editable video.

Nothing here writes for the person or calls a maker: a script is cut where it already pauses, a brief keeps its
own claims, a recording gives its best analysed scenes. A card without a shot becomes a placeholder clip that
an export refuses (gateway/placeholders.py). Records: ``story.<project>.<story>``.
"""
from __future__ import annotations

import copy
import math
import re
import textwrap
import time
import uuid

from ..edit import timeline as tl
from ..edit.presets import ASPECTS, CLIP0, TEXTP
from ..gateway import media_gen
from ..gateway.placeholders import MARK, allow_draft, is_placeholder
from .jobs import find_clip, guard, media_row, swap, yes

WORDS_PER_SECOND = 2.5
SHORTEST, LONGEST, MOST_CARDS = 2., 8., 200
SHEET = ("colors", "wardrobe", "lighting", "objects", "camera", "environment", "scale", "entry", "exit")
BRIEF = ("title", "objective", "audience", "points", "action", "tone", "look")
CJK = r"\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af"


def spoken_seconds(text):
    """About how long the words take to say."""
    signs = len(re.findall("[" + CJK + "]", text))
    words = len(re.findall(r"\w+", re.sub("[" + CJK + "]", " ", text)))
    return words / WORDS_PER_SECOND + signs / 5


def sentences(text):
    parts = re.split(r"(?<=[.!?\u2026])[\"'\u201d)]*\s+|(?<=[\u3002\uff01\uff1f])|\n+", text)
    return [p.strip() for p in parts if p and p.strip()]


def card(purpose="", seconds=0., say="", show="", source=None, **_):
    say, show = str(say or "").strip()[:4000], str(show or "").strip()[:2000]
    seconds = float(seconds or 0) or min(20., max(SHORTEST, spoken_seconds(say) if say else 3.))
    if not math.isfinite(seconds) or not .5 <= seconds <= 600:
        raise ValueError("A scene lasts 0.5 to 600 seconds.")
    return dict(id="s" + uuid.uuid4().hex[:11], purpose=str(purpose or "").strip()[:80], seconds=round(seconds, 2),
                say=say, show=show, source=source, clip_id="")


def from_script(text):
    """Blank lines and headings part scenes; a paragraph longer than a shot is parted between sentences.
    What stands in [brackets] is seen, not said."""
    blocks, heading = [], ""
    for block in re.split(r"\n\s*\n", str(text).replace("\r\n", "\n").strip()):
        lines = block.strip().split("\n")
        found = re.match(r"^\s*(?:#+\s*(.+)|((?:scene|shot|szene|escena|sc\u00e8ne)\s*\d+)\s*[:.\-]?\s*(.*))$", lines[0], re.I)
        if found:
            heading = (found.group(1) or found.group(3) or found.group(2)).strip() if len(lines) > 1 else (found.group(1) or found.group(2)).strip()
            lines = lines[1:] if len(lines) > 1 else [found.group(3) or ""]
        body = "\n".join(lines).strip()
        if not body:
            continue  # a heading alone names the next paragraph
        blocks.append((heading, body))
        heading = ""
    out = []
    for heading, body in blocks:
        show = " ".join(x.strip() for x in re.findall(r"\[([^\]]+)\]", body))
        say = re.sub(r"[ \t]+", " ", re.sub(r"\[[^\]]*\]", " ", body)).strip()
        shots, line = [], ""
        for part in sentences(say):
            joined = (line + " " + part).strip()
            if line and spoken_seconds(joined) > LONGEST or line and len(blocks) == 1 and spoken_seconds(line) >= SHORTEST:
                shots.append(line)
                line = part
            else:
                line = joined
        if line and shots and spoken_seconds(line) < 1:
            shots[-1] += " " + line
        elif line or not shots:
            shots.append(line)
        for index, words in enumerate(shots):
            out.append(card(heading if index == 0 else "", say=words, show=show if index == 0 or len(shots) == 1 else ""))
    return named(out)


def named(cards):
    for index, one in enumerate(cards):
        if not one["purpose"]:
            one["purpose"] = "Hook" if index == 0 else "Ending" if index == len(cards) - 1 else "Scene %d" % (index + 1)
    return cards


def read_brief(value):
    """A brief as an object, or as "Audience: ..." lines; loose lines are its points."""
    if isinstance(value, dict):
        brief = {k: value[k] for k in BRIEF if value.get(k)}
    else:
        brief, names = {}, {"goal": "objective", "aim": "objective", "call to action": "action", "cta": "action", "name": "title"}
        for line in str(value or "").splitlines():
            line = line.strip().lstrip("-*\u2022 ").strip()
            found = re.match(r"^([A-Za-z ]{2,20}):\s*(.+)$", line)
            key = names.get(found.group(1).strip().lower(), found.group(1).strip().lower()) if found else ""
            if key in BRIEF and key != "points":
                brief[key] = found.group(2)
            elif line and key != "points" or found and key == "points":
                brief.setdefault("points", []).append(found.group(2) if key == "points" else line)
    points = brief.get("points") or []
    points = points if isinstance(points, list) else str(points).splitlines()
    brief = {k: str(v).strip()[:500] for k, v in brief.items() if k != "points" and str(v).strip()}
    brief["points"] = [str(p).strip()[:500] for p in points if str(p).strip()][:50]
    return brief


def from_brief(brief, seconds):
    opening = brief.get("title") or brief.get("objective")
    rows = ([("Hook", opening, "")] if opening else []) + [("", p, "") for p in brief["points"]]
    if brief.get("action"):
        rows.append(("Call to action", brief["action"], brief["action"]))
    if not rows:
        raise ValueError("Give the brief a title, an objective or some points.")
    each = min(LONGEST, max(SHORTEST, (seconds or 24.) / len(rows)))
    look = ", ".join(x for x in (brief.get("look"), brief.get("tone")) if x)
    return named([card(purpose, each, say, show + (" (" + look + ")" if look else "")) for purpose, show, say in rows])


def from_recording(row, seconds):
    """The best analysed scenes in their own order; without an analysis, parts spread over the recording."""
    total = float(row.get("duration") or 0)
    if row.get("kind") != "video" or total <= 0:
        raise ValueError("Pick a video of this project.")
    wanted = min(total, seconds or 30.)
    scenes = [s for s in row.get("scenes") or [] if not s.get("flag") and s["end"] - s["start"] >= 1]
    picked, sum_ = [], 0.
    for scene in sorted(scenes, key=lambda s: (-s.get("score", 0), s["start"])):
        length = min(6., scene["end"] - scene["start"], max(1., wanted - sum_))
        picked.append((scene["start"] + (scene["end"] - scene["start"] - length) / 2, length, scene.get("tag") or ""))
        sum_ += length
        if sum_ >= wanted - .01 or len(picked) == MOST_CARDS:
            break
    if not picked:
        count = min(MOST_CARDS, max(1, math.ceil(wanted / 4)))
        length = wanted / count
        picked = [((i + .5) * total / count - length / 2, length, "") for i in range(count)]
    return named([card("", length, "", tag, dict(media_id=row["id"], start=round(max(0., start), 3))) for start, length, tag in sorted(picked)])


def sheet_text(sheet):
    return "; ".join(k + ": " + sheet[k] for k in SHEET if sheet.get(k))


def rules(data, pid, clip_id):
    """What the storyboard a clip belongs to says about making its shot again."""
    if not clip_id:
        return {}
    for story in data.items("story." + pid + ".").values():
        if isinstance(story, dict) and any(c.get("clip_id") == clip_id for c in story.get("cards") or []):
            return dict(keep=sheet_text(story.get("sheet") or {}), allow_paid=story.get("allow_paid") is not False)
    return {}


def build(api, core, made):
    data = api.data

    def key(pid, story_id):
        return "story." + pid + "." + core.safe_id(story_id)

    def project(project_id):
        doc = core.get_project(core.safe_id(project_id))
        if not doc:
            raise ValueError("Choose an existing project first.")
        return doc

    def load(pid, story_id):
        story = data.get(key(pid, story_id))
        if not isinstance(story, dict):
            raise ValueError("That storyboard is not in this project.")
        return copy.deepcopy(story)

    def save(story):
        story["updated"] = int(time.time())
        data.put(key(story["project_id"], story["id"]), copy.deepcopy(story))
        core.emit("imk_storyboard_changed", dict(project_id=story["project_id"], story_id=story["id"]))
        return story

    def writable():
        if data.scope().get("readOnly"):
            raise PermissionError("Plugin data scope is read-only.")

    def source_of(video, value, seconds):
        """A checked {media_id, start} and how long the scene can be with it."""
        if not value:
            return None, seconds
        if not isinstance(value, dict):
            raise ValueError("source is {media_id, start}.")
        row = media_row(video, str(value.get("media_id") or ""))
        if row is None or row.get("kind") not in ("video", "image"):
            raise ValueError("source needs a video or picture of this project.")
        start = float(value.get("start") or 0)
        if row["kind"] == "video":
            left = float(row.get("duration") or 0) - start
            if start < 0 or left < .5:
                raise ValueError("That start lies outside the recording.")
            seconds = min(seconds, left)
        else:
            start = 0.
        return dict(media_id=row["id"], start=round(start, 3)), round(seconds, 2)

    def suggestions(video, one):
        """Own media whose name or scene labels share a word with the card."""
        words = {w for w in re.findall(r"\w{4,}", (one["show"] + " " + one["say"] + " " + one["purpose"]).lower())}
        out = []
        for row in video.get("media") or []:
            if row.get("kind") in ("video", "image"):
                have = set(re.findall(r"\w{4,}", (str(row.get("name", "")) + " " + " ".join(str(s.get("tag", "")) for s in row.get("scenes") or [])).lower()))
                shared = words & have
                if shared:
                    out.append((-len(shared), row["name"], dict(media_id=row["id"], name=row["name"], words=sorted(shared))))
        return [row for _, _, row in sorted(out, key=lambda x: x[:2])[:3]]

    def view(pid, story):
        video = project(pid)["video"]
        out = {k: copy.deepcopy(story.get(k)) for k in ("id", "name", "made_from", "aspect", "wanted", "sheet", "allow_paid", "sequence_id", "created", "brief", "brief_lacks")}
        cards = []
        for index, one in enumerate(story["cards"]):
            shown = dict(copy.deepcopy(one), number=index + 1, state="missing", media=None, start=None, take="", cost="", rights=None, takes=0, making=0)
            clip = None
            if one["clip_id"]:
                try:
                    _, clip = find_clip(video, one["clip_id"])
                except ValueError:
                    shown["state"] = "removed"  # deleted from the video by hand
            media_id = (clip.get("mediaId") if clip else None) or (one["source"] or {}).get("media_id") if clip or not one["clip_id"] else None
            row = media_row(video, media_id) if media_id and not (clip and is_placeholder(clip)) else None
            if clip:
                shown.update(start=round(clip["start"], 3), seconds=round(tl.length(clip), 2))
                takes = made["imk_generate_takes"](project_id=pid, clip_id=clip["id"])
                now = next((t for t in takes.get("items") or [] if t["in_use"]), None)
                jobs = made["imk_generate_status"](project_id=pid, clip_id=clip["id"])
                shown.update(takes=max(0, takes.get("count", 1) - 1), cost=", ".join(takes.get("spent") or []), making=jobs.get("unfinished", 0) + jobs.get("unknown", 0))
                if now and not now["original"]:
                    shown.update(take=now["take"], rights=now["rights"])
            if row:
                shown.update(state="made" if shown["take"] else "ready", rights=shown["rights"] or dict(origin="own media", note=""),
                             media=dict(id=row["id"], name=row.get("name"), kind=row.get("kind"), frame_refs=(row.get("frame_refs") or [])[:1]))
            elif shown["state"] == "missing":
                shown["suggested"] = suggestions(video, one)
            cards.append(shown)
        missing = [c for c in cards if c["state"] == "missing"]
        out.update(cards=cards, count=len(cards), seconds=round(sum(c["seconds"] for c in cards if c["state"] != "removed"), 2),
                   missing=len(missing), text="%d cards, %d missing" % (len(cards), len(missing)),
                   to_film=[dict(card_id=c["id"], number=c["number"], show=c["show"] or c["say"] or c["purpose"], seconds=c["seconds"]) for c in missing])
        return out

    @guard
    def imk_storyboard_make(project_id="", source="script", text="", brief=None, media_id="", scenes=None, seconds=0.0,
                            aspect="16:9", name="", allow_paid=True):
        """Plan a video as scene cards. source = "script" (text: blank lines or headings part scenes, [brackets]
        are what is seen), "brief" (brief = {title, objective, audience, points, action, tone, look}, or text with
        such lines), "recording" (media_id: its best scenes, about `seconds` long) or "scenes" (your own list of
        {purpose, seconds, say, show, source: {media_id, start}}). Claims are kept as written, nothing is made up.
        allow_paid=false keeps the whole storyboard to own media and free makers."""
        writable()
        pid = core.safe_id(project_id)
        video = project(pid)["video"]
        if aspect not in ASPECTS:
            raise ValueError("aspect is one of " + ", ".join(ASPECTS) + ".")
        seconds = float(seconds or 0)
        if not 0 <= seconds <= 3 * 3600:
            raise ValueError("seconds is up to three hours.")
        facts, lacks = None, []
        if source == "script":
            if not str(text or "").strip():
                raise ValueError("Give the script as text.")
            cards = from_script(str(text)[:200000])
        elif source == "brief":
            facts = read_brief(brief or text)
            lacks = [k for k in ("objective", "audience", "points", "action") if not facts.get(k)]
            cards = from_brief(facts, seconds)
        elif source == "recording":
            row = media_row(video, str(media_id or ""))
            if row is None:
                raise ValueError("Pick a video of this project.")
            cards = from_recording(row, seconds)
        elif source == "scenes":
            if not isinstance(scenes, list) or not scenes or any(not isinstance(s, dict) for s in scenes):
                raise ValueError("scenes is a list of {purpose, seconds, say, show, source}.")
            cards = named([card(**{k: s.get(k) for k in ("purpose", "seconds", "say", "show", "source")}) for s in scenes[:MOST_CARDS + 1]])
        else:
            raise ValueError("source is script, brief, recording or scenes.")
        if not 1 <= len(cards) <= MOST_CARDS:
            raise ValueError("A storyboard has 1 to %d scenes; part the text." % MOST_CARDS)
        for one in cards:
            one["source"], one["seconds"] = source_of(video, one["source"], one["seconds"])
        story = dict(id=uuid.uuid4().hex[:12], project_id=pid, name=str(name or "").strip()[:60] or (facts or {}).get("title", "")[:60] or "Storyboard",
                     made_from=source, aspect=aspect, wanted=seconds, cards=cards, sheet={}, allow_paid=allow_paid is None or yes(allow_paid),
                     sequence_id="", created=int(time.time()), brief=facts, brief_lacks=lacks)
        save(story)
        return dict(ok=True, item=view(pid, story))

    @guard
    def imk_storyboard_get(project_id="", story_id=""):
        """A storyboard with the live state of every card (missing, ready, made, removed), its picture, take, cost
        and rights, and to_film: what still has to be recorded. Without story_id: the project's storyboards."""
        pid = core.safe_id(project_id)
        project(pid)
        if story_id:
            return dict(ok=True, item=view(pid, load(pid, story_id)))
        rows = sorted((s for s in data.items("story." + pid + ".").values() if isinstance(s, dict)), key=lambda s: -s.get("updated", 0))
        items = [dict(id=s["id"], name=s["name"], count=len(s["cards"]), sequence_id=s.get("sequence_id", ""), updated=s.get("updated")) for s in rows]
        return dict(ok=True, items=items, count=len(items))

    def put_in(pid, clip_id, source, origin_id):
        """The card's own shot in its clip on the timeline; the clip keeps its place and length."""
        def change(project_id="", expected_revision=0):
            def edit(doc):
                video = doc["video"]
                state, clip = find_clip(video, clip_id)
                swap(state, clip_id, media_row(video, source["media_id"]), source["start"], clip["out"] - clip["in"])
                exports = dict(video.get("exports") or {})
                exports.pop(state.get("vMode", "trailer"), None)
                video["exports"] = exports
                if state is video and video.get("seqs"):
                    video["seqs"] = tl.sequence_list(video)
                return doc
            return core.mutate(project_id, expected_revision, "imk_storyboard_edit", edit, origin_id=origin_id)
        return media_gen._retry(change, core, pid)

    @guard
    def imk_storyboard_edit(project_id="", story_id="", card_id="", fields=None, add=None, remove=False, order=None,
                            sheet=None, name="", allow_paid=None, origin_id=""):
        """Change a storyboard. With card_id: fields = {purpose, seconds, say, show, source: {media_id, start}}, or
        remove=true. A source set after the video was made goes straight into that shot's place. add = a new
        card's fields (after card_id, or at the end). order = every card id in the new order. sheet = the
        reference sheet: {colors, wardrobe, lighting, objects, camera, environment, scale, entry, exit,
        pictures: [media ids]}; its words go with every shot that is made again."""
        writable()
        pid = core.safe_id(project_id)
        story, video, revision = load(pid, story_id), project(pid)["video"], None
        cards = story["cards"]
        at = next((i for i, c in enumerate(cards) if c["id"] == card_id), None)
        if card_id and at is None:
            raise ValueError("That card is not in the storyboard.")
        if sheet is not None:
            if not isinstance(sheet, dict) or set(sheet) - set(SHEET) - {"pictures"}:
                raise ValueError("sheet has " + ", ".join(SHEET) + " and pictures.")
            words = {k: str(sheet[k]).strip()[:300] for k in SHEET if str(sheet.get(k) or "").strip()}
            pictures = sheet.get("pictures") or []
            if not isinstance(pictures, list) or len(pictures) > 8 or any((media_row(video, p) or {}).get("kind") != "image" for p in pictures):
                raise ValueError("pictures are up to 8 pictures of this project.")
            story["sheet"] = dict(words, **({"pictures": pictures} if pictures else {}))
        if fields is not None:
            if at is None or not isinstance(fields, dict) or set(fields) - {"purpose", "seconds", "say", "show", "source"}:
                raise ValueError("fields are purpose, seconds, say, show and source of one card.")
            old = cards[at]
            new = card(**{k: fields.get(k, old[k]) for k in ("purpose", "seconds", "say", "show", "source")})
            new.update(id=old["id"], clip_id=old["clip_id"], purpose=new["purpose"] or old["purpose"])
            new["source"], new["seconds"] = source_of(video, new["source"], new["seconds"])
            if new["clip_id"] and new["source"] and "source" in fields:
                put = put_in(pid, new["clip_id"], new["source"], origin_id)
                if not put.get("ok"):
                    return put
                revision = put.get("revision")
            cards[at] = new
        if yes(remove):
            if at is None or len(cards) < 2:
                raise ValueError("Pick a card; a storyboard keeps at least one.")
            cards.pop(at)
        if add is not None:
            if not isinstance(add, dict) or len(cards) >= MOST_CARDS:
                raise ValueError("add is one card's fields.")
            new = card(**{k: add.get(k) for k in ("purpose", "seconds", "say", "show", "source")})
            new["source"], new["seconds"] = source_of(video, new["source"], new["seconds"])
            new["purpose"] = new["purpose"] or "Scene"
            cards.insert(len(cards) if at is None else at + (0 if yes(remove) else 1), new)
        if order is not None:
            by_id = {c["id"]: c for c in cards}
            if not isinstance(order, list) or sorted(map(str, order)) != sorted(by_id):
                raise ValueError("order names every card once.")
            story["cards"] = [by_id[i] for i in order]
        if str(name or "").strip():
            story["name"] = str(name).strip()[:60]
        if allow_paid is not None and allow_paid != "":
            story["allow_paid"] = yes(allow_paid)
        save(story)
        return dict(ok=True, item=view(pid, story), revision=revision)

    def placeholder(one):
        """A plain text clip that says what is missing."""
        style = next(t for t in TEXTP if t["id"] == "sub")
        words = [MARK] + textwrap.wrap(one["purpose"], 34)[:1] + textwrap.wrap(one["show"] or one["say"], 34, max_lines=3, placeholder=" ...")
        return {"mediaId": None, "kind": "text", "text": "\n".join(words), "font": style["font"], "weight": style["weight"], "size": 40,
                "color": style["color"], "outline": 0, "outlineColor": "var(--purple)", "bg": None, "align": "center", "ty": .42, "glow": False}

    @guard
    def imk_storyboard_build(project_id="", story_id="", again=False, origin_id=""):
        """Lay the cards out as a new video of the project: own shots where a card has one, a placeholder with
        what to show where it does not. Every clip is an ordinary clip afterwards. Placeholders keep the video
        from being exported until each has a shot (imk_storyboard_edit, or imk_generate_quote with its clip_id).
        again=true makes another video from the storyboard as it is now."""
        writable()
        pid = core.safe_id(project_id)
        story, video = load(pid, story_id), project(pid)["video"]
        if story["sequence_id"] and any(q["id"] == story["sequence_id"] for q in video.get("seqs") or []) and not yes(again):
            return dict(ok=True, item=view(pid, story), already=True)
        done = {}

        def change(project_id="", expected_revision=0):
            def edit(doc):
                base = doc["video"] if doc["video"].get("seqs") else tl.normalize_video(doc["video"])
                state = tl.sequence_action(base, "new", dict(mode="trailer"))["state"]
                track, at = tl.main_id(state), 0.
                for one in story["cards"]:
                    row = media_row(state, (one["source"] or {}).get("media_id"))
                    begin, seconds = (one["source"]["start"], one["seconds"]) if row else (0., one["seconds"])
                    if row and row.get("kind") == "video":
                        seconds = min(seconds, float(row["duration"]) - begin)
                    clip = dict(copy.deepcopy(CLIP0), id=tl.uid(), track=track, start=at, **({"mediaId": row["id"]} if row else placeholder(one)))
                    clip.update({"in": begin, "out": begin + seconds})
                    state["clips"].append(clip)
                    one["clip_id"] = clip["id"]
                    at += seconds
                state.update(aspect=story["aspect"], target=round(at, 2))
                tl.validate(state)
                state["seqs"] = tl.sequence_list(state)
                for q in state["seqs"]:
                    if q["id"] == state["seqCur"]:
                        q["name"] = story["name"]
                done.update(sequence_id=state["seqCur"], seconds=at)
                doc["video"] = state
                return doc
            return core.mutate(project_id, expected_revision, "imk_storyboard_build", edit, origin_id=origin_id)

        result = media_gen._retry(change, core, pid)
        if not result.get("ok"):
            return result
        story["sequence_id"] = done["sequence_id"]
        save(story)
        return dict(ok=True, item=view(pid, story), sequence_id=done["sequence_id"], revision=result.get("revision"))

    @guard
    def imk_storyboard_draft(project_id="", sequence_id="", confirm=False):
        """Let the next export of one video show its placeholders, as a draft to look at. confirm=true only when
        the person asked for a draft; the export after that is checked again."""
        pid = core.safe_id(project_id)
        video = project(pid)["video"]
        wanted = str(sequence_id or video.get("seqCur") or "")
        if not any(q["id"] == wanted for q in video.get("seqs") or []):
            raise ValueError("That video is not in this project.")
        if not yes(confirm):
            return dict(ok=False, needs_confirm=True, code="confirmation_required", error="The export will show placeholder cards. Ask first, then pass confirm=true.")
        allow_draft(pid, wanted)
        return dict(ok=True, sequence_id=wanted)

    return {fn.__name__: fn for fn in (imk_storyboard_make, imk_storyboard_get, imk_storyboard_edit, imk_storyboard_build, imk_storyboard_draft)}
