---
name: island-media-kit
description: "Make any video in Island Media Kit with the imk_* tools: AI films from an idea (cartoon or realistic clips made from pictures, camera moves, effects, one voice, music), product and social ads, Fortnite trailers and gameplay videos from recordings, promos, explainers and motion-graphics reels with code-drawn animated overlays, keyframed motion, transitions, effects, masks and tracking, titles, music, sound effects, voice-over and a mixer, exported to MP4 / WebM / ProRes MOV; versions per format, screen recording and live streaming; plus Discover thumbnails, logo and lobby art."
---

# Island Media Kit

Every panel action is an `imk_*` tool (same names as panel RPCs and `island-media-kit.<name>`
workflow nodes). `imk_action_catalog(action=...)` gives any exact signature. Every tool returns a
dict; `ok:false` is a failure and `code` says why. A queued job is not a finished file.

**Answers are compact.** Tools leave out hashes, preview refs and clip fields that are at their
defaults (a clip without `speed` plays at 1, without `scale` at 1, without `trans` has none).
`imk_timeline_get` gives one sequence: its `lanes`, `clips`, the media those clips use, and a
short `seqs` list; `imk_project_get` gives the sequences as a short list plus the media.

**Find before you make:** the person names a project or video they have ("the promo") →
`ducky_find("promo")` first (every copy they can open, Local and teams; a saved export comes
back with its `path`). Inside the copy the plugin shows: `imk_project_list(query=…)`,
`imk_media_list(project_id, query=…)`. Never generate or pay for something they have.

**Every edit** takes `project_id`, usually `sequence_id`, `payload` and `expected_revision`
(the project's current `revision`, from `imk_project_get` or the last edit's answer). On
`revision_conflict` read again and retry. The open panel merges your edits as "AI:" history
steps the person can undo with Ctrl+Z. Several changes to a video they already have go through
`imk_edit_batch`: tried first, saved as one step (see `edit_batch`).

## The core loop

1. `imk_project_create(name)` → `item.id`, `item.revision`. A new project has `Trailer 1` and
   `Gameplay 1` (`item.video.seqs[]`); `imk_sequence_new` / `imk_sequence_rename` for more.
2. Sources: `imk_media_link(project_id, path)` links any local video, picture or sound in place
   (poll `imk_media_ingest_get(job_id)` until `completed`); `imk_media_add_picture` adds an image
   you generated; `imk_motion_generate` makes an animation from code (see `motion`).
3. Lay it out in ONE call: `imk_timeline_batch(project_id, sequence_id, steps=[{action, payload}])`
   with `place_media`, `place_text`, `clip_patch`, `effect`, `transition`, `move`, `delete`...;
   `"$N"` is the clip step N made, `"$N.track"` its lane, `"track":"__top"` a new lane on top.
   Things on screen together go on their own lanes (clips on one lane never overlap).
4. Make it move: transitions (`trans`), effects (`effect`, or `fx` with settings), keyframes (`anim`: presets
   like `popIn`, `slideInLeft`, `float`, or your own keys) and transparent motion overlays.
5. Sound: `imk_music_generate`, `imk_sfx_generate`, `imk_voiceover_generate` (see `audio`).
6. `imk_export_sequence(project_id, sequence_id, kind="mp4", expected_revision, wait_seconds=100,
   resolution=1080, save_to="default")`; while `status` is `running` call it again with `job_id`.
   Report the saved path, length and what is still manual.

## Load the detail you need

`skill_read_subskill("island-media-kit", "<id>")`. A film from an idea: start with `ai_film`. A person who
asks what is possible, what it costs or how to start: `film_answers`.

