"""Effect presets (a named stack) and favorites. They belong to the person, not to one project."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import threading

PRESET = "effects.preset."
FAVORITES = "effects.favorites"
KEYS = {"id", "on", "mix", "params", "seed", "start", "end", "anim"}
MAX_EFFECTS, MAX_PRESETS, MAX_BYTES = 16, 200, 65536


def clean_name(name) -> str:
    name = " ".join(str(name or "").split())
    if not name or len(name) > 60:
        raise ValueError("Give the preset a name of up to 60 letters.")
    return name


def check_stack(fx) -> list:
    if not isinstance(fx, list) or not 0 < len(fx) <= MAX_EFFECTS:
        raise ValueError("A preset holds 1 to %d effects." % MAX_EFFECTS)
    for entry in fx:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or not entry["id"]:
            raise ValueError("Every effect needs an id.")
        unknown = set(entry) - KEYS
        if unknown:
            raise ValueError("Unknown effect field: " + ", ".join(sorted(map(str, unknown))))
    if len(json.dumps(fx)) > MAX_BYTES:
        raise ValueError("This stack is too large to save.")
    return deepcopy(fx)


def preset_key(name: str) -> str:
    return PRESET + hashlib.sha256(name.casefold().encode()).hexdigest()[:24]


def build(api) -> dict:
    data, lock = api.data, threading.RLock()

    def listing() -> dict:
        rows = [deepcopy(r) for r in data.items(PRESET).values() if isinstance(r, dict) and r.get("fx")]
        return dict(ok=True, presets=sorted(rows, key=lambda r: str(r.get("name", "")).casefold()),
                    favorites=list(data.get(FAVORITES) or []))

    def change(fn) -> dict:
        try:
            with lock:
                if data.scope().get("readOnly"):
                    return dict(ok=False, code="read_only", error="This project is read only.")
                fn()
                return listing()
        except (ValueError, TypeError) as error:
            return dict(ok=False, code="invalid_arguments", error=str(error))

    def imk_effect_saved() -> dict:
        """Saved effect presets (name and the stack of effects in it) and favorite effect ids."""
        return listing()

    def imk_effect_preset_save(name: str = "", fx: list | None = None) -> dict:
        """Save a stack of effects (a clip's fx list) under a name; the same name replaces the older preset."""
        def save():
            label, stack = clean_name(name), check_stack(fx)
            key = preset_key(label)
            if data.get(key) is None and len(data.items(PRESET)) >= MAX_PRESETS:
                raise ValueError("There are %d presets already; delete one first." % MAX_PRESETS)
            data.put(key, dict(name=label, fx=stack))
        return change(save)

    def imk_effect_preset_delete(name: str = "") -> dict:
        """Delete a saved effect preset by name. Clips that use it keep their effects."""
        def drop():
            key = preset_key(clean_name(name))
            if data.get(key) is None:
                raise ValueError("There is no preset with this name.")
            data.delete(key)
        return change(drop)

    def imk_effect_favorite(effect_id: str = "", on: bool = True) -> dict:
        """Mark an effect as a favorite, or take the mark away."""
        def mark():
            if not isinstance(effect_id, str) or not 0 < len(effect_id) <= 40:
                raise ValueError("Name an effect.")
            rest = [i for i in data.get(FAVORITES) or [] if i != effect_id]
            data.put(FAVORITES, (rest + [effect_id] if on else rest)[-200:])
        return change(mark)

    return dict(imk_effect_saved=imk_effect_saved, imk_effect_preset_save=imk_effect_preset_save,
                imk_effect_preset_delete=imk_effect_preset_delete, imk_effect_favorite=imk_effect_favorite)
