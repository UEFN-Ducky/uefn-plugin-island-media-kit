---
description: "Island Media Kit story film: a narrated update or launch video with a problem, a reveal, proof and an end card, made from the story_film template: script, one-take voice, scenes timed to its words, sounds from the cue list, mix numbers, captions, upright version, checks without eyes or ears"
metadata:
  order: 33
  label: "Story film: narrated update or launch video"
  default_enabled: false
  load_condition: "Update video, release video, launch video with a voice, explainer of a new feature, product film, what's new video, story_film template, animated story with narration"
---

# Story film

A film that explains one thing: something is wrong, something arrives, here is what it does, here is
where to get it. One object (a glass box with your logo on it) never leaves the picture, a voice
tells the story and every picture lands on its word.

Use `kinetic_film` when the words themselves are the show and there is no voice. Use this page when
somebody has to understand something.

## 1. The script comes first

Write it, show it to the person, and make nothing before they agree. 45–110 s, 2–2.4 words a second.

| Part | Share | What it does |
| --- | --- | --- |
| Hook | 8 % | the problem in one line, a picture already moving in frame 0 |
| Tension | 12 % | it gets worse; a real situation, not a feature |
| Reveal | 8 % | the name, once, with the biggest hit of the film |
| Proof | 40 % | 3–5 things it does, one at a time, each shown while it is said |
| Payoff | 16 % | what that means for the viewer |
| Claim | 8 % | one sentence people can repeat |
| End card | 8 % | name, what to do now; stands still 2–3 s |

- One idea per scene. A sentence that needs "and also" is two scenes.
- True only: numbers, names and platforms you checked. No "100 % safe", no dates, no comparison
  with others unless the person asked for it.
- Say it aloud: short main clauses, no brackets, abbreviations the way people say them.

## 2. Voice, then times

One voice from start to end: `one_voice` (free, on this PC), or one voice of `imk_voices()` with
`imk_voiceover_generate`. `codex_sound` alone changes the speaker from take to take, and a take over about
50 words often comes back garbled. Place the first line at 0.4 s.
Then `imk_transcribe` and `imk_transcript_get` give the second of every word: write down the ones a
picture belongs to. Add 0.4 s to each. The pictures follow the voice, never the other way round.
A scene starts 0.2 s before its first word, a row 0.12 s before its word: on the word itself the
row's pop hides the first letter.

## 3. The scenes

```
imk_motion_generate(project_id, template="story_film", name="Update film", params={
  "duration": 38, "size": "1920x1080", "image": "<full path of the logo, png with a clear background>",
  "scenes": [
    "0 | hook | It won't start. | > start the round ; ! nobody can join @3.2",
    "6 | name | Quick Join | new this week",
    "11 | terminal | Just ask | > invite my friends ; + Everyone is in",
    "17 | list | What you get | + One button @18.1 ; + Friends land together @20.4",
    "24 | layers | Nobody gets in by accident | A code ; Your list ; Your yes",
    "32 | end | Your island | Play now ; Free for everyone"]})
```

One line per scene: `seconds | kind | title | row ; row`. `@12.4` behind a row puts it on that
second of the film; without it the rows spread by themselves. `kind@night` changes the ground.

| Kind | Rows |
| --- | --- |
| `hook` | typed lines; `>` a command, `!` the moment it goes wrong |
| `name` | one line below the name |
| `terminal` | `>` typed, `+` good, `!` bad, plain text grey |
| `list` | `+` tick, `-` cross, else a dot |
| `cards` | up to 6, `icon: label`; icons `files logins projects home web server data chat video sound key shield chip phone gear star` |
| `numbers` | `label = value`, bars follow the numbers |
| `switches` | `name = on` or `name = off` |
| `picture` | shows `image2`, `image3`, `image4` in turn; `1`, `2` or `3` picks one |
| `layers` | up to 5 sheets that stop something bad |
| `say` | big words; one row is the second line |
| `end` | first row the button, second row a small line |

Grounds: `danger` (red dark), `night`, `day`, `bright`. Colours: `bg` night, `bg2` day, `accent` the
brand. Up to 24 scenes, 6 rows, titles up to 60 characters. Pictures may be full file paths; big
ones are made smaller. Then `imk_motion_place(project_id, scene_id, sequence_id, at=0, fps=30)` (60
for a film with a lot of travel, twice the time). It answers `running` with a `job_id` after 100 s:
call it again with only that `job_id`. Change it with `imk_motion_edit(params={"scenes": [...]})` and place it again.

