"""The effects and their settings, for the export and the agents.

catalog.py is written from ui/effects-draw.js (test_effects.py --write), so the panel, the export and the agents
always speak of the same settings. An effect's version goes up only together with new defaults; stored stacks
name what differs from the default they were made with."""
from __future__ import annotations

from copy import deepcopy

from .catalog import EFFECTS, GROUPS, STACKS

VERSION = 1
BY = {row["id"]: row for row in EFFECTS}
PARAMS = {row["id"]: {p["key"]: p for p in row["params"]} for row in EFFECTS}
# The one effect a clip had before stacks, as a stack entry with settings close to it.
OLD = {"flash": dict(repeat=1, decay=.25), "crash": dict(peak=130, settle=130, time=.42, blur=0),
       "shake": dict(amount=3, rate=30, rotation=0, attack=0, decay=0, edge="none"), "glow": dict(threshold=0, knee=0, radius=1.67, intensity=.6),
       "glitch": dict(bands=7, shift=5, split=0), "panLeft": ("pan", dict(way="left")), "panRight": ("pan", dict(way="right")),
       "panUp": ("pan", dict(way="up")), "panDown": ("pan", dict(way="down"))}


def from_old(effect):
    """The stack entry for an older single effect, or None. The clip's own ``effect`` keeps its old look."""
    known = OLD.get(effect)
    ident, params = known if isinstance(known, tuple) else (effect, known)
    if ident not in BY:
        return None
    return dict(id=ident, params=dict(params)) if params else dict(id=ident)


def found(rows, search, group):
    words = str(search or "").lower().split()
    return [row for row in rows if (not group or row["group"] == group) and all(w in " ".join((row["id"], row["label"], row["find"], row["group"])).lower() for w in words)]


def stacks(search="", group=""):
    return [dict(name=row["label"], group=row["group"], fx=deepcopy(row["fx"])) for row in found(STACKS, search, group)]


def describe(search="", group=""):
    rows = []
    for row in found(EFFECTS, search, group):
        settings = []
        for p in row["params"]:
            item = dict(key=p["key"], label=p["label"], default=p["def"])
            if p["kind"] == "num":
                item.update(unit=p["unit"], min=p["hard"][0], max=p["hard"][1], usual=[p["lo"], p["hi"]], keyframes=not p.get("still"))
                if p.get("of"):
                    item["percent_of"] = dict(w="frame width", h="frame height", s="short edge")[p["of"]]
            elif p["kind"] == "choice":
                item["choices"] = [o[0] for o in p["options"]]
            else:
                item.update(kind="color", none=bool(p.get("none")))
            if p.get("tip"):
                item["note"] = p["tip"]
            settings.append(item)
        rows.append(dict(id=row["id"], version=VERSION, label=row["label"], group=row["group"], seeded=bool(row.get("seeded")), settings=settings))
    return rows


def groups():
    return deepcopy(GROUPS)
