---
description: "Island Media Kit lyric and music video: a song the person brings cut into kinetic type on the sung words, gameplay woven through it, landscape or 9:16, section looks and photosensitivity limits"
metadata:
  order: 9
  label: "Lyric video and music video"
  default_enabled: false
  load_condition: "Lyric video, music video, visualizer, song with words on screen, cutting gameplay to a song the person has"
---

# Lyric and music video

A song goes in; words land on the sung syllables and gameplay cuts on the beats. Unlike
`kinetic_film`, the song sets the clock: never change its timing, never use a generated bed under it.

## Ask once, then build

- The song file (their own or licensed) and its lyrics. Supplied lyrics beat any guess; with none,
  write the words you hear and flag the unsure ones in the report.
- Canvas: `16:9` for YouTube/X, `9:16` for TikTok/Shorts/Reels (`imk_timeline_aspect`). One per
  sequence; the second ratio is a new sequence built on its own, never a crop.
- Footage share: gameplay-led, a mix, or words only.

## 1. Measure the song

`imk_media_link` the song. Don't trust the BPM a file name or label gives you: a song labelled
130 can really be 98 with double-time drums. Find the first downbeat and the tempo by marking two
downbeats far apart (`imk_timeline_marker_add` at the hits you hear in the preview, or from the person),
then `beat = (t2 - t1) / beats_between`. Mark section starts (verse, chorus, drop) as markers.

## 2. Lyric timing

One row per sung word or phrase: `[start_s, end_s, text]`. Place each as a text clip whose `start`
is the word's onset. If the pop-in animation runs before the word peaks, start the clip ~0.08 s early
so the word is fully readable on the onset frame.

- Hero words (the hook, the chorus title): `poster`/`bold`, big, own lane, `anim: popIn`.
- Running lines: preset `sub` at `ty` 0.82, one or two lines at a time, cleared on the next phrase.
- Never use the same type treatment on two lines in a row: alternate size, position, preset and
  `anim` (`dropIn`, `slideInLeft`, `zoomIn`, `spinIn`).

## 3. Look and spine

- Pick 2–4 looks (ground, ink, accent, a filter like `vivid`/`noir`/`dream`) and give each section
  one. Mixing them keeps a long song from flattening out.
- Give the video a spine: something that progresses the whole way through (a counter, a round number,
  a map that fills in) so the edit carries the song's arc.
- Hook in the first 3 seconds, strong enough to work muted on autoplay.
- Cut density climbs with the song: verses cut every 2 beats, choruses every beat, the drop every
  half beat with `punch`.

## 4. Gameplay in the mix

Gameplay always plays live (never a freeze frame). Every gameplay moment gets a word or graphic that
reacts to it: a word timed to an elimination, a ring on a jump, a lower third on a reveal. Mute the
gameplay clips' audio (`muted: true`) unless a sound effect lands on the beat; the song is the only
soundtrack.

## 5. Quality bar

- Every sung word is visible at its onset (as a hero word or in the running line).
- One focal point per frame; words never cover a face or the action.
- On 9:16 every word stays inside the middle band, clear of the platform's top bar, right rail and
  caption area (see `formats`).
- **Photosensitivity:** at most 3 full-frame flashes a second, end card included. Use `strobe` only
  in short bursts.
- Check the first 3 seconds and every section boundary frame by frame: export a 480 `webm`, link it,
  `imk_media_frames(times=[...])` around each marker, then remove the review media.

Deliver the master and, if asked, a teaser (first verse plus first chorus) as its own sequence.
