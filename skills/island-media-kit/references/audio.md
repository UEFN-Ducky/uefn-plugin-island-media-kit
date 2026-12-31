---
description: "Island Media Kit sound: generated music beds and sound effects, voice-over lines (TTS or microphone), ducking and timing lines to the beat"
metadata:
  order: 3
  label: "Music, sound effects, voice-over"
  default_enabled: false
  load_condition: "Adding music, a beat, sound effects, whoosh/pop/click sounds, narration, voice-over, speaking lines, ducking"
---

# Sound

- **Music:** `imk_music_generate(project_id, style="edm"|"lofi"|"chiptune"|"cinematic", bpm=128,
  bars=16, seed=1, name, sequence_id, at)` makes a 48 kHz WAV and places it when `at` is given.
  Length = `bars * 4 * 60 / bpm` seconds (36 bars at 128 BPM = 67.5 s). Patch its clip
  `volume` ~0.5 and `fadeOut` 2.
- **Sound effects:** `imk_sfx_generate(project_id, preset, name, gain, sequence_id, at)`; presets
  `click`, `coin`, `error`, `explosion`, `hit`, `impact`, `laser`, `pop`, `riser`, `success`,
  `swoosh_down`, `whoosh` (empty `preset` lists them). Generate a sound once and place the same
  media many times with `place_media` steps; spread them over two or three `"__bottom"` lanes so
  no two overlap on one lane. Pop on pop-ins, whoosh on transitions, success on checks, click on
  presses, riser into a reveal, impact on landings; volume ~0.6.
- **Voice-over:** `imk_voices()` lists voices (`windows:<name>`, `plugin:<plugin>:<voice>`).
  `imk_voiceover_generate(project_id, text, voice, sequence_id, at)` speaks one line and places it
  on the voice-over lane (made under the main track); about 2.5 words a second. Fix a line with
  `imk_voiceover_update(project_id, media_id, text, voice)`; a microphone take is
  `imk_voiceover_save(project_id, b64, mime, text, sequence_id, at)`.
  `imk_voice_script(project_id, script, voice, bpm, beats_per_bar, start_bar, sequence_id)`
  speaks a whole script with each line on a bar line and returns duck regions for
  `imk_music_generate(duck=...)`.
- The same natural voice in every line and in the next film too: `one_voice`.
- Levels, music that goes down under any voice, noise and loudness: `mixer`.
- Lines say only what the island really has (General Audience).
