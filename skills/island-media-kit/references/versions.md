---
description: "Island Media Kit versions: one main video with vertical, square or translated versions that follow its edits, automatic framing that keeps the player and the timer in the picture"
metadata:
  order: 30
  label: "Versions and automatic framing"
  default_enabled: false
  load_condition: "Vertical or square version of a finished video, another language of a video, keep versions up to date after an edit, automatic crop that follows the action, timer cut off in 9:16"
---

# Versions and automatic framing

A version follows its main video: edit the main video once, then bring the change to all of them.

1. `imk_version_create(project_id, sequence_id, format="9:16", language="", name="",
   expected_revision=42)`. Formats: `16:9`, `9:16`, `1:1`, `4:5`.
2. Mark what must stay visible, in the main video: `imk_frame_keep(project_id, sequence_id, clip_id,
   name="timer", box=[0.42, 0.03, 0.16, 0.07], time=3, expected_revision=43)`. The box is left, top,
   width, height as shares of the source picture; `time` is seconds in the source. Call it again with
   another time when it moves. `hard=false` is nice to have, `remove=true` takes it away.
3. `imk_version_reframe(project_id, version_id, layout="auto", preview=true)`, read `problems`, then the
   same without `preview` and with `expected_revision`. Layouts: `crop` (moves along), `split` (two
   parts under each other), `inset` (a small part on top), `full` (the whole picture over a soft copy).
   Without marked boxes the crop follows what moves; `follow=false` keeps the middle.
4. `imk_version_check(project_id, version_id)` looks at every frame. Export only when `problems` is empty,
   or tell the person what leaves the picture and when.

## After an edit of the main video

- `imk_versions_get(project_id, sequence_id)`: the versions and how many changes wait.
- `imk_version_preview(project_id, sequence_id)`: what an update would do; nothing is saved.
- `imk_version_apply(project_id, sequence_id, version_ids=[...], parts=["cuts"], expected_revision=50)`:
  brings it over as one edit. Its own edits stay. A `conflict` was changed on both sides and stays open
  unless `resolve` is `main` or `mine`: ask the person, don't pick for them.
- `imk_version_state(project_id, version_id, states={"titles": "locked", "crop": "override"},
  expected_revision=51)`. Parts: `cuts`, `crop`, `titles`, `captions`, `sound`, `look`. States: `follow`,
  `override` (keeps its own), `locked`.

A version in another language keeps its own titles and captions; translate them there (see `captions`).
For a layout made by hand and safe areas see `formats`.
