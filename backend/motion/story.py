"""The ``story_film`` motion template: a whole narrated film in one scene, written as a list of scenes.

One line per scene: ``seconds | kind | title | row ; row``. The camera walks around one glass box that never
leaves the picture, the ground changes colour from scene to scene, and every row can appear on the exact word
of the voice (``row @12.4``). ``timeline`` works out when everything appears; the drawing in ``story_scene``
and the sound list of ``cues`` both use those times, so picture and sound can't drift apart.
"""
from __future__ import annotations
import re

from .scene import SceneError
from .story_scene import BODY  # noqa: F401  (templates builds the scene from it)

MAX_SCENES, MAX_ROWS, MAX_TITLE, MAX_ROW = 24, 6, 60, 70
SHORTEST = 1.5
WORLDS = ("danger", "night", "day", "bright")
# kind: (ground, first row after, seconds between rows, title needed, what it shows)
KINDS = {
    "hook": ("danger", .9, .8, True, "the problem: big words, the helper gets a parcel; a row starting with ! cracks it open"),
    "name": ("day", 2.0, .6, True, "the reveal: the glass box comes down and the logo lands on it; one row is the line below the name"),
    "terminal": ("night", .8, .9, True, "typed lines; start commands with >"),
    "list": ("day", .8, .6, True, "points; + for a tick, - for a cross"),
    "cards": ("day", .6, .4, False, "up to 6 standing cards, written icon: label"),
    "numbers": ("night", .8, .5, True, "bars, written label = value"),
    "switches": ("night", .8, .7, True, "switches, written name = on or name = off"),
    "picture": ("bright", .8, .5, False, "one of the pictures in a window; a row 1, 2 or 3 picks it"),
    "layers": ("night", .8, .8, False, "up to 5 sheets of glass that stop something bad"),
    "say": ("night", .9, .6, True, "big words over the box; one row is the second line"),
    "end": ("bright", 1.0, .7, True, "logo, name, a button (first row) and a small line (second row)"),
}
ICONS = ("files", "logins", "projects", "home", "web", "server", "data", "chat", "video", "sound", "key", "shield", "chip", "phone", "gear", "star")
_AT = re.compile(r"\s*@\s*(\d+(?:\.\d+)?)\s*$")

SPECS = {
    "story_film": dict(
        label="Story film", about="A whole narrated film: a problem, a reveal, what is new, an end card. One line per scene.", duration=30,
        colors=dict(bg="#0a101b", bg2="#3795dd", fg="#ffffff", accent="#ffc72c"),
        fields=[("scenes", "scenes", "Scenes, one per line: seconds | kind | title | row ; row", [
            "0 | hook | Something breaks. | > start the round ; ! nobody can join",
            "5 | name | Quick Join | new this week",
            "9.5 | list | What you get | + One button to join ; + Friends land together ; + Works on phones",
            "15 | cards | | web: Browser ; phone: Phone ; star: Island",
            "19.5 | say | Join in one click. | Play together.",
            "24 | end | Your island | Play now ; Free for everyone"]),
                ("image", "image", "Logo", ""), ("image2", "image", "Picture 1", ""), ("image3", "image", "Picture 2", ""), ("image4", "image", "Picture 3", "")])}


def _clean(value, swap):
    text = " ".join(str(value if value is not None else "").split())
    for bad, good in swap:
        text = text.replace(bad, good)
    return text


def _line(row, number):
    """One scene as its line, from a line or from {at, show, title, rows, world}."""
    if isinstance(row, dict):
        rows = row.get("rows") or []
        if isinstance(rows, str):
            rows = [rows]
        if not isinstance(rows, (list, tuple)):
            raise SceneError("Scene %d: rows must be a list of texts." % number)
        show = str(row.get("show") or row.get("kind") or "").strip()
        if row.get("world"):
            show += "@" + str(row["world"]).strip()
        parts = [str(row.get("at", "")), show, _clean(row.get("title"), (("|", "/"),)), " ; ".join(_clean(r, (("|", "/"), (";", ","))) for r in rows)]
    else:
        parts = [p.strip() for p in str(row).split("|")]
        if len(parts) > 4:
            raise SceneError("Scene %d has more than 4 parts. Write: seconds | kind | title | row ; row." % number)
        parts += [""] * (4 - len(parts))
    return " | ".join(_clean(p, ()) for p in parts).rstrip(" |")


def check(value):
    """The scenes as their lines, checked. Raises SceneError with the number of the scene that is wrong."""
    given = value.split("\n") if isinstance(value, str) else value
    if not isinstance(given, (list, tuple)):
        raise SceneError("scenes must be a list, one line per scene.")
    given = [r for r in given if (r if isinstance(r, dict) else str(r).strip())]
    if not 1 <= len(given) <= MAX_SCENES:
        raise SceneError("A story film takes 1 to %d scenes." % MAX_SCENES)
    lines = [_line(r, i + 1) for i, r in enumerate(given)]
    _read(lines)
    return lines


