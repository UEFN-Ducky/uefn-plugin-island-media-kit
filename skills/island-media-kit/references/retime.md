---
description: "Island Media Kit: speed ramps, slow motion, reverse, freeze frames, repeats, and the frame rate of a video with mixed recordings"
metadata:
  order: 24
  label: "Speed ramps, reverse, freeze, frame rate"
  default_enabled: false
  load_condition: "Slow motion, speed ramp, reverse, freeze frame, repeat a clip, boomerang, 30 or 60 fps, recordings with different frame rates"
---

# Speed and frame rate

One speed for a whole clip is the field `speed` (see `timeline`). Everything else is one tool. Times
are seconds on the timeline as it is now.

- Slow moment: `imk_clip_retime(project_id, clip_id, sequence_id, curve_name="slow", at=12.4)` goes
  from normal speed to 0.3 and back around that moment. `faster` and `slower` run over the whole clip.
- Own ramp: `ramp=[{"at": 10, "speed": 1}, {"at": 11, "speed": 0.4, "ease": "smooth"}, {"at": 13,
  "speed": 2}]`. `ease` is `smooth`, `straight` or `jump`. `ramp=[]` takes it off.
- `reverse=true` plays it backwards. Its captions are left out, because nobody understands the speech.
- `freeze_at=12.4, freeze_seconds=1.5` holds one picture. The sound is silent there.
- `plays=3` repeats it (at most 20), `ping_pong=true` turns every second one around.
- `sampling` for slow parts: `sharp`, `blend`, or `flow` (calculated pictures in between). `flow` is
  slow to export and smears HUD text and particles, so look at the result.
- `reset=true` takes all of it off.

What follows moves along (`ripple=false` leaves it), linked sound gets the same change, and the pitch
stays. The answer has `length_before`, `length` and `before` with the old values.

## Frame rate

`imk_video_rate(project_id, sequence_id)` says what the video exports at (`fps`), whether its
recordings differ (`mixed`) and where they come from (`sources`). `fps="30"` sets it; `fps=""` goes
back to automatic. Values: 23.976, 24, 25, 29.97, 30, 48, 50, 59.94, 60. Recordings of any rate stay
in sync. `epic_ok: false` means Epic's trailer file can't be made from this mix: use recordings with
one rate.
