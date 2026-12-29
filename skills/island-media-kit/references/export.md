---
description: "Island Media Kit export: MP4, WebM and ProRes MOV, resolution, save folder, render context for titles and dips, readiness checks, polling a running export"
metadata:
  order: 4
  label: "Export"
  default_enabled: false
  load_condition: "Exporting, rendering or saving a video file, MP4, ProRes, WebM, resolution, export folder, export errors"
---

# Export

`imk_export_sequence(project_id, sequence_id, kind, expected_revision, wait_seconds=100,
resolution=1080, save_to="default")` freezes the timeline, renders the original files in the
background and waits at most `wait_seconds` (100 is the most one call may take). While `status` is `running`, call it again with
`job_id` and the same `wait_seconds`. `succeeded` → `files[0].manifest.local_output_path` (cache)
and `saved.path` (the copy in the export folder).

- `kind`: `mp4` (H.264 + AAC, share anywhere), `prores` (MOV ProRes 422 HQ + PCM, Epic's
  Discover master), `webm` (VP9 review copy).
- `resolution`: short side 480, 720, 1080, 1440 or 2160 (0 = format default).
- `save_to`: `"default"` (the export folder), a full folder path, or `""` (cache only).
  `imk_export_folder(folder)` reads or sets it; `imk_export_save(job_id, folder)` copies a finished
  job; `imk_export_reveal(path)` opens Explorer at it.
- Progress: `imk_render_get(job_id)` → `progress` 0..100, `phase`; `imk_render_cancel(job_id)`.
- Titles and dip transitions need `render_context`; from tools pass colours only (the backend
  measures text with the bundled fonts):
  `{"version":1,"colors":{"bg":[10,10,12,1],"fg-inverse":[255,255,255,1],"amber":[255,176,0,1],
  "blue":[60,140,255,1],"green":[60,200,120,1],"red":[230,70,70,1],"border-light":[60,60,70,1]},
  "fonts":[],"text_metrics":[]}` (no other colour keys).
- Frame rate: the video's own. Recordings with different rates stay in sync in MP4 and WebM; ProRes for
  Epic refuses a mix. `imk_video_rate(project_id, sequence_id)` says which rate it is and sets another
  (see `retime`).
- For one export only: `fps` 1 to 240 (not for `prores`) and `video_bitrate` in bits a second (`mp4` only),
  both 0 when left out. For several places at once: `imk_delivery_rows`, then `imk_delivery_export`
  (see `delivery`).
- Before an export with blurred names: `imk_mask_check` (see `masks`).
- Transparent layers (WebM with alpha,
  ProRes 4444, PNG) keep their transparency.
- `imk_render_config(project_id, sequence_id, kind)` → `readiness.checks`.
