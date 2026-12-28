---
description: "Island Media Kit transitions: every transition by family, real frames of both clips, alignment to the cut, direction, colour, sound across the cut and what to do when the footage is too short"
metadata:
  order: 25
  label: "Transitions"
  default_enabled: false
  load_condition: "Adding or changing a transition, crossfade, wipe, whip pan, dip to black, a transition that is shorter than asked"
---

# Transitions

1. `imk_transition_list(family="")` gives every name with the directions it takes. Families: `basic`,
   `clean`, `directional`, `camera`, `graphic`, `signal`.
2. `imk_transition_set(project_id, sequence_id, clip_id, name="cross", align="center", seconds=0.5,
   expected_revision=42)` puts it on the cut before `clip_id`. The video never changes length.

- `align`: `start`, `center` or `end` says where it sits on the cut and plays real frames of both
  clips. `hold` freezes the last frame of the clip before and needs no spare footage.
- `frames=12` instead of `seconds` for an exact length.
- `direction` (`left`, `right`, `up`, `down`), `ease` (`linear`, `in`, `out`, `inOut`), `softness` 0
  to 1 for the edge of a wipe, `color` `#rrggbb` for `dipColor`, `flash` and `lightFade`.
- `sound`: empty crosses both sounds at even loudness, `linear`, or `cut` changes at the cut.
- `name="none"` takes it off.

Real frames need footage beyond the cut. When there is too little, the longest that fits is set and
the answer says `shortened: true`. With `code: "no_handles"` nothing was set: trim the clips, use
another `align`, or `hold`. A clip with a ramp, reverse or freeze has no spare frames.

`imk_transition_check(project_id, sequence_id, clip_id="")` lists the transitions with their frames on
both sides, the longest that fits for each `align`, and a warning where footage runs out.

One style per section. 0.3 to 0.5 seconds for hype, 0.8 to 1.2 for calm.
