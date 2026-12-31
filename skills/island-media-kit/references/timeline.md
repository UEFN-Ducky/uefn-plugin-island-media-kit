---
description: "Island Media Kit timeline: place, trim, lanes, text clips, simple transitions and effects, filters, outros, keyframed motion (anim presets and custom keys), transforms and batch recipes"
metadata:
  order: 1
  label: "Timeline, transitions, effects, keyframes"
  default_enabled: false
  load_condition: "Placing or editing clips, titles, lanes, transitions, effects, filters, animations, keyframes, moving or resizing elements on the timeline"
---

# Timeline

All edits take `project_id, sequence_id, payload, expected_revision`. Prefer one
`imk_timeline_batch(project_id, sequence_id, steps=[{action, payload, context}])`: it applies
`imk_timeline_apply` actions in order (at most 200 steps), stops at the first failing step and
answers `ok`, `revision`, `made` (clip ids per step) and `tracks`. In a payload `"$N"` is the
clip step N made and `"$N.track"` its lane.

## Place and trim

- `place_media {"media_id", "time", "track"}`: `track` is a lane id, `"__top"` (new lane above
  all) or `"__bottom"`; `{"media_id", "append": true}` adds at the end of the main track. It places the
  whole file; for a part of it use `overwrite {"media_id", "in", "out", "at", "track"}` on a lane that exists.
- `place_text {"preset_id", "time", "track"}`: presets `title`, `bold`, `poster`, `sub`, `lower`,
  `created`, `code`, `neon`. Then `clip_patch` its `text`, `size` (16–220, 720p units), `color`
  (`var(--fg-inverse)`, `var(--amber)`, `var(--green)`, `var(--blue)`, `var(--red)`,
  `var(--purple)`, `var(--bg)`), `font` (Geist, Bungee, Anton, Geist Mono), `weight`, `align`,
  `ty` (vertical 0.05–0.95), `bg`, `outline`, `outlineColor`, `glow`, `out` (length; default 3 s).
- `clip_patch {"clip_id", "patch": {...}}`: `start`, `in`, `out` (source seconds), `speed`
  (0.05–100; the slider shows 0.25–4), `volume` (0–10, above 1 is gain), `muted`, `fadeIn`, `fadeOut`, `opacity`, `scale` (0.25–3), `x`/`y`
  (−50..50, % of the frame), `rot` (°), `flip`, `fit` (contain/cover), `exp`/`con`/`sat`/`temp`,
  `blend` (source-over, multiply, screen, overlay, lighten, darken, difference, color-dodge),
  `effect`, `trans`, `transDur` (0.1–2), `transOut`, `transOutDur`, `anim`.
- `split {"time"}`, `delete {"clip_ids", "ripple"}`, `move {"clip_ids", "delta"}`,
  `trim_left` / `trim_right {"clip_id", "delta"}`, `duplicate`, `close_gap`.
- Pictures are 5 s by default (patch `out`). Range: `range_in` / `range_out {"time"}`.
- Aspect: `imk_timeline_aspect {"value": "16:9"|"9:16"|"1:1"|"4:5"}`.

## Precise edits

`imk_edit_ops(project_id, sequence_id, action, payload, expected_revision, dry_run=false)`, or the
same names as `op` in `imk_edit_batch`. Without an action it lists what each one takes. Amounts are
`delta` seconds or whole `frames`; `limited` in the answer means the footage ended first.

- Trim: `ripple {"clip_id", "edge": "in"|"out", "delta"}` (what follows moves along), `ripple_to`
  (that edge to a moment), `roll` (the cut moves, the length stays), `slip` (other footage in the
  same place), `slide` (the clip moves, its neighbours give way).
- Put in: `insert` and `overwrite {"media_id", "in", "out", "at", "track"}`, `append`, `replace
  {"clip_id", "media_id", "in"}`, `fit` (changes the speed to fill the place).
- Take out: `lift` (leaves the gap) and `extract` (closes it) `{"clip_ids"}` or `{"start", "stop", "tracks"}`.
- `paste_attributes {"from_id", "clip_ids", "fields"}`, `freeze {"clip_id", "at", "length"}`.

