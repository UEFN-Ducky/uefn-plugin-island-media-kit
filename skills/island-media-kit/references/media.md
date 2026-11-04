---
description: "Island Media Kit media: linking recordings in place, ingest jobs, looking at frames, scene analysis, adding generated pictures, demo footage, projects, assets, team copies and housekeeping"
metadata:
  order: 6
  label: "Media, ingest, scene analysis, housekeeping"
  default_enabled: false
  load_condition: "Linking or importing a recording, video, picture or sound; ingest stuck; looking at footage frames; scene or cut analysis; deleting or cleaning projects or media"
---

# Media

- `imk_media_link(project_id, path)` links a local file in place (no copy, any size): mp4 mov
  webm avi wav mp3 flac ogg m4a png jpg jpeg webp → `item.id`, `item.ingest_job_id`. At most 16
  ingests queue at once ("Background media queue is full": wait, then link the rest).
- Poll `imk_media_ingest_get(job_id)` until `item.status == "completed"` (hash → metadata →
  thumbnails → waveform → proxy). `failed` or a stall → `imk_media_ingest_retry(project_id,
  media_id)`; a job orphaned by an app restart resumes on the next poll.
  `imk_media_get` then has `ingest_status: "ready"`, `duration`, `fps`, `w`, `h`, `has_alpha`.
- No recording yet? `imk_media_demo(project_id)` links three demo clips and a music bed.
- **Look at footage:** `imk_media_frames(project_id, media_id, count=8)` shows frames spread over a
  video (`times=[s,…]` for chosen seconds); each has a JPEG `path` for an image model.
- **A picture you made:** `imk_media_add_picture(project_id, name, path?)` adds your newest
  generated picture (or the file at `path`) as image media.
- **Scene analysis:** `imk_shots_start(project_id, media_id, threshold=0.3, start, end)` on the
  used window; poll `imk_shots_get(job_id)`; `result.cuts[]` (`seconds`, `score`). Save scene rows
  with `imk_media_put(fields={"scenes":[{"id":0,"start":a,"end":b,"tag":"Scene","score":50,
  "flag":null}]}, expected_revision)`. Only flagged rows block a ProRes master.
- Projects: `imk_project_list / get / rename / duplicate / delete / restore`; media:
  `imk_media_list / remove` (removing media removes its clips); assets: `imk_asset_list`,
  `imk_asset_remove` (unreferenced only).
- Data lives in plugin data (Local or one team; the panel shows one copy at a time). Linked media
  rows keep `source_stat` as decimal strings: never turn them into numbers.
- `imk_render_runtime_status` reports the managed FFmpeg; `imk_selftest` runs isolated checks.
  Workflow nodes: wire a JSON object into `arguments`; a zero-argument action needs
  `{"__invoke__": true}`.
