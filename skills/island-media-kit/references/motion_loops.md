---
description: "Island Media Kit seamless motion loops: brand-colour backgrounds, bumpers and shape animations in a motion scene whose last frame meets its first, with a mascot or logo floating over them"
metadata:
  order: 10
  label: "Seamless motion loops"
  default_enabled: false
  load_condition: "Looping background, seamless loop, animated backdrop behind titles, bumper, idle screen, stream background, loop seam"
---

# Seamless motion loops

A loop is a motion scene (`motion`) whose frame at `T` is exactly its frame at `0`. Nothing is
generated, so nothing warps, one palette change rebrands it, and it renders at any size. Use them
behind titles, as filler between shots, as bumpers, or as a stream/lobby background.

## Rules every loop follows

- **One loop length `T`** (12 s works for nearly everything). `motion:duration` = `T`.
- **Every period divides `T`** (for 12: 1, 1.5, 2, 3, 4, 6, 12). Write motion through a phase:
  `const ph = (t / period + offset) % 1`. A 5 s cycle in a 12 s loop jumps at the seam.
- **Scrolls move a whole number of pattern repeats per period.** 2.5 repeats jumps.
- **Randomness from a seeded hash of an index** (`rand(i, salt)`), never `Math.random`, `Date` or
  state between frames: the same `t` must give the same picture.
- **Units from the frame:** sizes from `u = h / 100`, counts from `w`, so one loop holds at 16:9,
  9:16, 1:1 and thumbnail size.
- **Colours only from one palette object** (`bg`, `fg`, `accent`, `paper`, `ink`). Fix contrast by
  switching which palette entry is the ground, never by adding a colour. A hue sweep is the one
  exception: `hsl(${360 * phase(t, 12)}, ...)`.
- **Ease with anticipation and overshoot;** constant speed only for scrolls and streams.
- **No text before fonts load** (canvas text does not wait): draw shapes, or put words in text clips
  over the loop (`timeline`).

## Patterns that close the loop

- Grid or stripes streaming toward the camera: one tile per period.
- Orbits and spins: whole turns per period.
- Pulses, bobs, sways: `sin(2π·phase)`.
- Particle fields: each particle `i` has a seeded start and travels a whole wrap per period, so it
  leaves one edge as it enters the other.
- Counters that cycle wrap with a modulo, or they read "06 / 05" at the seam.

## Mascot or logo over the loop

Put the transparent PNG on its own lane (`place_media` on `"__top"`, `scale` ~0.5) and give it
`anim` keys whose times also divide `T` (a 3 s bob, a 6 s sway) so the composite still loops. Inspect
the cut-out over the loop's darkest ground at 100 %: halos show there; fix the picture, don't hide it.

## Check the seam

`imk_motion_render(project_id, scene_id, out_path)` to a `.webm`, `imk_media_link` it, and
`imk_media_frames(times=[0, T - 1/fps, T/2])`: the last frame must step into the first like any
other frame. A snap at the seam means a period that does not divide `T` or a fractional scroll: fix
the period; never crossfade the ends. Remove the review media afterwards.

## Placing loops

- Behind titles: loop on the bottom lane, `place_text` above it.
- Longer than `T`: place the same rendered media again end to end (it joins invisibly).
- Over footage: `imk_motion_place(..., transparent=true)` and leave the background clear.