## Transitions (`trans`, on the clip they lead INTO)

`cross`, `dipBlack`, `dipWhite`, `wipe`, `wipeLeft`, `wipeDown`, `wipeUp`, `split` (opens from
the centre), `diagonal`, `clock` (sweeps from twelve), `iris`, `slide` (from the right),
`slideRight` (from the left), `slideUp`, `slideDown`, `push`, `whip` (fast pan with motion blur,
pushes the last shot out), `zoom` (grows in), `zoomOut` (settles from 1.5x), `spin` (quarter turn
in), `blurDissolve`, `pixelate`. On a lane's first clip a transition is its intro from nothing.
Outros on the last clip (`transOut`): `cross`, `dipBlack`, `dipWhite`, `pixelate`.
Pace: 0.3–0.5 s cuts for hype, 0.8–1.2 s for chill; one transition style per section.
These hold the last frame of the clip before. About fifty more, and real frames of both clips: `transitions`.

## Effects (`effect`) and filters

Camera: `crash` (punch-in), `slow` (slow zoom), `punch` (zoom kick every half second, for beats),
`panLeft` / `panRight` / `panUp` / `panDown`, `shake`, `mirror`. Look: `bw`, `comic`, `filmic`,
`vhs`, `vapor`, `chroma`, `shift`, `vignette`, `letterbox`, `glow`, `blur`, `pixelate`,
`glitch`, `grain` (film grain), `blurIn` (focus pull over the first 0.6 s). Light: `flash`,
`pulse`, `strobe`. Filters (`imk_timeline_filter {"clip_id","preset_id"}`): `vivid`, `warm`,
`cool`, `punch`, `fade`, `mono`, `bright`, `cinema`, `bleach`, `noir`, `dream`, `orig`.

More effects, each with its own settings, strength and keyframes: `effects`.

A person's own presets: `imk_effect_saved()` lists them with their favourite effects,
`imk_effect_preset_save(name, fx=[...])` keeps a stack, `imk_effect_preset_delete(name)` drops one
(clips keep their effects), `imk_effect_favorite(effect_id, on=true)` marks one.

## Keyframed motion (`anim`)

Any visual clip (picture, video, motion overlay, title) can move while on screen.
`clip_patch {"clip_id", "patch": {"anim": "<preset>"}}` with a preset: `popIn`, `popOut`,
`fadeIn`, `fadeOut`, `slideInLeft`, `slideInRight`, `slideInUp`, `dropIn`, `zoomIn`, `spinIn`,
`kenBurns`, `float`, `pulse`, `wiggle` (expanded for the clip's length), or your own keys:

```json
{"anim": [{"t": 0, "x": -40, "scale": 0.4, "opacity": 0},
          {"t": 0.5, "x": 0, "scale": 1, "opacity": 1, "ease": "back"},
          {"t": 2.6, "rot": 0}, {"t": 3, "rot": 360, "ease": "inOut"}]}
```

`t` is seconds from the clip start; `x`/`y` add to the clip's x/y (% of the frame), `scale` and
`opacity` multiply, `rot` adds degrees; `ease` (into that key): `linear`, `in`, `out`, `inOut`,
`back`. Up to 500 keys; `"anim": []` clears. A title scales and turns about its anchor. Combine
with `trans` for the cut and `effect` for the look.

## Transform in the panel

People drag a selected clip in the preview to move it, drag a corner to resize (titles change
`size`), drag the round knob to rotate; it snaps to the frame's centre lines and 15° angles.
Those are the same `x`, `y`, `scale`/`size`, `rot` fields you patch.

## Recipes

- Title card over footage: footage on V1; `place_text` on `"__top"`, `anim: "popIn"`, `out` 2.5.
- Beat-cut montage: clips of 0.47 s (128 BPM) with `effect: "punch"`, `trans: "whip"` every 4th.
- Lower third: `place_text` preset `lower` at `ty` 0.82, `anim: "slideInLeft"`, then `popOut`.
- Sticker or logo: `place_media` a transparent PNG on `"__top"`, `scale` 0.4, `x` 35, `y` −35,
  `anim: "float"`.
