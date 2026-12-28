---
description: "Island Media Kit live streaming: go live on YouTube, Twitch, Kick or an own server, scenes with cameras and windows, sound levels, hide everything at once, stream health, and the OBS on this PC"
metadata:
  order: 32
  label: "Live streaming and scenes"
  default_enabled: false
  load_condition: "Going live, streaming to YouTube, Twitch or Kick, stream scenes, starting soon screen, microphone on stream, dropped frames, hide the stream, OBS"
---

# Live streaming and scenes

> **Never go live on your own.** Call `imk_stream_start` only after the person said yes to going live
> now, on these services, with this scene and sound. Viewers see it at once.

Stream keys are typed by the person in Settings → Island Media Kit. Never ask for one in chat.

## Before

1. `imk_stream_targets()`: which services are on and have a key. `imk_stream_target_set(service="twitch",
   enabled=true)` switches one; `server` is for an own one.
2. `imk_stream_profiles(preset="1080p30")`: what each service gets, how many encodes that takes and the
   upload speed it needs. Presets: `720p30`, `1080p30`, `1080p60`.
3. `imk_scene_list()` and `imk_scene_devices()` (cameras, windows, sound). Build a scene:

```json
imk_scene_save(scene={"name": "Gameplay", "kind": "live", "sources": [
  {"kind": "window", "window": "<id>", "x": 0, "y": 0, "w": 1, "h": 1},
  {"kind": "camera", "device": "<name>", "x": 0.75, "y": 0.7, "w": 0.22, "h": 0.25, "fit": "cover"}]})
```

   Sources are drawn from bottom to top: `window`, `screen`, `camera`, `picture`, `video`, `text`,
   `browser`. Scene kinds: `live`, `start`, `break`, `end`, `privacy`. With an `id` it changes that
   scene. `imk_scene_delete(name)` removes one.
4. Sound: `imk_stream_audio(mic=true, muted=false, mic_gain_db=0, game_gain_db=-6)`. The microphone is off
   until it is switched on. `imk_stream_options(audio=[...])` sets the inputs one by one, and
   `max_kbps={"twitch": 6000}` a limit per service.

The person sees the picture first in the Live screen (`imk_stream_preview` is the panel's own call). A
`screen` source shows everything, also messages that pop up: prefer the game's window.

## Live

- `imk_stream_start(preset="1080p30", source={"kind": "scene", "name": "Gameplay"}, services=["twitch"])`.
  Read `live` and `message`: a service can refuse while the others run.
- `imk_stream_status()`: `services` with `health` (`good`, `weak`, `bad`), dropped frames and the reason.
- `imk_scene_switch(name="Break", transition="fade", seconds=0.5)`.
- `imk_stream_level(id="mic", gain_db=-3, mute=false)`; ids come from the status, `master` is the mix.
- **Something private is visible:** `imk_stream_privacy(on=true)` at once, ask afterwards. Viewers see the
  privacy scene and hear nothing. `on=false` shows the last scene again: only when the person says so.
- `imk_stream_stop()` ends it on every service. Don't stop a stream the person did not ask you to stop.

## OBS

`imk_scene_obs(action="status")` talks to the OBS on this PC when its WebSocket server is on. Actions:
`switch` and `preview` with `scene`, `record_start`, `record_stop`. It never starts an OBS stream and
never changes its scenes.
