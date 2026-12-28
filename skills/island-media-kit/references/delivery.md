---
description: "Island Media Kit deliveries: sourced rules per place (YouTube, Shorts, TikTok, Steam, Kick, Discover...), output presets, file size budgets, a delivery list per project and one call that makes the files, covers, captions and checklist for every place"
metadata:
  order: 20
  label: "Deliveries per place"
  default_enabled: false
  load_condition: "Which size, length or format a site wants, checking a file against a platform, file too big, frame rate or bitrate of a delivery, exporting for several places"
---

# Deliveries per place

1. `imk_delivery_places(place="")`: rules with their source link and the day they were checked.
   `confirmed: false` means read the source before you rely on it.
2. `imk_delivery_presets(preset="")`: size, format and codecs. `exportable: false` cannot be made yet.
3. `imk_delivery_rows(project_id, rows=[{"place": "youtube", "sequence_id": "s1", "kind": "mp4",
   "resolution": 1080, "fps": 60, "video_bitrate": 8000000}], texts={"title": "...", "description":
   "...", "tags": "..."})` keeps what the person wants delivered. The list replaces the old one; without
   `rows` it is read. Use the place ids from step 1. `fps` and `video_bitrate` (bits a second) are for
   MP4; left out, the file keeps the video's own rate and best quality.
4. `imk_delivery_export(project_id, places=[])` makes everything in the background: video, cover,
   captions, text, checks and a checklist, one folder per place. Name one place to make only that one
   again. It posts nothing.
5. `imk_delivery_status(project_id)` until every place is `succeeded` or `failed`. Read `findings`: `t` is
   the second on the timeline a finding is about. `stale: true` means the video changed since.
   `imk_delivery_stop(project_id, place="")` stops one place, or all.

- Too big: `imk_delivery_size(max_bytes, seconds, width, height, fps)` gives the bitrate that fits,
  or the longest cut that still looks good.
- A file from somewhere else: `imk_delivery_check(place, facts={"width": 1920, "height": 1080,
  "duration": 24, "fps": 60, "bytes": 48000000, "container": "mp4", "video_codec": "h264"})` with
  values measured from the file. What you leave out comes back as review, never as passed.
- A passed check is about the file. It never means the site accepted the video.
