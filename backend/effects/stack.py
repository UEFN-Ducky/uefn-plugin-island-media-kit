"""What a clip's stack says at one moment: the same rules and numbers as ui/effects-draw.js.

clip.fx = [{id, on, mix, params, seed, start, end, anim}], drawn from the first to the last. Only what differs from
the default is stored. start, end and the anim keys' t are seconds into the clip."""
from __future__ import annotations

from copy import deepcopy
import json
import math

from ..edit.anim import EASES, ease
from .registry import BY, PARAMS

KEYS = {"id", "on", "mix", "params", "seed", "start", "end", "anim"}
MAX_EFFECTS, MAX_KEYS, MAX_BYTES = 16, 256, 65536
PRIME = 1000003


def hashed(n, seed):
    """0..1 from a counter and a seed."""
    x = (n * 7919 + seed * 104729 + 17) % PRIME
    x = (x * x + x * 31 + 7) % PRIME
    return ((x * x + x * 17 + 3) % PRIME) / PRIME


def noise(t, seed):
    """Smooth -1..1 along t."""
    i = math.floor(t)
    k = t - i
    a, b = hashed(i, seed), hashed(i + 1, seed)
    return (a + (b - a) * k * k * (3 - 2 * k)) * 2 - 1


def number(value, name, lo=None, hi=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(name + " must be a number")
    if (lo is not None and value < lo) or (hi is not None and value > hi):
        raise ValueError("%s goes from %g to %g" % (name, lo, hi))
    return value


def check(fx, known=True):
    """A stack with every value checked and defaults left out. ``known=False`` lets effects of a newer version pass."""
    if not isinstance(fx, list) or len(fx) > MAX_EFFECTS:
        raise ValueError("A clip takes up to %d effects." % MAX_EFFECTS)
    if len(json.dumps(fx, allow_nan=False)) > MAX_BYTES:
        raise ValueError("This stack is too large.")
    out = []
    for entry in fx:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or not entry["id"]:
            raise ValueError("Every effect needs an id.")
        if set(entry) - KEYS:
            raise ValueError("Unknown effect field: " + ", ".join(sorted(map(str, set(entry) - KEYS))))
        ident = entry["id"]
        if ident not in BY:
            if known:
                raise ValueError("Unknown effect %s. imk_effect_list names them all." % ident)
            out.append(deepcopy(entry))
            continue
        out.append(_checked(ident, entry))
    return out


def _checked(ident, entry):
    row, spec = dict(id=ident), PARAMS[ident]
    if not isinstance(entry.get("on", True), bool):
        raise ValueError("on must be true or false")
    if entry.get("on") is False:
        row["on"] = False
    if entry.get("mix") is not None and number(entry["mix"], ident + " mix", 0, 1) != 1:
        row["mix"] = entry["mix"]
    params = entry.get("params") or {}
    if not isinstance(params, dict):
        raise ValueError("params must be an object")
    kept = {}
    for key, value in params.items():
        p = spec.get(key)
        if p is None:
            raise ValueError("%s has no setting %s. It has: %s." % (ident, key, ", ".join(spec) or "none"))
        name = ident + " " + key
        if p["kind"] == "num":
            number(value, name, *p["hard"])
        elif p["kind"] == "choice":
            if value not in [o[0] for o in p["options"]]:
                raise ValueError("%s is one of %s" % (name, ", ".join(o[0] for o in p["options"])))
        elif not (isinstance(value, str) and len(value) < 80 or value is None and p.get("none")):
            raise ValueError(name + " is a color, like var(--amber)")
        if value != p["def"]:
            kept[key] = value
    if kept:
        row["params"] = kept
    if entry.get("seed") is not None:
        seed = int(number(entry["seed"], "seed", 0, 99999))
        if seed != 1:
            row["seed"] = seed
    if entry.get("start"):
        row["start"] = number(entry["start"], "start", 0, 86400)
    if entry.get("end") is not None:
        row["end"] = number(entry["end"], "end", 0, 86400)
    keys = []
    anim = entry.get("anim") or []
    if not isinstance(anim, list) or len(anim) > MAX_KEYS:
        raise ValueError("An effect takes up to %d keyframes." % MAX_KEYS)
    for key in anim:
        if not isinstance(key, dict) or "t" not in key:
            raise ValueError("A keyframe is {t, <setting>: value, ease}.")
        made = dict(t=number(key["t"], "keyframe t", 0, 86400))
        for name, value in key.items():
            if name == "t":
                continue
            if name == "ease":
                if value not in EASES:
                    raise ValueError("ease is one of " + ", ".join(EASES))
            elif name == "mix":
                number(value, "mix", 0, 1)
            elif name not in spec or spec[name]["kind"] != "num" or spec[name].get("still"):
                raise ValueError("%s %s takes no keyframes" % (ident, name))
            else:
                number(value, ident + " " + name, *spec[name]["hard"])
            made[name] = value
        if set(made) - {"t", "ease"}:
            keys.append(made)
    if keys:
        row["anim"] = sorted(keys, key=lambda k: k["t"])
    return row


def _numeric(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def animated(entry, key, p, fallback):
    points = [(float(k.get("t") or 0), float(k[key]), k.get("ease") or "linear") for k in entry.get("anim") or [] if _numeric(k.get(key))]
    if not points:
        return fallback
    if p <= points[0][0]:
        return points[0][1]
    for (t0, v0, _), (t1, v1, name) in zip(points, points[1:]):
        if p < t1:
            return v0 + (v1 - v0) * ease(name, (p - t0) / (t1 - t0) if t1 > t0 else 1)
    return points[-1][1]


def values(entry, p):
    """Every setting at clip second p, inside its limits."""
    out, params = {}, entry.get("params") or {}
    for spec in BY[entry["id"]]["params"]:
        key = spec["key"]
        value = params[key] if key in params else spec["def"]
        if spec["kind"] == "num":
            if not spec.get("still"):
                value = animated(entry, key, p, value)
            value = min(spec["hard"][1], max(spec["hard"][0], float(value))) if _numeric(value) else spec["def"]
        elif spec["kind"] == "choice" and value not in [o[0] for o in spec["options"]]:
            value = spec["def"]
        out[key] = value
    return out


def mix_at(entry, p):
    return min(1., max(0., animated(entry, "mix", p, 1. if entry.get("mix") is None else float(entry["mix"]))))


def span(entry, length):
    start = min(length, max(0., float(entry.get("start") or 0)))
    return start, length if entry.get("end") is None else min(length, max(start, float(entry["end"])))


def seed_of(entry):
    return 1 if entry.get("seed") is None else int(entry["seed"])
