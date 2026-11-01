---
name: island-media-kit
description: "Make Fortnite island trailers, gameplay videos and Discover artwork from the user's own recordings with the imk_* tools: link a video in place, wait for processing, cut a 15–30 s trailer by hand or with the Auto Trailer planner (brief + footage → hook, features, montage, end card → built timeline), analyse scenes, export MP4 / WebM / ProRes MOV, and hand back a real file."
---

# Island Media Kit

Everything the Island Media Kit panel does is also an `imk_*` tool (same names as
panel RPCs and `island-media-kit.<name>` workflow nodes). Call `imk_action_catalog`
for the exact live signature of any action. Every action returns a dict; `ok:false`
is a failure and `code` says why. A queued job is not a finished file.

**Find before you make:** the person names a project or video they have ("the
promo") → `ducky_find("promo")` first: it searches every copy they can open (Local and
their teams) and a saved export comes back with its file `path`, which plays in the chat.
Inside one project: `imk_project_list(query=…)` → `imk_media_list(project_id, query=…)`
(these see only the copy the plugin shows). Never generate or pay for something they have.

## What a trailer is (Epic's published rules)

Discover trailer and gameplay video: 15–30 seconds, 16:9, native source frame
rate, real gameplay with in-game UI, no text/title/end slates, no outside music or
voice. Epic's documented upload format is **MOV · ProRes 422 HQ · uncompressed
stereo audio** (`kind="prores"`). General-audience rules are manual attestations
(`imk_timeline_attest`); scene analysis is visual cut detection only and never
judges content. `kind="mp4"` (H.264 + AAC, same timeline) is for sharing anywhere
(social, Discord, a quick look); `kind="webm"` is a review copy.

## Recipe: from a recording to an exported trailer

1. **Project**: `imk_project_create(name)` → `item.id` (`pid`) and `item.revision`.
   Read the current revision before every mutation (`imk_project_get`); pass it as
   `expected_revision`. On `revision_conflict`, re-read and apply again.
2. **Link the video in place** (no copy, any size):
   `imk_media_link(project_id=pid, path="C:\\...\\capture.mp4")` → `item.id`
   (`media_id`), `item.ingest_job_id`. Extensions: mp4 mov webm avi wav mp3 flac
   ogg m4a png jpg jpeg webp. Local scope only.
   No recording yet? `imk_media_demo(project_id=pid)` links three rendered 1080p demo clips and a music bed (real files, same processing and export path).
3. **Wait for processing**: poll `imk_media_ingest_get(job_id)` every 1–2 s until
   `item.status == "completed"` (stages: hash → metadata → thumbnails → waveform →
   proxy; `progress` is 0..1). A multi-hour 1080p60 capture hashes in ~1–2 min and
   then needs the 720p proxy encode (hardware H.264 when the PC has it). `failed`
   or a stall → `imk_media_ingest_retry(project_id, media_id)`; a job orphaned by an
   app restart resumes by itself on the next poll.
   `imk_media_get` then shows `ingest_status: "ready"`, `duration`, `fps`, `w`, `h`.
4. **Sequence**: a new project has `Trailer 1` (mode trailer) and `Gameplay 1`.
   `imk_timeline_get(project_id, sequence_id)` reads clips; `imk_project_get`
   `.item.video.seqs[]` lists sequences (`id`, `name`, `vMode`).
   `imk_sequence_new(project_id, payload={"mode":"trailer"}, expected_revision)`;
   `imk_sequence_rename(project_id, payload={"sequence_id":..., "name":...}, expected_revision)`
   (without `sequence_id` it renames the open sequence).
   The open panel merges every change you make without reloading and lists it in its
   History as an "AI:" step; the person can undo it with Ctrl+Z.
