---
description: "Island Media Kit captions: spoken words on screen as text clips, styled per destination (Shorts, ads, YouTube, trailer-style), cue length, position and safe areas, checked against the script"
metadata:
  order: 11
  label: "Captions and subtitles"
  default_enabled: false
  load_condition: "Captions, subtitles, words on screen for a voice-over, sound-off feed, karaoke or word-by-word captions"
---

# Captions

Captions are text clips timed to the voice. Caption the finished cut once, last: cues placed before
the edit settles drift across every change.

> Never on a Discover trailer or gameplay video (no text allowed, see `trailer`).

## Caption tracks from what is said

For speech in recordings use a caption track, not text clips: it follows cuts, moves and speed.

1. Transcribe the footage first (see `speech`), then `imk_captions_make(project_id, sequence_id,
   kind="verbatim", style="clean")`. Kinds: verbatim, condensed (no um), speakers, sounds. Styles:
   clean, box, highlight, karaoke, punch.
2. `imk_captions_get(project_id, sequence_id)`: every caption with its time in the video and its `cue`.
3. `imk_captions_edit(project_id, sequence_id, cue_id, text="Knightrider")`: only the caption changes,
   never a clip, and it is locked, so making the track again (`track_id`) keeps it.
4. `imk_captions_style(project_id, sequence_id, track_id, preset, style={"size": 64, "y": 0.8},
   show=true)`. `show` draws it in the picture and the export.
5. `imk_captions_check(project_id, sequence_id)`: too fast, too long, on top of each other, a title
   in the same place, lost names. Fix them, then check again.
6. Another language: `imk_captions_translate(project_id, sequence_id, language="es")` answers the
   lines to translate; translate them and call again with `lines={id: text}`. Words in `keep` stay.
7. Files: `imk_captions_export(project_id, sequence_id, format="srt")` (or `vtt`), and
   `imk_captions_import(project_id, sequence_id, text=<the file's text>)`. Where a site takes the
   file, do not burn the same track in as well.

Text clips, below, are for designed words: a word-pop hook, one accent, a voice-over with a script.

## The script is the truth

Voice-over made with `imk_voiceover_generate` or `imk_voice_script` already has its exact words and
its clip start and length on the timeline: caption from that, not from memory. For a microphone take
or a recording, write what is actually said, list the names and island terms to check, and flag
anything unsure.

## Style per destination

| Destination | Look | Words per cue | Position (`ty`) |
| --- | --- | --- | --- |
| 9:16 Shorts / TikTok / Reels | `bold`, `size` 70–90, `outline` on, `anim: popIn` | 3–5 (1 for a word-pop style) | 0.55–0.65, above the platform's caption area |
| Ad or promo cut | `sub` or `lower`, brand accent on one word | 3–7 | 0.82; 0.18 when an end card sits below |
| YouTube long-form, tutorial | `sub`, plain, no animation | two lines, ≤42 characters each | 0.85 |
| Cinematic / trailer-style share | `sub`, `anim: fadeIn` | a sentence, up to ~6 s | 0.85 |

- White (`var(--fg-inverse)`) body text with `outline` or `bg` survives any footage; spend the accent
  on one word.
- Keep a cue's position fixed while it shows; never cover a face, hands or the action.
- Small text dies on a phone: judge 9:16 captions at phone size.

## Timing

- A cue starts on its first spoken word and ends on its last, plus ~0.2 s. About 2.5 words a second
  of speech; a cue shorter than ~0.7 s is unreadable unless it is a single popped word.
- One-word cues need a pop animation (`popIn`) or they flash like a slideshow, and never end a
  word-pop run on a one-letter word.
- Two cues never overlap on one lane: give captions their own lane and `move`/`trim` instead.

## Build it

One `imk_timeline_batch`: for each cue a `place_text` (preset from the table) on the captions lane,
then `clip_patch` its `text`, `size`, `ty`, `outline`, `out`. Translations are a duplicated sequence
with retyped clips (words were never baked into pictures, so nothing else changes); revisit words
per cue for languages that run longer.

## Check

Export a 480 `webm`, link it, `imk_media_frames(times=[...])` just after each cue start and just
before each end: spelling, casing (island and item names exactly), placement, nothing under the
platform UI. Remove the review media afterwards.
