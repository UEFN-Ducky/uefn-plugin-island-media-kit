---
description: "Island Media Kit: cut out a shape, blur a name, green screen, steady a shaky shot, remove noise, follow a target and let a blur, text or zoom stick to it"
metadata:
  order: 29
  label: "Masks, green screen, tracking"
  default_enabled: false
  load_condition: "Hiding a player name or face, blur or pixelate an area, round facecam, green screen, chroma key, shaky footage, noise or flicker, following something, text that sticks to a player"
---

# Masks, green screen, tracking

Places are shares of the clip's own picture: `x`, `y` is the centre, 0 to 1. Times are seconds in the
SOURCE file, not on the timeline.

## Shapes

`imk_mask_set(project_id, clip_id, mask={"shape": "ellipse", "use": "cut", "x": 0.5, "y": 0.5, "w":
0.4, "h": 0.7, "feather": 2}, sequence_id)`

- `shape`: `rect`, `ellipse`, `polygon`, `pen` (with `points`). `use`: `cut`, `blur`, `pixelate`, `dim`
  (`amount` in percent). `mode`: `add`, `subtract`, `intersect`. Also `invert`, `opacity`, `round`.
- `keys=[{"t": 3, "x": 0.5}, {"t": 5, "x": 0.7}]` moves it.
- With the `id` of a mask you change that one; `remove=<id>` takes it away.

## Green screen and cleaning

- `imk_key_set(project_id, clip_id, key={"color": "#00ff00"})`. The clip under it shows through. Holes in
  the person: lower `tol` (usually 35). Green left over: raise it, or `choke` (10). `soft` (15) is the
  edge, `spill` (100) the green shine. An app on a pink monitor in the shot: `screen_in_shot`. `"type": "luma"` takes dark pixels away. An empty `key` takes it off.
- `imk_clean_set(project_id, clip_id, settings={"denoise": 30, "deflicker": 20, "sharpen": 10})`.
- Shaky shot: `imk_track_start(project_id, clip_id, what="camera")`, wait until it is `completed`, then
  `imk_clean_set(..., settings={"strength": 60})`.

## Follow a target

1. `imk_track_start(project_id, clip_id, box={"x": 0.4, "y": 0.5, "w": 0.1, "h": 0.2}, time_s=3,
   name="Driver")`. Look at a frame first (`imk_media_frames`) to place the box. `kind="point"` follows
   only the place, `area` also the size.
2. `imk_track_status(job_id)` until `completed`. `item.id` is the target, `lost` are the seconds where
   it was not seen. `imk_track_cancel(job_id)` stops it.
3. Correct lost places: `imk_track_fix(project_id, clip_id, item_id, time_s, x, y)`, then
   `imk_track_start(..., item_id=..., time_s=...)` goes on from there. `accept=true` says the target
   really is not in the picture there. `remove=true` drops the target.
4. `imk_track_attach(project_id, clip_id, item_id, to=...)`:
   - `blur` or `pixelate` hides it.
   - `clip` lets the text, arrow or picture `follower_id` move along; `offset=[0, -12]` puts it above.
   - `zoom` keeps it in the middle, `amount` 100 to 500 percent.
   - `none` lets go.

A blur for privacy stops the export while its target is lost. `imk_mask_check(project_id, sequence_id)`
lists those places before you export. Never use `accept=true` on a name or face without looking at the
frames: it would be shown in public.

Tracking runs on its own and can't be part of `imk_edit_batch`; the other tools here can.
