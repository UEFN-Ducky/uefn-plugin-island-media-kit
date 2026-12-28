---
description: "Island Media Kit recording: record the screen, a window, UEFN or Fortnite, keep a replay buffer, find old recordings, bring back a take after a crash, recording settings and cleanup"
metadata:
  order: 31
  label: "Recording and replays"
  default_enabled: false
  load_condition: "Recording gameplay, the screen or a window, saving the last seconds, where a recording is, a recording lost after a crash, disk full of recordings, recording quality"
---

# Recording and replays

Record only when the person asked for it. A recording shows everything on that screen or window, and
`mic` hears the room: say what you will record and with which sound before you start.

1. `imk_record_start(mode="record", target="fortnite", audio="app+mic", max_seconds=120,
   project_id="p1")` → `record.id`.
   - `target`: `screen`, `uefn`, `fortnite`, or `window` with `title`.
   - `audio`: `auto` (the window's own sound), `none`, or `app`, `desktop` and `mic` joined by `+`.
   - What you leave out comes from the saved settings. `max_seconds=0` records until it is stopped.
2. `imk_record_stop(record_id)` ends it and adds it to its project.
3. `imk_record_list()` shows what runs. Stop what you started.

**Replay:** `imk_record_start(mode="replay", target="fortnite", replay_seconds=60)` keeps only the last
seconds. `imk_record_save_replay(record_id, seconds=30, project_id="p1")` saves them and goes on.
`short: true` means the buffer did not hold that much yet. `imk_record_stop` ends the buffer and saves
the end once more.

## Old recordings

- `imk_record_library()` lists every take on this PC with size, length and state. `action="import",
  record_ids=[...], project_id="p1"` adds takes to a project, never twice. `pin` and `unpin` keep a take
  from being cleaned up.
- `state: "recoverable"` was left by a crash: `imk_record_recover(record_id="", project_id="")`
  finishes it and adds it to its project.
- Disk full: `imk_record_library(action="cleanup")` shows what would be deleted and why the rest stays.
  Show that to the person. `confirm=true` deletes the files for good, so only after their yes.

## Settings

`imk_record_settings()` reads them, with the ranges. Give only what changes: `fps` (up to 60), `height`
(0 = as captured), `quality` (`low`, `standard`, `high`, `max`), `encoder`, `cursor`, `countdown`,
`audio`, `folder`, `split_minutes`, `split_mb`, `keep_days`, `keep_gb`, `project_id`. They hold for the
person's own recordings too: for one take pass the values to `imk_record_start` instead.
