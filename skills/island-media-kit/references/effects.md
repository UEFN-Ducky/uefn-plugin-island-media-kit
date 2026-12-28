---
description: "Island Media Kit effects: the effect list with every setting, stacking effects on a clip, strength, start and end, keyframes, ready-made looks and callouts"
metadata:
  order: 26
  label: "Effects with settings"
  default_enabled: false
  load_condition: "Camera shake, glow, blur, old film, tape, glitch, neon, callouts, an effect with its own strength or keyframes, several effects on one clip, a ready-made look"
---

# Effects with settings

`imk_effect_list(search="", group="")` is the source for ids, settings and limits. Search it, don't
guess. Groups: `camera`, `light`, `color`, `focus`, `shape`, `analog`, `digital`, `style`, `guide`
(callouts). Its `stacks` are ready-made looks; use a stack's `fx` as it is.

Effects are the clip field `fx`, a list drawn from first to last:

```json
{"action": "clip_patch", "payload": {"clip_id": "c1", "patch": {"fx": [
  {"id": "shake", "params": {"amount": 1.2, "rate": 6}, "start": 2, "end": 3.5},
  {"id": "glow", "mix": 0.6, "anim": [{"t": 0, "mix": 0}, {"t": 1, "mix": 0.6, "ease": "inOut"}]}]}}}
```

- `params`: only what differs from the default. `usual` in the list is the sensible range.
- `mix`: 0 to 1, how much of the effect shows. `on: false` keeps it but switches it off.
- `start`, `end` and `t` are seconds into the clip.
- `anim` moves `mix` or any setting with `keyframes: true`.
- `seed` gives another random pattern for effects with `seeded: true`.

The patch replaces the whole list: read the clip first and send its old effects along. `"fx": []`
clears them. The older single field `effect` (see `timeline`) still works beside it.

Saved presets of the person: `imk_effect_saved()`, see `timeline`. Strong effects hide the HUD; look
at a frame before you keep one on gameplay.
