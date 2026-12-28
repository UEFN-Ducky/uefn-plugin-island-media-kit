---
description: "Island Media Kit: crop, stretch, slant or corner-pin a clip, set the point it turns around, and line clips up on the frame"
metadata:
  order: 23
  label: "Crop, stretch, line up"
  default_enabled: false
  load_condition: "Cropping a clip, wider or higher only, skew, corner pin, a screen replacement, anchor point, aligning or spreading clips on the frame"
---

# Crop, stretch, line up

Position, size and rotation are clip fields (`x`, `y`, `scale`, `rot`, see `timeline`). The rest:

```json
imk_clip_transform(project_id="p1", sequence_id="s1", clip_ids=["c1", "c2"],
  crop={"l": 0.1, "r": 0.1}, width=1.2, anchor=[0.5, 1], skew=[8, 0])
```

- `crop` cuts edges off: `l`, `t`, `r`, `b`, 0.1 is 10 % of the picture. Sides you leave out stay.
- `width`, `height`: 0.01 to 10, 1 is as filmed.
- `anchor`: `[x, y]` from 0 to 1, the point it turns and grows around. The picture itself stays put.
- `skew`: degrees, -75 to 75.
- `corners`: how far each corner moves, in parts of the picture, in the order top left, top right,
  bottom right, bottom left. To lay a clip on a screen in the shot, move all four.
- `reset=true` puts all of these back first.

Several clips in one call take the same change. Titles are not cropped or stretched.

`imk_clip_align(project_id, clip_ids, to, sequence_id)` lines clips up on the frame, as they look
after crop, rotation and size. `to`: `left`, `center`, `right`, `top`, `middle`, `bottom`; `spread_x`
or `spread_y` puts equal distances between three or more clips, and the outer two stay.

In `imk_edit_batch` both work as `op`: `{"op": "clip.transform", "clip_ids": ["c1"], "crop": {"l": 0.1}}`.