| id | when |
| --- | --- |
| `ai_film` | a whole AI film from an idea: tools, order, price, three measured films |
| `ai_clips` | a picture becomes a moving shot: same character, prompts, first and last picture, loops |
| `shot_library` | camera moves, effects, transformations and ads as prompt lines (crash zoom, orbit, bullet time...) |
| `screen_in_shot` | the real app or game on a monitor or phone in a clip |
| `one_voice` | the same voice in every line and every film, free on this PC |
| `film_finish` | AI clips, voice and music on the timeline, levels, captions, checks, errors |
| `film_launch` | thumbnails, YouTube and X texts, honest breakdown of time and cost |
| `film_answers` | answers for people: what, how, cost, time, rights, requests to copy |
| `timeline` | placing, trimming, lanes, text, all transitions/effects/filters, keyframes (`anim`), transforms, batch recipes |
| `motion` | code-drawn animations: scene format, templates, transparent overlays on any lane, design rules |
| `audio` | generated music and sound effects, voice-over lines, ducking, timing to the beat |
| `export` | MP4 / WebM / ProRes, resolution, save folder, render context, readiness checks, job polling |
| `trailer` | Epic's Discover trailer / gameplay video rules, Auto Trailer plan + build, attestations |
| `media` | linking, ingest, frames, scene analysis, pictures, housekeeping, team copies |
| `artwork` | Discover thumbnails, logo, lobby art, A/B variants, image generation rules |
| `kinetic_film` | kinetic-type launch film or teaser from a brief: beat sheet, words per beat, craft rules |
| `story_film` | narrated update or launch video from the `story_film` template: script, voice, scenes on its words, sound cues, mix, checks |
| `lyric_video` | a song the person brings cut to words on the sung syllables and gameplay on the beat |
| `motion_loops` | seamless looping backgrounds, bumpers and shape animations, seam checks |
| `captions` | caption tracks from speech, SRT / VTT, translations; words as text clips, style per destination, checks |
| `formats` | one master to 9:16 / 1:1 / 4:5 / 16:9, safe areas, covers that read small |
| `social_ads` | short promos and ad cuts (6–30 s): hook, escalation, end card, variants, reject list |
| `color_grade` | looks from filters and colour fields, still tests, one look per section |
| `edit_batch` | changing a video the person already has: try many edits, save them as one, undo them as one, keep a timer or captions safe |
| `planning` | project brief, 15 recipes, videos up to three hours with chapters, three openings, checking a finished cut |
| `speech` | what is said in a recording, with times: search, correct, speakers |
| `library` | folders, tags, moved files, and finding a moment inside footage |
| `delivery` | what each site wants, file size, one export for several places |
| `publishing` | drafts, approval, sending and following posts |
| `generation` | storyboards, a quoted price for one shot, takes side by side |
| `transform` | crop, stretch, slant, corner pin, anchor point, lining clips up |
| `retime` | slow motion, speed ramps, reverse, freeze, repeats, the frame rate of a video |
| `transitions` | all transitions, real frames of both clips, direction, sound across the cut |
| `effects` | all effects with settings, strength, start and end, keyframes, ready-made looks |
| `titles` | own fonts, gradients, shadows, animated words, brand palettes, the 22 motion templates |
| `mixer` | levels, pan, noise removal, music under speech, crossfades, loudness |
| `masks` | cut out or blur an area, green screen, steady a shot, follow a target |
| `versions` | vertical, square or translated versions that follow the main video, automatic framing |
| `recording` | recording the screen or a game, replays, lost takes, cleanup |
| `live` | going live, scenes, stream sound, hiding everything, OBS |
| `ducky_style` | videos about UEFN Ducky itself: brand palette, type, motion tokens, Motion Kit layers, sound |

## Rules that always hold

- Words go in text clips (retypable, translatable), never baked into a picture or a scene.
- Epic's Discover trailer and gameplay video forbid text, outside music and voice; MP4 shares for
  social and Discord may have them. Never say a trailer passed General Audience review.
- Recording, going live and publishing only when the person asked for exactly that.
- Paid generation (`imk_gateway_generate`, `imk_generate_make`, a plugin's own video tool) only with the
  person's yes to the price of this film.
- Tests and experiments delete the projects they create.
