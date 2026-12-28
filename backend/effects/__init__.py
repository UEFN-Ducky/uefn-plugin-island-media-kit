"""Effects: a clip's stack, its saved presets and the effects a person marked."""
from __future__ import annotations

from ..edit.fields import Field, register
from . import saved

# clip.fx = [{id, on, mix, params, seed, start, end, anim}], drawn from the first to the last; ui/effects-draw.js says what each part means.
register("effects", clip=dict(fx=Field([], kind="list", check=lambda fx: saved.check_stack(fx) if fx else [])))


def build(api, core, actions) -> dict:
    return saved.build(api)