def _row(text, kind, where):
    own = _AT.search(text)
    text = _AT.sub("", text) if own else text
    mark = text[0] if text[:1] in "+->!" else ""
    row = dict(text=text[1:].strip() if mark else text, mark=mark, at=float(own.group(1)) if own else None)
    if kind in ("numbers", "switches"):
        label, eq, value = row["text"].rpartition("=")
        if not eq or not label.strip() or not value.strip():
            raise SceneError("%s: write %s." % (where, "label = value" if kind == "numbers" else "name = on"))
        row.update(text=label.strip(), value=value.strip())
        if kind == "switches":
            if row["value"].lower() not in ("on", "off"):
                raise SceneError("%s: a switch is on or off." % where)
            row["value"] = row["value"].lower()
    if kind == "cards":
        icon, colon, label = row["text"].partition(":")
        if colon and icon.strip().lower() in ICONS:
            row.update(icon=icon.strip().lower(), text=label.strip())
    if not row["text"]:
        raise SceneError("%s: a row is empty." % where)
    if len(row["text"]) > MAX_ROW:
        raise SceneError("%s: a row is longer than %d characters." % (where, MAX_ROW))
    return row


def _read(lines):
    out = []
    for number, line in enumerate(lines, 1):
        where = "Scene %d" % number
        at, show, title, rest = [p.strip() for p in (line + " | | | ").split("|")[:4]]
        try:
            at = float(at)
        except ValueError:
            raise SceneError("%s must start with its second. Write: seconds | kind | title | row ; row." % where)
        kind, _, world = show.lower().partition("@")
        kind, world = kind.strip(), world.strip()
        if kind not in KINDS:
            raise SceneError("%s: unknown kind %r. Choose one of: %s." % (where, kind, ", ".join(KINDS)))
        if world and world not in WORLDS:
            raise SceneError("%s: unknown ground %r. Choose one of: %s." % (where, world, ", ".join(WORLDS)))
        if number == 1 and at != 0:
            raise SceneError("Scene 1 must start at 0, or the film opens on an empty picture.")
        if out and at < out[-1]["at"] + SHORTEST:
            raise SceneError("%s starts less than %g s after the one before it." % (where, SHORTEST))
        if KINDS[kind][3] and not title:
            raise SceneError("%s: a %s scene needs a title." % (where, kind))
        if len(title) > MAX_TITLE:
            raise SceneError("%s: the title is longer than %d characters." % (where, MAX_TITLE))
        rows = [_row(r.strip(), kind, where) for r in rest.split(";") if r.strip()]
        most = 5 if kind == "layers" else MAX_ROWS
        if len(rows) > most:
            raise SceneError("%s has more than %d rows." % (where, most))
        if kind in ("terminal", "list", "cards", "numbers", "switches", "layers") and not rows:
            raise SceneError("%s: a %s scene needs rows (%s)." % (where, kind, KINDS[kind][4]))
        out.append(dict(at=at, show=kind, world=world or KINDS[kind][0], title=title, rows=rows))
    return out


def timeline(lines, duration):
    """Every scene with its end and the second each of its rows appears."""
    scenes = _read(lines)
    if duration < scenes[-1]["at"] + SHORTEST:
        raise SceneError("The film is %g s long but its last scene starts at %g s." % (duration, scenes[-1]["at"]))
    for i, s in enumerate(scenes):
        s["end"] = scenes[i + 1]["at"] if i + 1 < len(scenes) else float(duration)
        _, first, gap, _, _ = KINDS[s["show"]]
        length, n = s["end"] - s["at"], len(s["rows"])
        first = min(first, length * .4)
        gap = min(gap, max(.12, (length - first - .8) / max(1, n)))
        for j, row in enumerate(s["rows"]):
            if row["at"] is None:
                row["at"] = round(s["at"] + first + j * gap, 3)
            elif not s["at"] <= row["at"] < s["end"]:
                raise SceneError("Scene %d: a row appears at %g s, outside its scene (%g to %g s)." % (i + 1, row["at"], s["at"], s["end"]))
    return scenes


def cues(lines, duration):
    """What can be heard in the film, and when: [{at, sound, why}] in order. One visible cause per sound."""
    out, before = [], None
    add = lambda at, sound, why: out.append(dict(at=round(max(0, at), 2), sound=sound, why=why))
    for s in timeline(lines, duration):
        at, show = s["at"], s["show"]
        if before and s["world"] != before:
            add(at - .1, "whoosh", "the ground changes colour")
        before = s["world"]
        if show == "hook":
            add(at + .75, "thud", "the parcel lands")
            bad = next((r for r in s["rows"] if r["mark"] == "!"), None)
            if bad:
                add(bad["at"], "crack", "the parcel breaks open: " + bad["text"])
        elif show == "name":
            for j, when in enumerate((.35, .55, .75)):
                add(at + when, "glass", "wall %d comes down" % (j + 1))
            add(at + 1.1, "slam", "the lid closes the box")
            add(at + 1.6, "pop", "the logo lands on the box")
        elif show == "terminal":
            for r in s["rows"]:
                add(r["at"], "keys" if r["mark"] == ">" else "error" if r["mark"] in ("!", "-") else "tick", r["text"])
        elif show in ("list", "cards", "numbers", "switches"):
            for r in s["rows"]:
                add(r["at"], "error" if r["mark"] in ("!", "-") else "click" if show == "switches" else "pop", r["text"])
        elif show == "layers":
            for r in s["rows"]:
                add(r["at"], "glass", r["text"])
            last = s["rows"][-1]["at"]
            if s["end"] - last > 2.2:
                add(last + 1.2, "bounce", "the bad parcel is stopped by the first layer")
        elif show == "picture":
            add(at + .35, "swoosh", "the window opens")
        elif show == "end":
            add(at + .15, "impact", "the logo lands")
            if s["rows"]:
                add(s["rows"][0]["at"], "pop", "the button: " + s["rows"][0]["text"])
    return sorted(out, key=lambda c: c["at"])
