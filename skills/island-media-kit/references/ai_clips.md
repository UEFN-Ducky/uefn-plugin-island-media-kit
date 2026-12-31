---
description: "Island Media Kit AI clips: a still picture becomes a moving shot (image to video): the same character in every picture, a prompt pattern that worked first time in 19 of 19 clips, first and last picture for transformations and loops, lengths, prices, checks, what to change when a clip is wrong"
metadata:
  order: 35
  label: "AI clips: a picture that moves"
  default_enabled: false
  load_condition: "Image to video, generate a video clip, gemini_generate_video, Gemini Omni, Veo, Higgsfield clip, video prompt, same character in every shot, cartoon turns real, morph between two pictures, looping clip, time-lapse clip, clip came out wrong"
---

# AI clips

Never start a film shot from text alone. Make the picture first, look at it, then let it move: the
character, the light and the place are decided for free before a second is paid.

## 1. Which maker

1. `imk_generate_options(kind="video")`: makers connected to the kit. It may list none although a
   plugin has its own tool, so also look with `ducky_get_tools(pattern="generate video")`.
2. Google plugin: `gemini_generate_video`, on the person's own Gemini API key with billing on.
3. Higgsfield plugin (Store): Higgsfield's models (Seedance, Kling, Soul and more) on the person's
   credits. Read its tools' own text for lengths and prices.

`gemini-omni-1.2-flash` on December 31, 2026 (check the price again before you quote it):

| | |
| --- | --- |
| Length | 3 to 15 s in whole seconds; with a last picture 3 to 10 s |
| Shape | 16:9 or 9:16, 24 pictures a second, with sound |
| List price a second | 360p about $0.023, 720p about $0.07, 1080p about $0.104, 4K about $0.21 (1080p and 4K are enlarged) |
| Time | 20 to 60 s a clip |

## 2. The start picture

`codex_image(prompt, image=<reference picture>, output_dir=<the film's folder>)`

- **Same character everywhere:** make one picture you like, then give that file as `image` for every other
  one, with "the SAME duck as in the reference: same face, same hoodie, same colours".
- **Cartoon:** "glossy high-end 3D animated film still". **Realistic:** "photorealistic live-action film
  still, 35 mm lens, natural light, REAL living animal, true anatomy, no cartoon, no 3D render, no toy, no
  plastic". Naming what it must not be matters as much as what it is.
- **Room:** the lowest eighth free for captions; a free side where words will stand; the character not cut
  off where it has to move.
- **Things that will move** are already in the picture. A clip adds badly what it cannot see.
- **A screen in the shot:** one flat #FF00FF surface, nothing in front of its corners (`screen_in_shot`).
- No letters in the picture: they swim when it moves. Words go in text clips.

## 3. The clip

```json
gemini_generate_video(model="gemini-omni-1.2-flash", image="<start.png>", last_image="",
  seconds=5, resolution="720p", aspect_ratio="16:9", confirm_spend=true, prompt="...")
```

Without `confirm_spend` it answers with models and cost and makes nothing. Send all clips of a film in one
turn. The answer names the file: copy it into the film's folder under a clear name.

Prompt pattern, in this order:

1. "Use this image as the starting frame. One single continuous shot, no scene cuts." Without it the
   model cuts between shots of its own.
2. The camera: "the camera is locked and does not move at all" or one move (`shot_library`).
3. The style again: "Glossy 3D cartoon look exactly as in the image" or "Photorealistic live-action film,
   a real living duck, natural bird movement".
4. What happens, by the second: "[0-2s] looks at the monitor, tilts its head. [2-5s] turns to the camera,
   friendly, then looks back." One action and one reaction for 5 s, two or three for 8 s.
5. What must not change: "stays in its chair", "the numbers on the clock stay the same", "the left
   side stays free".
6. "No text, no letters." and for realistic shots "No cartoon, no 3D render."
7. "Sound: paper sliding on wood, a small tap, one soft quack. No music, no voice." The clip's own
   sounds fit the picture and save effects; music and voice are made once for the whole film.

Google's model can also speak with moving lips. We have not used that: a voice-over keeps one voice.

## 4. First and last picture

With `last_image` the clip ends exactly on that picture. Make it from the first one, so both match:
"turn this exact picture into a real photograph, KEEP the composition and the place and size of every
object".

| Effect | First picture | Last picture |
| --- | --- | --- |
| Cartoon turns real | the cartoon | the same frame as a photo; 8 s, the change came at 3.3 to 4.5 s |
| A place grows, seasons pass | small empty room | the same corner, big and full; 9 s |
| Before and after | broken, empty, grey | repaired, full, in colour |
| Seamless loop | any | the same file again; camera locked |
| Two clips in one flow | – | the start picture of the next clip |

Say what carries the change: "a warm golden light runs outward like a slow wave; everything it touches
turns real". Say "camera completely still, same framing", or the match is lost.

## 5. Look at every clip

`imk_media_link(project_id, path)`, wait until it is read, then `imk_media_frames(project_id, media_id,
count=8)`. Check hands and faces, things that appear or vanish, letters, a screen that lost its colour,
the last picture.

| Wrong | Change |
| --- | --- |
| Cuts to another view | "One single continuous shot, no scene cuts" |
| Camera drifts | "locked, does not move at all", or give the same picture as `last_image` |
| Character changes | make the start picture again from the reference; describe less in the clip prompt |
| Too much happens, all of it hasty | fewer actions, one more second |
| Realistic shot looks like a toy | the start picture is the reason: make that again |
| Only the end is bad | keep the good seconds: the cut takes what the sentence needs |

A clip made again is paid again: say so and ask, unless the person agreed to a limit before.

## Rules

- The person's yes to a price for this film, then stay under it. Write every clip into `cost.csv`.
- The sum of list prices is an estimate. The real bill is in the person's account at the maker.
- No real person's face or voice without their permission, and never a child from a photo.
- Google's clips carry SynthID, a mark nobody sees. Say yes when a site asks if a realistic video is
  made with AI.
- Upright films: make pictures and clips again in 9:16 for the shots that matter; cropping loses the sides.

Sources: aistudio.google.com/docs/omni, the Google Cloud blog of November 5, 2026, and 33 clips of our own.