5. **Place and trim** (all take `project_id, sequence_id, payload, expected_revision`):
   - `imk_timeline_place_media(payload={"media_id":..., "append":true})` adds the
     whole source at the end of the main track; `{"media_id":...,"time":12.5,
     "track":"V1"}` places at a time.
   - `imk_timeline_clip_patch(payload={"clip_id":..., "patch":{"in":40,"out":58}})`
     sets source in/out seconds (also `start`, `speed`, `volume`, `fadeIn`,
     `fadeOut`, `scale`, `x`, `y`, `effect`, `trans`, `transDur`, `muted`).
   - `imk_timeline_split(payload={"time":t})`, `imk_timeline_delete(payload=
     {"clip_ids":[...],"ripple":true})`, `imk_timeline_move(payload={"clip_ids":[...],
     "delta":-2})`, `imk_timeline_trim_left/right(payload={"clip_id":...,"delta":1.5})`.
   - `imk_timeline_effect / _transition / _filter(payload={"clip_id":...,"preset_id":...})`;
     presets via `imk_edit_presets`. Transitions (`trans`, blend length `transDur` 0.1–2 s)
     belong to the clip they lead INTO; on the first clip they are the intro from black.
     Pixelate is a pixel dissolve. Outros: `imk_timeline_clip_patch(patch={"transOut":
     "dipBlack|dipWhite|cross|pixelate","transOutDur":0.8})` on the last clip.
   - `imk_timeline_place_text(payload={"preset_id":"title","time":0})` (text is
     allowed for MP4/WebM shares; Epic's Discover trailer forbids text overlays).
   - Export range: `imk_timeline_range_in(payload={"time":a})`,
     `imk_timeline_range_out(payload={"time":b})`, `imk_timeline_range_clear`.
     Trailer length check is 15–30 s of the in→out range (or the whole timeline).
   - Mode/aspect: `imk_timeline_mode(payload={"value":"trailer"|"gameplay"})`,
     `imk_timeline_aspect(payload={"value":"16:9"})` (9:16, 1:1, 4:5 for social).
   - **Lanes**: `"track":"__top"` makes a new lane above the others (`"__bottom"` below);
     later clips name that lane by its id. Clips on one lane never overlap, so things on
     screen at the same time (several pictures, a picture and a title) go on their own lanes.
     Picture clips are 5 s by default: patch `out`; `x`/`y` move them in % of the frame
     (−50..50), `scale` 0.25..3.
   - **Many edits at once**: `imk_timeline_batch(project_id, sequence_id, steps=[{action,
     payload, context}, ...])` runs `imk_timeline_apply` actions in order and answers with only
     `ok`, `revision`, `made` (clip ids per step) and `tracks`; in a payload `"$N"` is the clip
     step N made and `"$N.track"` its lane. Use it instead of one call per clip.
5a. **Motion graphics** (promos, titles, any video, not only Fortnite): `imk_motion_generate(
   project_id, template|html, params, name)` keeps a `.motion.html` scene (`render(t, ctx, w, h)`
   on `<canvas id="stage">`, `<meta name="motion:duration|bpm|size">`, nothing from outside;
   pictures only as inline `data:` URIs). `imk_motion_place(project_id, scene_id, sequence_id,
   at)` renders it frame-exact and puts it on the main track; it works with the Media Kit tab
   hidden (headless Edge draws the frames) and renders one scene at a time. Change a scene with
   `imk_motion_edit` and place it again. Keep words out of the scene and put them in text clips,
   so the person can retype them on the timeline.
6. **Scene analysis** (optional, bounded): `imk_shots_start(project_id, media_id,
   threshold=0.3, start=in_seconds, end=out_seconds)` on the used window of a long
   capture; poll `imk_shots_get(job_id)` until `completed`; `result.cuts[]` gives
   `seconds`/`score`. Save derived scene rows with `imk_media_put(fields={"scenes":
   [{"id":0,"start":a,"end":b,"tag":"Scene","score":50,"flag":null}, ...]},
   expected_revision)` (the row keeps its asset). Only rows with a `flag` block a
   ProRes master. Continuous gameplay with no hard cuts yields one scene per clip;
   the Auto Trailer planner slices long scenes into 3 s moments by itself.
   **Look at the footage**: `imk_media_frames(project_id, media_id, count=8)` shows you frames
   spread over a video (`times=[s, ...]` for chosen source seconds); each frame also has its
   JPEG `path`, a reference for an image model. **A picture you made** (your own image
   generation or Ducky's image tools): `imk_media_add_picture(project_id, name="End card
   picture")` adds the newest one (or the file at `path`) as an image media row; its `item.id`
   is the `logo_media_id` of the end card.
6a. **Voice-over** (many short lines per video, each at its own time): `imk_voices()` lists the
   voices Ducky's AI speaks with (Windows voices on this PC and plugin voices such as ElevenLabs;
   ids like `windows:Microsoft David` or `plugin:<plugin>:<voice>`). A voice-over line is an
   audio media row that keeps its words: `vo={"text","voice","source":"tts"|"mic"}`; it plays
   on the sequence's **voice-over track** (the lane with `vo: true`, made right under the main
   track when missing). One call per line:
   `imk_voiceover_generate(project_id, text, voice, sequence_id, at=seconds)` speaks the line,
   stores it and puts it at `at` seconds on the voice-over track (`item` is the media row,
   `placed.clip_id/start`); `sequence_id` without `at` appends it after the last line; neither
   only stores it. A line that would talk over the one before starts when that one ends.
   Keep a line to what fits its moment (about 2.5 words a second). Fix a line with
   `imk_voiceover_update(project_id, media_id, text, voice)`: new audio, same row; its clips in
   every video keep their start and take the new length. A microphone take is
   `imk_voiceover_save(project_id, b64, mime, text, sequence_id, at)`. Move or delete line clips
   with the timeline tools (step 5); `imk_media_remove` deletes a line and its clips. Lines say
   only what the island really has (General Audience).
