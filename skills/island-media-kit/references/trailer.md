---
description: "Fortnite Discover trailer and gameplay video: Epic's published rules, the Auto Trailer planner (brief, plan, build), AI voice-over in a plan, General Audience attestations and the ProRes master"
metadata:
  order: 5
  label: "Discover trailer and gameplay video"
  default_enabled: false
  load_condition: "Fortnite island trailer, Discover trailer, gameplay video, Auto Trailer, Generate video wizard, ProRes master, GA rules, attestation"
---

# Discover trailer and gameplay video

**Epic's rules, both videos:** 15–30 seconds, 16:9, native source frame rate. Upload format: MOV · ProRes 422 HQ ·
uncompressed stereo (`kind="prores"`). General-audience rules are manual attestations; scene
analysis is visual cut detection only and never judges content. The trailer and gameplay video
are optional for publishing; a Discover feature request needs the gameplay video.

- **Trailer** (Hero carousel, Epic's Picks): clean, edge to edge, no overlaid text, logos, legal
  lines or end card. One clear focal point per shot, bright, sharp, best moment first, music that is
  cleared for use. Never a character hit, hurt or killed, realistic pain, blood, dread or anything
  sexualized. Epic prefers shots without the game's own UI here, except for mobile games. Use
  `style.type` `"discover"`.
- **Gameplay video** (details page, needed for a feature request): one real take without cuts,
  with the in-game UI, opening in the lobby. No text, title or end slates, no added voice or sound
  effects, music only from Licensed Music Box.

## Auto Trailer (the Generate video wizard's engine)

`imk_trailer_plan(project_id, sequence_id, brief, target=24, seed=1, media_ids=[...])` with
`brief={"title","idea","island_code":"1234-5678-9012","features":[...],"style":{"type":
"discover|gameplay|cinematic|short","mood":"hype|chill|epic|funny","look":"vibrant|cinema|warm|night|noir|
dream|original"},"logo_media_id","music_media_id"}` returns `item.sections[]` (hook, f1..f3,
montage, end) with `length`, `cut_every`, `energy`, `transition`, `text`, `shots[]`
`{media_id,in,out,use}` from scene rows (`item.unanalysed` lists media needing scene analysis,
see `media`). Edit anything and pass it back as `draft`; another `seed` re-picks.
`imk_trailer_build(project_id, sequence_id, expected_revision, new_sequence=true, name=...)` lays
it out (shots with look and energy effects, section text, end card, music with a fade) in one undo
step.

- `style.type` `"discover"` is the one for Epic: hook, three features and a montage, never text or
  an end card, whatever the draft says. The other types add text and an end card and are for sharing.
- Gameplay video: `brief.video_type="gameplay_video"` (+ `gameplay_media_id`, `gameplay_start`):
  one unedited take from the lobby, no text or added sound.
- AI voice-over: `brief.ai_voiceover=true`, `brief.voice=<voice id>`; the plan carries
  `item.voiceover=[{id,section_id,text,at,voice}]`; rewrite lines to fit and pass back as
  `draft` (an empty list keeps it silent). The build speaks, places and ducks the music.

## Master

Attest (only after the person confirmed each rule): `imk_timeline_attest(payload={"index":i,
"value":true})` for trailer rules 0..4 or gameplay rules 0..3 (`imk_rules_get` has the text).
`imk_render_config(..., kind="prores")` → `readiness.checks` (`length_15_30`, `project_16_9`,
`sources_16_9`, `no_ga_flagged_moments`, `no_text_or_logos`, `manual_rules`). Then export `kind="prores"`.
Never say a trailer passed GA review.
