---
description: "Island Media Kit: try many edits first, save them as one step and undo them as one (imk_edit_batch): scope, protected clips, captions and timers, review frames, stale revisions"
metadata:
  order: 16
  label: "Many edits as one step"
  default_enabled: false
  load_condition: "Changing a video that already exists, several edits that belong together, a dry run, keeping a timer or captions safe, undoing what the AI did, revision conflict"
---

# Many edits as one step

`imk_timeline_batch` saves step by step and is fine for a new, empty video. For a video the person
already works on use `imk_edit_batch`: it changes nothing until you commit, and it is one undo.

```json
imk_edit_batch(project_id="p1", sequence_id="s1", base_revision=42, operation_id="shortcut-pass-01",
  mode="dry_run", fps=60, scope={"startFrame": 180, "endFrameExclusive": 480},
  protect=["captions.manual", {"name": "hud.timer", "rect": [0.42, 0.03, 0.16, 0.07]}],
  commands=[
    {"op": "clip_patch", "clip_id": "car-07", "patch": {"anim": [
      {"t": 3, "scale": 1}, {"t": 3.5, "scale": 1.18, "ease": "inOut"},
      {"t": 6, "scale": 1.18}, {"t": 6.58, "scale": 1, "ease": "inOut"}]}},
    {"op": "split", "time": 7, "clip_ids": ["car-07"], "as": "b"},
    {"op": "effect", "clip_id": "$b", "preset_id": "bw"}],
  review_frames=[180, 210, 300, 360, 395, 479])
```

1. **Try.** Read the answer: `changes` (before and after of every field), `time_range`, `warnings`
   (new problems), `review` (what is on screen at those frames, with `source_time` for
   `imk_media_frames`; it is timeline data, not a rendered picture).
2. **Save.** The same call with `mode="commit"` and the same `operation_id`; `commands` can be left
   out. It saves exactly what was tried, as one revision and one Ctrl+Z step.
3. **Undo.** `imk_edit_batch_undo(project_id, operation_id)`, or without the id the latest one.
   Later edits to other clips stay. Do not use `imk_timeline_undo` for a batch.

- `op` is a timeline action (see `timeline`) with its payload fields, or a tool that edits the video,
  like `imk_captions_edit`, `imk_clip_transform`, `imk_clip_retime`, `imk_transition_set`, `imk_mask_set`
  or `imk_audio_set` (leave `project_id`, `sequence_id` and `expected_revision` out). Tools
  that only read, or render, track, pay or publish, are refused, and so are versions. Command times are seconds; only scope and review frames may be frames.
- `"as": "b"` names the clip a command makes, `"$b"` uses it. No snapping unless you ask for it.
- `protect`: `captions`, `captions.manual` (captions that were changed by hand or locked), `clip:<id>`,
  `track:<id>`, or a part of the footage's picture as `{name, rect: [x, y, width, height]}` from 0
  to 1, to keep a timer visible. Locked tracks are always protected.

| `code` | what to do |
| --- | --- |
| `outside_scope` | make the edit smaller, or ask the person for `needs_scope` |
| `protected` | read `problems`; for a hidden timer use `highest_scale`, crop less, or move the picture |
| `revision_conflict` | someone edited: read `changed_since`, decide if your edit still fits, try again with the new `base_revision` |
| `operation_changed` | other commands need another `operation_id` |
| `changed_since` (undo) | part of it was edited again: nothing was undone, tell the person |

Asking twice is safe: a saved `operation_id` answers its first result with `repeated: true`.
A project upgraded to a newer version goes back with `imk_project_version_restore(project_id,
version, expected_revision)`; everything edited since is undone, so ask first.