6b. **Generate video** (the wizard's engine; one call to plan, one to build). For a Discover
   gameplay video set `brief.video_type="gameplay_video"` (and optionally `gameplay_media_id`,
   `gameplay_start`): the plan is one unedited take from the lobby, no text or added sound.
   `imk_trailer_build(..., new_sequence=true, name=...)` creates the trailer or gameplay video
   first and builds into it, so nothing is created before the plan is accepted.
   Trailer details:
   `imk_trailer_plan(project_id, sequence_id, brief, target=24, seed=1, media_ids=[...])`
   with `brief={"title":..,"idea":..,"island_code":"1234-5678-9012","style":{"type":
   "gameplay|cinematic|short","mood":"hype|chill|epic|funny","look":"vibrant|cinema|
   warm|night|noir|dream|original"},"logo_media_id":<image media or null>,
   "music_media_id":<audio media or null>}` returns `item.sections[]` (hook, f1..f3,
   montage, end) each with `length`, `cut_every`, `energy`, `transition`, `text` and
   `shots[]` `{media_id,in,out,use}` picked from the scene rows (flagged and lobby/
   idle scenes skipped; `item.unanalysed` lists media that still need step 6). Edit
   anything and pass it back as `draft` to validate; another `seed` re-picks; the
   plan is stored per sequence (`imk_trailer_get`). `imk_trailer_build(project_id,
   sequence_id, expected_revision)` lays it out: shots on the main track with the
   look and energy effects, section text on an overlay lane, the end card (title,
   island code, logo), music with a fade. It replaces the sequence's clips in one
   undo step; then export as in step 8.
   AI voice-over: set `brief.ai_voiceover=true` and `brief.voice=<voice id>`; the plan then
   carries `item.voiceover=[{id,section_id,text,at,voice}]` (`at` = seconds from the video
   start; built-in lines say the title over the hook, one selling point per feature from
   `brief.features` or the idea, nothing over the montage, the title and island code over the
   end card). Rewrite the lines to fit the sections' lengths and pass the plan back as `draft`
   (an empty list keeps the video silent). `imk_trailer_build` speaks every line (a line whose
   words and voice were already spoken is reused), places each at its `at` on the voice-over
   track and ducks the music under it. `brief.voice_media_id` still lays one whole recording.
7. **Attest** (ProRes master only): trailer rules 0..4, gameplay rules 0..3:
   `imk_timeline_attest(payload={"index":i,"value":true})` for every index, only
   after the user confirmed them. `imk_render_config(project_id, sequence_id, kind)`
   returns `readiness.checks` (`length_15_30`, `project_16_9`, `sources_16_9`,
   `no_ga_flagged_moments`, `manual_rules`).
8. **Export**: `imk_export_sequence(project_id, sequence_id, kind, expected_revision,
   wait_seconds=240, resolution=1080, save_to="default")` (`save_to`: "default" copies the
   finished file into the export folder, a full path copies it there, "" keeps it in the cache;
   `imk_export_folder(folder)` reads or sets the export folder, `imk_export_save(job_id, folder)`
   copies a finished job, `imk_export_reveal(path)` opens Explorer at it) (`resolution` = short side in lines: 480, 720,
   1080, 1440 or 2160; 0 = the format default, 1080 for mp4/prores, 720 for webm; Epic's
   Discover master is 1920×1080) creates the frozen job, starts the background ffmpeg render on
   the original file and waits at most 240 s per call. While `status` is `running`,
   call it again with `job_id` (and the same `wait_seconds`) until it is terminal.
   `status=="succeeded"` → `files[0].manifest.
   local_output_path` is the finished file on this PC (also `imk_asset_get(asset_id,
   index)` streams the verified bytes in 8 MiB chunks). Progress while waiting:
   `imk_render_get(job_id)` → `progress` 0..100, `phase`; cancel with
   `imk_render_cancel`. Mixed source frame rates refuse native-FPS kinds (mp4,
   prores); use one source rate per sequence.
   Dip-to-black/white transitions and text clips need `render_context`. From tools,
   pass a colors-only context for a text-free sequence:
   `{"version":1,"colors":{"bg":[10,10,12,1],"fg-inverse":[255,255,255,1],"amber":[255,176,0,1],
   "blue":[60,140,255,1],"green":[60,200,120,1],"red":[230,70,70,1],"border-light":[60,60,70,1]},
   "fonts":[],"text_metrics":[]}`. With text clips the backend fills the bundled font
   rows and measures every line itself, so the same colors-only context exports a
   built Auto Trailer from tools.
9. **Report** the output path, duration, codec and the checks that are still
   manual. Never say a trailer passed GA review; the user confirms the rules.

## Artwork (Discover thumbnails, logo, lobby)

`imk_artwork_source(project_id, asset_id, name, expected_revision)` after
uploading a key art image with `imk_asset_begin/putchunk/commit`; then
`imk_artwork_box`, `imk_artwork_layout`, `imk_artwork_adjust`, `imk_artwork_render`
(the panel renders the canvases), `imk_artwork_exports(project_id, variant)` lists the
six verified files (landscape/portrait art-only and art+logo, logo 1440×608 PNG,
lobby 2048×1024). `imk_artwork_materialize` turns an artwork into linked media for
a video. A/B: `imk_variant_switch`, `imk_variant_remove_b`. Gateway image generation:
`imk_gateway_capabilities`, `imk_gateway_generate(..., confirm_spend=True)` only with
the user's explicit spend approval. `imk_submission_readiness(project_id)` reports what
Epic requires versus what is verified: from Oct 22 2026 an island can't be published or
updated without the landscape and portrait thumbnails and the logo; the trailer and
the gameplay video are optional (a Discover feature request needs the gameplay video). `imk_rules_get` returns the rule text.

**Make the key art say this island, not any island** (from unslop by @heydamir, CC BY 4.0;
full recipe: `skill_read_subskill("agent-skills", "unslop_visuals")`):

- Write the subject as one plain sentence from the island's world before generating
  (`a hover-cart skidding through a flooded neon street at dusk`). Can't say it in one
  sentence: it isn't clear yet.
- One subject, one style, one light. No glossy orbs, nebulas, floating cubes, glowing
  circuits or a collage of everything in the game.
- Leave calm space where the logo sits (`imk_artwork_layout`), and ask the model for
  that composition (`subject on the right half, calm space on the left`).
- The prompt ends with: no text, no letters, no logos, no UI, no watermark. The logo
  and title are their own layer, never baked into the art.
- Show the prompt, model and size and get the spend approval before each generation;
  judge one result against the sentence before changing the prompt, never reroll blind.

## Projects, assets, housekeeping

`imk_project_list / get / rename / duplicate / delete(project_id, expected_revision)
/ restore`. `imk_media_list / remove`. `imk_asset_list(project_id)`, `imk_asset_remove`
(unreferenced only). Tests and experiments must delete the projects they create.
`imk_render_runtime_status` reports the managed ffmpeg (ProRes, H.264 encoders);
`imk_render_runtime_install(confirm=True)` only on request. `imk_selftest` runs
isolated checks. Workflow nodes: wire a JSON object into `arguments` (or typed pins);
a zero-argument action needs `{"__invoke__": true}`; empty inputs do nothing.

## Contract notes

Data lives in plugin data (Local or one team). Project docs reference assets;
bytes travel as 8 MiB verified chunks or stay linked in place. Linked media rows
carry `source_stat` as decimal strings; never coerce them to numbers. Core records
every mutation with an inverse changeset and emits `imk_project_changed` /
`imk_job_changed`. `imk_timeline_*` actions also accept `context`
(`{"tNow","selection","snap","ripple","pps"}`) mirroring panel state.

## Registered actions (129)

`imk_action_catalog` is authoritative. Names: imk_action_catalog, imk_artwork_adjust,
imk_artwork_box, imk_artwork_clear, imk_artwork_complete, imk_artwork_execute,
imk_artwork_exports, imk_artwork_get, imk_artwork_job_get, imk_artwork_job_restore,
imk_artwork_layout, imk_artwork_materialize, imk_artwork_overlay, imk_artwork_override,
imk_artwork_render, imk_artwork_runtime, imk_artwork_source, imk_artwork_specs,
imk_artwork_variant, imk_asset_begin, imk_asset_commit, imk_asset_get, imk_asset_list,
imk_asset_putchunk, imk_asset_remove, imk_asset_undo, imk_edit_presets,
imk_export_folder, imk_export_reveal, imk_export_save, imk_export_sequence, imk_gateway_capabilities, imk_gateway_generate,
imk_gateway_operation, imk_golden_get, imk_golden_request, imk_media_get,
imk_media_demo, imk_media_ingest_get, imk_media_ingest_retry, imk_media_add_picture, imk_media_frames, imk_media_link, imk_media_list,
imk_media_probe, imk_media_put, imk_media_remove, imk_policy_attest,
imk_project_create, imk_project_delete, imk_project_duplicate, imk_project_get,
imk_project_list, imk_project_rename, imk_project_restore, imk_project_save,
imk_qa_get, imk_qa_request, imk_render_background_start, imk_render_cancel,
imk_render_claim, imk_render_complete, imk_render_config, imk_render_create,
imk_render_fail, imk_render_get, imk_render_list, imk_render_native_execute,
imk_render_progress, imk_render_recover, imk_render_restore,
imk_render_runtime_install, imk_render_runtime_status, imk_render_source_decode,
imk_render_source_get, imk_render_source_url, imk_rules_get, imk_selftest,
imk_sequence_apply, imk_sequence_delete, imk_sequence_new, imk_sequence_rename,
imk_sequence_switch, imk_sequence_tag, imk_shots_cancel, imk_shots_get,
imk_shots_start, imk_submission_readiness, imk_timeline_apply, imk_timeline_aspect,
imk_timeline_attest, imk_timeline_clip_patch, imk_timeline_close_gap,
imk_timeline_delete, imk_timeline_duplicate, imk_timeline_effect,
imk_timeline_filter, imk_timeline_get, imk_timeline_history_clear,
imk_timeline_marker_add, imk_timeline_marker_remove, imk_timeline_mode,
imk_timeline_move, imk_timeline_navigation, imk_timeline_place_media,
imk_timeline_place_text, imk_timeline_preview, imk_timeline_range_clear,
imk_timeline_range_in, imk_timeline_range_out, imk_timeline_redo,
imk_timeline_remove_media, imk_timeline_selection, imk_timeline_split,
imk_timeline_target, imk_timeline_track_toggle, imk_timeline_transition,
imk_timeline_trim_left, imk_timeline_trim_right, imk_timeline_undo, imk_trailer_build, imk_trailer_get, imk_trailer_plan,
imk_variant_get, imk_variant_remove_b, imk_variant_switch, imk_voiceover_generate,
imk_voiceover_save, imk_voiceover_update, imk_voices.
