---
description: "Island Media Kit mixer: levels in dB, pan, buses, equalizer, compressor and noise removal, music that goes down under speech, crossfades and the loudness of the export"
metadata:
  order: 28
  label: "Mixer, ducking, loudness"
  default_enabled: false
  load_condition: "Sound too loud or too quiet, music under a voice, ducking, noise, hum, echo, equalizer, compressor, pan, crossfade of two sounds, loudness of the export, clicks at cuts"
---

# Mixer

Clips play on tracks, tracks go to a bus (`dialogue`, `music`, `game`, `effects`), buses go to
`master`. Levels are dB: 0 is unchanged, -60 is silence. Pan goes from -1 (left) to 1.

1. `imk_audio_mix(project_id, sequence_id)`: every track with its bus and settings, and the effects
   there are with `[default, lowest, highest]` of each setting.
2. `imk_audio_set(project_id, sequence_id, target, gain_db=-6, pan=0, mute=false, bus="music",
   effects=[...])`. `target` is a track id, a bus or `master`. Only what you give changes.
3. `imk_audio_duck(project_id, sequence_id, db=8)` lowers the music while someone talks. It listens to
   the dialogue bus, so send the voice track there first: `imk_audio_set(target="A2", bus="dialogue")`.
   Only voices belong on it. Also `lead`, `hold`, `release` (seconds) and `bus` (what goes down). The
   dips follow later edits; `again=true` listens once more, `on=false` takes it off. Files in
   `silent_files` had no speech in them.

## Effects of a strip

`effects` replaces the whole list and plays in order: `[{"kind": "highpass", "params": {"freq": 90}},
{"kind": "comp", "params": {"threshold": -22, "ratio": 3}}]`. Kinds: `eq`, `highpass`, `lowpass`,
`denoise`, `gate`, `comp`, `deess`, `hum`, `reverb`, `delay`, `limit`. For a microphone: `highpass`,
`denoise`, `comp`, `deess`.

## One clip

Clip fields for `clip_patch`: `gainDb`, `pan`, `inserts` (the same list as `effects`), `gainEnv`
(`[{"t": 4, "db": 0}, {"t": 5, "db": -12}]`, `t` in seconds of the file), `fadeInCurve` and
`fadeOutCurve` (`linear`, `equal`, `s`, `slow`).

`imk_audio_crossfade(project_id, sequence_id, first_clip, second_clip)` crosses two clips that overlap
on different tracks.

## Whole video

`imk_audio_set(project_id, sequence_id, soft_cuts=true)` takes the click off hard cuts.
`loudness={"lufs": -14, "peak": -1}` is what the export is brought to, `{"off": true}` leaves the mix as
it is, `{}` is the usual one for the file kind.

The panel uses `imk_audio_listen` for itself.
