---
description: "Island Media Kit colour grading: looks built from filters and clip colour fields (exp, con, sat, temp) plus look effects, still-testing a look on frames, matching shots, one look per section and naming looks"
metadata:
  order: 14
  label: "Colour grading and looks"
  default_enabled: false
  load_condition: "Colour grade, color correction, cinematic look, warm or cool look, noir, matching shots, day-for-night, film look"
---

# Colour grading

A grade is the same numbers on every clip of a section: a filter preset, the clip colour fields and
at most one look effect. Nothing generative touches the pixels, so it is exact and undoable.

## The tools

- Filter presets (`imk_timeline_filter {"clip_id","preset_id"}`): `vivid`, `warm`, `cool`, `punch`,
  `fade`, `mono`, `bright`, `cinema`, `bleach`, `noir`, `dream`, `orig`.
- Clip fields (`clip_patch`): `exp` (exposure), `con` (contrast), `sat` (saturation), `temp`
  (warm/cool). Small moves: start at ±0.1 and look.
- Look effects (`effect`): `filmic`, `vignette`, `grain`, `letterbox`, `glow`, `bw`, `vhs`,
  `vapor`. One per clip, it replaces a camera effect, so grade on a clip that does not need `punch`.

## Starting looks

| Look | Build |
| --- | --- |
| Cinematic | `cinema` filter, `con` +0.1, `sat` −0.1, `effect: letterbox` |
| Warm sunset | `warm` filter, `temp` +0.15, `exp` +0.05 |
| Night / day-for-night | `cool` filter, `exp` −0.3, `sat` −0.3, `effect: vignette` |
| Gritty | `bleach` filter, `con` +0.15, `effect: grain` |
| Noir | `noir` filter, `con` +0.2, `effect: vignette` |
| Dreamy | `dream` filter, `exp` +0.1, `effect: glow` |
| Retro tape | `fade` filter, `effect: vhs` |

These are starting points: Fortnite footage is already bright and saturated, so cut `sat` and `con`
by about a third compared with a camera recording.

## Steps

1. **Look at the source:** `imk_media_frames(project_id, media_id, count=4)`. Note whether it is
   already graded, where the light comes from, the key colours (skins, the island's signature
   colour).
2. **Still test first:** apply the look to one clip, export a short 480 `webm` of just that range
   (`range_in`/`range_out`), link it and read two frames. Nothing clips to white, skins stay
   believable, the island's signature colour survives.
3. **One look per section**, the same numbers on every clip in it (`imk_timeline_batch` with one
   `imk_timeline_filter` / `clip_patch` step per clip). A look changes only on a section change.
4. **Match shots:** if one clip looks off next to its neighbours, fix it with `exp`/`temp` only;
   don't give it its own look.
5. Remove the review media, then export (`export`).

## Common mistakes

- A different look on every clip: it reads as a mistake, not a style.
- Grading before reframing for another ratio: reframe first (`formats`).
- Naming looks after films or film-stock brands: use descriptive names ("Scorched Desert").
- Grading alone: show the person two or three looks on one frame and iterate on what they pick.
