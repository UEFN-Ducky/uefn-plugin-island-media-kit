---
description: "Island Media Kit kinetic-type film: a launch film, teaser or promo from a brief, with huge words on every beat, whip moves, key art cut in, a generated music bed at an exact tempo and a sound on every cut"
metadata:
  order: 8
  label: "Kinetic-type launch film and teaser"
  default_enabled: false
  load_condition: "Kinetic typography, launch film, hype teaser, promo from a brief, words on the beat, motion-design reel, update announcement video"
---

# Kinetic-type launch film

A film made of words, moves and a beat: one or two huge words per beat, a camera that never
stops, key art or gameplay cut in on the drop, the island's name at the end. Built from text
clips, motion scenes, transitions and generated sound, so every word stays retypable and one
palette change rebrands it.

> Not a Discover trailer: Epic's trailer forbids text and outside music (see `trailer`). This
> is for social, YouTube, Discord, a launch or update announcement.

## 1. Length and tempo first

| Film | Length | Tempo | Beats (`60/bpm` s each) |
| --- | --- | --- | --- |
| Teaser, social cut | 15–25 s | 160–175 BPM | 45–70 |
| Launch film | 40–55 s | 165–175 BPM | 115–160 |
| Calmer brand film | 30–45 s | 120–128 BPM | 60–95 |

At 172 BPM a beat is 0.35 s, the shot length fast motion reels run at. Make the bed at that exact
tempo: `imk_music_generate(style="edm", bpm=172, bars=N)` (length `bars*4*60/bpm`), so the grid
is known and nothing has to be measured. Work in beats from here on: `at = start + k*60/bpm`.

## 2. Words before pictures

Write the film as a short spoken script, then cut it to one or two words per beat (a 4–8 word
phrase fills 4–9 beats).

- One claim per phrase, and true: only what the island really has. Numbers come from the island
  (player count, map count) or the person, never invented.
- Concrete nouns and verbs beat adjectives: `THEY STOMP.` beats `AMAZING VISUALS`.
- A turn every 3–4 phrases: a denial (`NO RESPAWNS.`), a gag, a number, a reveal.
- End on the island's name, then hold. The end card is the only place the film rests.

## 3. Beat sheet → timeline

Write one row per block: start beat, end beat, words, ground colour, the hit on its first beat.
Put the biggest change (first gameplay shot, ground flip to the accent) on the music's drop.

| Phrase | Build it with |
| --- | --- |
| Hook, punchy statement | `place_text` preset `poster`/`bold`, `size` 160–220, `anim: popIn`, `effect: punch` |
| Two-word split / stack | two text clips on two lanes, staggered 0.1 s, opposite `slideInLeft`/`slideInRight` |
| "No X. No Y." | text with `outline` on, then a second clip filled on the next beat |
| Gameplay, key art | `place_media`, 1–2 beats long, `effect: crash`/`punch`/`panLeft`, `trans: whip` |
| Ground flip | a full-frame motion scene (solid `bg` / `accent` / `paper`) on the bottom lane, cut on the beat |
| Big hit (drop, title) | motion scene with speed lines or a ring, `effect: flash` or `shake` on that beat only |
| End | logo picture or `logo_reveal` template, slow push (`anim: kenBurns`), music stops on the hit |

Do it in one `imk_timeline_batch`. Words go in text clips or as a `WORDS` array at the top of a
motion scene, so `imk_motion_edit(replace=...)` retypes them.

## 4. Craft rules

- **Never park.** Something moves every frame: after a word lands it keeps scaling 2–5 % a second
  or drifting (`anim` keys), pictures push, pan or punch in on each beat. A word or picture that
  sits still for a whole beat reads as a slide.
- **One new thing per beat:** a word, a colour, a cut or a hit. Two at once cancel out. Runs of cuts
  accelerate: 1, 1, 1, ½, ½, ¼ beat, then a flash.
- **Transitions are moves:** `whip` alternating with `slideUp`/`slideDown`, `zoom` through a word,
  `spin`. No `cross` or `dip*` except on the end card's small lines.
- **Three grounds:** dark `bg`, brand `accent`, light `paper`; flip on phrase changes. Type colour
  follows the ground (light on dark, dark on light); the accent is for the one word that matters.
- **Size:** words fill the frame width (text `size` 150–220 at 720p units). If a word must drop
  under ~100, split the phrase.
- **Effects with a job:** speed lines and `shake` on the biggest hits only; elsewhere `punch` and a
  scale bump. At most 3 full-frame flashes a second (`flash`, `strobe`).
- **Sound is half the energy:** `imk_sfx_generate` once per preset, place it many times: `hit` or
  `impact` on beat cuts, `whoosh` on every whip, `pop` per word pop-in, `riser` into the drop, a hard
  music stop (clip `out`) on the logo hit. Hits sit above the music (sfx volume ~0.8, music ~0.45).

## 5. Check like an editor

Export a `webm` at `resolution=480`, link it to the project with `imk_media_link`, then
`imk_media_frames(times=[...])` on the beats, not random times. Look for: a hold longer than about
0.6 s before the end card, two new things on one beat, a word under 100, text touching the edges.
Remove the review media afterwards (`imk_media_remove`). Then export the master (`export`).

## Common mistakes

- Every cut on the beat but words sitting still between them: still a slideshow.
- Fades between blocks: use a move.
- A generic impact where the island's own sound fits better (a door knock, a coin, a bell).
- Long words at small size: split the phrase instead.
