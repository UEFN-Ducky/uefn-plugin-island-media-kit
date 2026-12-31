---
description: "Island Media Kit AI film: a whole short film (3D cartoon or realistic, one character, one voice, music, real app or game pictures) from an idea to the finished file: which tool makes what, the order that takes about an hour, what it costs, what the person says yes to, three measured films"
metadata:
  order: 34
  label: "AI film: from an idea to the finished video"
  default_enabled: false
  load_condition: "AI film, AI video, Higgsfield style video, cinematic or 3D animated video, cartoon or realistic character film, brand film, seasonal greeting video, make a video from an idea, text to video, image to video film"
---

# AI film

Generated moving shots, one character, one voice, music and real app or game pictures, cut in the kit.
Every piece stays its own clip, so a word, a shot or a sound can be changed later.

| Page | For |
| --- | --- |
| `ai_clips` | pictures that start a clip, prompts, first and last picture, loops, price per clip |
| `shot_library` | camera moves, effects, transformations and ads as ready prompt lines |
| `screen_in_shot` | the real app or game on a monitor or phone inside a clip |
| `one_voice` | the same voice in every line and every film |
| `film_finish` | timeline, sound, captions, the checks before anybody sees it |
| `film_launch` | thumbnails, YouTube and X texts, an honest cost breakdown |
| `film_answers` | what to tell a person who asks what this can do, costs or needs |

Not for Epic's Discover trailer: that shows real gameplay only (`trailer`).

## What makes what

| Piece | Tool | Who pays |
| --- | --- | --- |
| Moving shots | `gemini_generate_video` (Google plugin), the Higgsfield plugin, or any maker in `imk_generate_options(kind="video")` | the person's own key or credits, for every clip |
| Start pictures | `codex_image` (OpenAI plugin, ChatGPT sign-in) or `ducky_generate_image` | their plan or key |
| Voice | a free voice model on this PC (`one_voice`), `codex_sound`, `imk_voiceover_generate` | nothing, or their plan |
| Music, effects | `codex_sound`, or free `imk_music_generate` and `imk_sfx_generate` | their plan, or nothing |
| App, game, words, numbers | recordings, screenshots, motion scenes (`motion`) | nothing |
| Cut, mix, captions, export | Island Media Kit | nothing |

No video maker connected: say so and name the plugins (Store: Google, Higgsfield). Stills with keyframes
(`anim`), motion scenes and a free voice already make a film for nothing.

## The order

1. **Script, about 5 minutes.** One table: what is said, what is seen, clip or drawn, seconds. Show it.
2. **Look.** One to five start pictures, shown in the chat. A person who trusts the look may skip this.
3. **One question** (`ducky_ask_user`): script, look, and the price as seconds × price a second. Nothing
   is paid before the yes, and a yes is for this film only.
4. **Queue together:** the other start pictures, music and the voice, with `wait=false` where a tool has
   it. Calls from one chat run one after another, so queue them in one turn.
5. **Voice first.** When the lines are cut, write down when each starts and ends. That is the film's clock.
6. **Order all clips in one turn,** each as long as its sentence needs, rounded up to a whole second.
   In one film we ordered clips before the voice was timed: 13 % of the money paid for ends nobody saw.
7. **While clips are made,** make the drawn scenes, the effects list and the caption text. They need only
   the clock, not the clips.
8. **Timeline, sound, captions, a 480 test export, fixes, final export** (`film_finish`).
9. **Show the film in the chat** with its folder, length and what nobody has checked yet. Post nowhere.

## Write the script

- 2 to 2.4 words a second. 60 s is about 125 words, 2 minutes about 260.
- One character who wants something. Problem, help, proof, payoff, one thing to do now.
- One idea per shot, one action and one reaction in every clip. A shot in which nothing happens is a still.
- Alternate wide, close and detail; a new place every two or three shots; let the picture finish a sentence.
- Leave 1.5 to 4 seconds without words at the big moment, and let music and picture carry it.
- True only: features, numbers and dates you looked up. No invented customers, awards or comparisons.
- Real people, other companies' characters and logos stay out unless the person has the right to use them.

## Pay less

- Pay for what only a clip can do: characters, places, weather, a transformation.
- Draw the rest for nothing: app close-ups, words, numbers, maps, end cards. In our 2:21 film 62 s were
  drawn, in the 2:19 film about half.
- 720p is enough for a 1080p film. Try a risky movement at 360p first, a third of the price.
- A loop (first picture = last picture) covers twice its length: one 8 s clip filled 16.7 s.
- Get the start picture right: that is free on a ChatGPT plan, a clip made again is paid again.

## Three films, measured in December 2026

| | 2:21 cartoon | 2:19 realistic | 0:59 cartoon turning real |
| --- | --- | --- | --- |
| Clips | 13, 82 s | 10, 66 s | 9, 58 s |
| Google list price | $6.19 | $4.59 | $4.03 |
| Clips made again | – | none | none |
| Work, script to file | about 2 h 40 min | about 1 h 30 min | about 1 h |

What made it faster: voice before clips, everything queued in one turn, drawn scenes made while clips
render, one 480 test export before the final one, tools kept in the film's folder and used again.

## Keep it editable

One folder per film outside any sandbox or temp place: `clips`, `pictures`, `sound`, `scenes`, the
script, and two small tables (`cost.csv`: clip, seconds, resolution, price, used; `times.csv`: step,
clock). The kit links files where they are: never move or delete that folder afterwards. Voice, music
and effects on their own lanes, one voice clip per sentence, captions as a caption track, drawn parts as
motion scenes, one per part.