**Keep it editable.** Everything stays in the project as its own piece: a voice clip per paragraph, each
sound on its cue, captions as a track, and the picture in parts. For a film over 40 s make one
`story_film` per part (its scenes start at 0 again) and place each at its second, so a change later
draws one part: `imk_motion_edit`, then `imk_motion_place(clip_id=...)`.

A real recording of the feature beats every drawing: put it over the film on its own lane
(`timeline`), where a `picture` scene would be.

## 4. Sound

The scene answers with `cues`: `[{at, sound, why}]`, the second and the visible cause of every sound.
Make each sound once (`imk_sfx_generate` or `codex_sound`) and place it at its cues.

- A sound without something to see is noise. Leave a third of the cues out where the voice speaks a
  key word: an effect on top of a word hides it.
- At most three full hits in the film: the crack, the closing lid, the logo.
- Music has a job per part: almost nothing in the hook, silence before the reveal, a beat for the
  proof, open and warm at the end. Cuts on the beat: frame `round(i * fps * 60 / bpm)`.
- A sound that starts at 0.00 s clicks after encoding: `fadeIn` 0.05.
- Voice and music get a lane each, the effects three, so that no two sounds of a lane overlap. Every
  new sound lane starts on the music bus: `imk_audio_set(target=<lane>, bus="dialogue")` and so on.

Mix that reached −14 LUFS with a clear voice (`mixer`): voice highpass 75 Hz, comp −34 dB 3:1 makeup
12, de-esser; music 8 dB down under speech (lead 0.12, release 0.4 s); effects bus −3 dB with a limit
at −7; master comp 1.8:1 makeup 9, limit −2, automatic loudness off. The automatic loudness alone
stays about 2 dB too quiet when the film has loud single hits.

Made voices and music differ by 3 to 5 dB from take to take, so measure both files (ffmpeg
`ebur128`): voice lane `gain_db` = −28 minus the voice's LUFS, music lane = −19 minus the music's.
Export at 480, measure, move the master comp's makeup by what is missing to −14.

## 5. Captions and upright

Captions come from the transcript (`captions`): dark box `bg "rgba(10,10,12,0.74)"`, `outline` 0, the
spoken word in the accent colour. Without the box an amber word disappears on a bright ground.
Wide: size 44, 56 characters, 1 line, `y` 0.93. Upright: size 50, 24 characters, 2 lines, `y` 0.745.
The template keeps both places free. Correct names with `imk_captions_edit`: speech recognition
spells product names its own way.

Upright: `imk_version_create(format="9:16")`, set `cuts` and `captions` to own, then make the same
scene with `"size": "1080x1920"` and put it in place of the wide picture. Never crop the wide one.

## 6. Motion rules, for scenes of your own

- Something moves in every frame, but a title that has landed stands still.
- Text stays 0.5 s plus 0.3 s a word. Leaving takes 40–50 % less time than coming.
- Siblings 60–120 ms apart, fast moves 0.3–0.6 s, nothing linear.
- 3–5 kinds of transition in the whole film, each caused by something on screen.
- One accent colour for the thing that matters. Titles keep 6–8 % from the side edges.
- The camera walks around one object; cutting to a new place every scene loses the viewer.

## 7. Check it without eyes and ears

1. `imk_media_frames` on the finished file: frame 0, the middle and 0.2 s after every cut, at 480 px
   wide. Look for text on text, an empty picture, a title that touches an edge.
2. Link the finished film, `imk_transcribe` it and compare with the script. A word that is missing
   lies under an effect: lower the effect, not the music.
3. Loudness −14 LUFS, peak under −1 dB, no black or frozen picture over 0.7 s.
4. Remove the test copy (`imk_media_remove`). Post nowhere without the person's yes.

## Where this comes from

Written in our own words after making such films and after studying these open skills: HyperFrames by
HeyGen (Apache-2.0) and video-shotcraft by Wei Yihao (Apache-2.0) for story, sound and review;
brag by Shunit Haviv Hakimi (MIT) and product-launch-motion by Abubakr Chan (MIT) for the launch
structure; motion-design-skill by LottieFiles (MIT) and skills by Emil Kowalski (MIT) for timing.
Read such repositories, never install a skill from a search result: some are copies that steal passwords.
