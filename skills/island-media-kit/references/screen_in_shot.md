---
description: "Island Media Kit screen in a shot: put the real app, game or website on a monitor, phone or TV inside an AI clip or a recording: a flat pink screen in the picture, colour key, corner pin, moving pictures on the screen, what to do when the camera moves"
metadata:
  order: 37
  label: "Real app or game on a screen in the shot"
  default_enabled: false
  load_condition: "Put a screenshot on a monitor in the video, app on a phone screen in a clip, screen replacement, magenta or pink screen, green screen monitor, corner pin a screen, real UI in an AI video"
---

# A real screen in the shot

A video model invents letters and buttons. So the clip gets an empty, bright pink screen, and the real app
or game goes under it. Whoever stands in front of the monitor stays in front.

## 1. A clip with a pink screen

- Start picture: "the monitor screen is one perfectly flat, uniform, solid bright magenta (#FF00FF)
  surface, no reflections, no content". Pink, not green: plants and grass stay as they are.
- Clip: "The monitor stays in place and its whole screen stays one perfectly flat, uniform, solid bright
  magenta colour from the first to the last frame, no reflections, no content. The camera is locked and does
  not move at all."
- Keep all four corners free: "never passes in front of the monitor".
- Nothing else in the picture may be pink or purple, or it turns see-through too.

## 2. Put the app in

The lower lane shows the app, the upper lane the clip with its pink taken away.

1. Link both files. Wait for `imk_media_ingest_get(job_id)` = `completed`.
2. `imk_media_frames(project_id, media_id, times=[0.5], width=1280)`: read the four corners of the pink
   area, and the pink itself. It is seldom exactly #FF00FF: ours were near `#f814ea`.
3. Corner moves are parts of the picture, counted from the picture's own corners. For a 1280 × 720 frame with
   the screen from (441, 56), (1150, 54), (1147, 421) to (441, 419): top left `441/1280, 56/720` = 0.344, 0.078;
   top right `(1150-1280)/1280, 54/720` = -0.102, 0.075; and so on. Go 2 pixels further out on every side.
4. One step for all of it (this call was tested as it stands):

```json
imk_edit_batch(project_id, sequence_id, base_revision=13, operation_id="screen-1", mode="commit", fps=24,
  commands=[
    {"op": "place_media", "media_id": "<app picture or video>", "time": 0, "track": "V1", "as": "app"},
    {"op": "clip_patch", "clip_id": "$app", "patch": {"start": 0, "in": 0, "out": 3}},
    {"op": "imk_clip_transform", "clip_ids": ["$app"],
     "corners": [[0.343, 0.076], [-0.1, 0.073], [-0.102, -0.413], [0.343, -0.416]]},
    {"op": "place_media", "media_id": "<clip>", "time": 0, "track": "__top", "as": "clip"},
    {"op": "clip_patch", "clip_id": "$clip", "patch": {"start": 0, "in": 1, "out": 4}},
    {"op": "imk_key_set", "clip_id": "$clip", "key": {"color": "#f814ea"}}])
```

5. Export at 480 and look at one frame: `imk_export_sequence`, then `imk_media_frames` of the linked file.

- **Shape:** a monitor is often wider (1.9 : 1) than a 16:9 picture. Take the app picture in the shape of the
  screen, or it looks stretched.
- **Pink edge left:** raise `tol` or `choke` a little. **Holes in the character:** lower `tol`. **Pink light on
  desk and keys:** `spill` stays at 100; a rest looks like light from the screen.
- **Too bright or too clean:** lower the app clip's `exp` a little; a real screen is darker than a window.

## 3. Something happens on the screen

The lower clip can be a video: a screen recording, or a motion scene (`motion`) made from two or three real
screenshots: empty, typed, answer. Uncover the later picture over the earlier one, line by line, and it
types. Time a click to the click in the clip: the loudest short sound in its track. Phones work the same.

Use real screenshots with example content. Never show names, keys, private chats or a customer's data.

## 4. The camera moves

A corner pin stands still. So, in this order:

1. Ask for a locked camera and add the movement in the kit: give both clips the **same** `anim`, for example
   `[{"t": 0, "scale": 1}, {"t": 3, "scale": 1.3, "x": -6, "y": 6, "ease": "inOut"}]`. They stay together
   to the pixel (tested). Keep `x` and `y` small enough that no edge shows: at scale 1.3 at most 15.
   A nested video takes no `anim`.
2. A very small push-in: cut the clip into pieces of about a second and pin each piece.
3. A real camera move: the corners have to be found again in every frame, which is a job for a script
   (Python with numpy: pink mask, a line along each side, four crossings, smoothed over about 11 frames).
   It took us 25 to 55 s for one clip once written. Offer it, do not promise it.
