"""Clip, track and sequence fields a feature adds: registered once with default, limits and kind, then checked
everywhere the same way. A field at its default is not stored, so old projects stay as they are.

    from ..edit.fields import Field, register
    register("transform", clip=dict(sx=Field(1, .01, 10), crop=Field(None, kind="object", check=crop_checked)))
"""
from __future__ import annotations

import copy
import json
import math

KINDS = ("number", "flag", "text", "choice", "list", "object")
TABLES = dict(clip={}, lane={}, sequence={})
MAX_FIELD_BYTES = 200_000


class Field:
    """default; lo/hi for numbers; choices for kind="choice"; check(value) may correct or refuse a value."""

    def __init__(self, default=None, lo=None, hi=None, kind="", choices=(), check=None):
        self.default, self.lo, self.hi, self.choices, self.check = default, lo, hi, tuple(choices), check
        self.kind = kind or ("choice" if choices else "flag" if isinstance(default, bool) else "text" if isinstance(default, str)
                             else "list" if isinstance(default, list) else "object" if isinstance(default, dict) else "number")
        if self.kind not in KINDS:
            raise ValueError("Unknown field kind " + self.kind)

    def checked(self, name, value):
        if value is None:
            return copy.deepcopy(self.default)
        if self.kind == "number":
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(name + " must be a number")
            if (self.lo is not None and value < self.lo) or (self.hi is not None and value > self.hi):
                raise ValueError("%s goes from %s to %s" % (name, self.lo, self.hi))
        elif self.kind == "flag" and not isinstance(value, bool):
            raise ValueError(name + " must be true or false")
        elif self.kind == "text" and not isinstance(value, str):
            raise ValueError(name + " must be text")
        elif self.kind == "choice" and value not in self.choices:
            raise ValueError("%s must be one of %s" % (name, ", ".join(map(str, self.choices))))
        elif self.kind == "list" and not isinstance(value, list):
            raise ValueError(name + " must be a list")
        elif self.kind == "object" and not isinstance(value, dict):
            raise ValueError(name + " must be an object")
        if self.kind in ("text", "list", "object") and len(json.dumps(value, allow_nan=False)) > MAX_FIELD_BYTES:
            raise ValueError(name + " is too large")
        value = copy.deepcopy(value)
        return self.check(value) if self.check else value


def register(owner, clip=None, lane=None, sequence=None):
    """Add a feature's fields. A name belongs to one feature; the built-in clip fields can't be taken."""
    from .presets import CLIP_KEYS
    for where, fields in (("clip", clip), ("lane", lane), ("sequence", sequence)):
        for name, field in (fields or {}).items():
            taken = TABLES[where].get(name)
            if (taken and taken[0] != owner) or (where == "clip" and name in CLIP_KEYS):
                raise ValueError("The %s field %s belongs to %s" % (where, name, taken[0] if taken else "the editor"))
            TABLES[where][name] = (owner, field)


def known(where):
    return set(TABLES[where])


def apply(where, doc, patch):
    """Check a patch of registered fields and put it on doc in place; a default takes the field off."""
    for name, value in patch.items():
        if name not in TABLES[where]:
            raise ValueError("Unknown %s field %s" % (where, name))
        field = TABLES[where][name][1]
        value = field.checked(name, value)
        if value == field.default:
            doc.pop(name, None)
        else:
            doc[name] = value
    return doc


def value(where, doc, name):
    """The field's value, or its default."""
    return doc[name] if doc.get(name) is not None else copy.deepcopy(TABLES[where][name][1].default)


def describe():
    """For the inspector and the agents: every added field with default and limits."""
    return {where: {name: dict(owner=owner, kind=f.kind, default=f.default, lo=f.lo, hi=f.hi, choices=list(f.choices))
                    for name, (owner, f) in table.items()} for where, table in TABLES.items()}
