"""Effects: a clip's stack with its settings, the same in the preview and the export, and the presets a person saved."""
from __future__ import annotations

from ..edit.fields import Field, register
from . import export, registry, saved, stack

register("effects", clip=dict(fx=Field([], kind="list", check=stack.check)))
export.install()


def build(api, core, actions) -> dict:
    def imk_effect_list(search: str = "", group: str = "") -> dict:
        """Effects for a clip's fx list, with every setting: key, unit, default, limits, and whether it takes keyframes. Groups: camera, light, color, focus, shape, analog, digital, style, guide (callouts). stacks: ready-made looks (old film, teal and orange, neon edges...) whose fx can be used as it is.

        Put effects on a clip by patching its fx: [{id, params, mix 0..1, on, seed, start, end, anim}], drawn from first to last. Leave out what stays at its default. start, end and anim's t are seconds into the clip; anim = [{t, <setting or mix>: value, ease}]."""
        rows = registry.describe(search, group)
        return dict(ok=True, effects=rows, stacks=registry.stacks(search, group), groups=registry.groups(), count=len(rows))

    return dict(imk_effect_list=imk_effect_list, **saved.build(api))
