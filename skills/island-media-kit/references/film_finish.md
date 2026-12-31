---
description: "Island Media Kit finishing an AI film: clips onto the timeline without a black picture at a cut, voice, music and effects at levels that keep every word clear, captions that do not double, the test export and the checks before anybody sees the film, errors and what they mean"
metadata:
  order: 39
  label: "Finish an AI film: cut, sound, captions, checks"
  default_enabled: false
  load_condition: "Black frame or blink at a cut, assemble AI clips, put clips, voice and music on the timeline, captions shown twice, words lost under music, film check before posting, loudness of a film, revision_conflict while editing"
---

# Finish an AI film

## 1. The timeline

1. `imk_media_link` every file from the film's folder and wait until each is read: "still being read" means
   20 seconds more. Reading raises the project's revision, so read it again before the first edit.
2. `imk_video_rate(project_id, sequence_id, fps=24)`: AI clips have 24 pictures a second.
3. Place with a part of the source in one call: `{"action": "overwrite", "payload": {"media_id", "in", "out",
   "at", "track": "V1"}}` in `imk_timeline_batch`. `overwrite` needs a lane that exists. For a new lane use
   `place_media` with `"track": "__top"` or `"__bottom"`; that one drops the whole file and ignores `in` and
   `out`, so follow it with `clip_patch` (`start`, `in`, `out`).
4. Drawn scenes: `imk_motion_place`. It draws about 4 to 5 pictures of 1080p a second, so start them while
   the clips are still being made, and one at a time.
5. Not more than about 60 steps in a batch. A call over 120 s goes on by itself: read the timeline before you
   send it again.

**No black picture at a cut.** Every `start`, `in` and `out` lies on a whole picture (k / 24) and is cut off
after six decimals, never rounded up: 5.041666, not 5.0417 and not 5.042. A drawn scene can be a hair
shorter than its name says: end it one picture earlier and start the next clip there. Change the last clip
first, or everything behind the one you change is pushed along.

`fadeIn` on the first picture clip makes the film start black, and that is what sites show as preview: leave
it 0 there. Sounds that start at 0.00 get `fadeIn` 0.05.

## 2. Sound

| Lane | Bus | Start value |
| --- | --- | --- |
| Voice, one clip per sentence | dialogue | 1.0 |
| Music | music | 0.55 to 0.65, `imk_audio_duck(db=8)`, 10 under an orchestra |
| Effects, two lanes | effects | 0.2 to 0.5 for each sound |
| The clips' own sound | – | clip `volume` 0.5 to 0.7; 0.25 for sea, rain or fireworks under words |

- A new sound lane starts on the music bus: `imk_audio_set(target="<lane>", bus="dialogue")` first.
- Cut the music to the story: quiet at the start, the big opening on the big picture, a clean end. Repeat a
  few bars with a 0.02 s fade on each side to make a part longer.
- Pops 0.1 s before the word, never on it. No whoosh or jingle over the last sentence.
- −14 LUFS and a peak under −1 dB. Mix numbers for a narrated film: `story_film`, part 4.

## 3. Captions

Write them from the script, not from speech recognition: an SRT with the exact words, each caption 0.02 s
inside its voice clip, at most 56 letters in one line.

1. All picture clips are final. Placing a picture again throws away captions that hang on it.
2. Mute the picture, music and effects lanes: `track_toggle {"track", "key": "mute"}`. A caption ties itself
   to a clip with sound it lies in; with those lanes on it hangs on the music and is shown twice.
3. `imk_captions_import(project_id, sequence_id, text=<srt>)`, unmute the lanes.
4. Dark box, no outline: `imk_captions_style(project_id, sequence_id, track_id, style={"bg":
   "rgba(10,10,12,0.74)", "outline": 0, "size": 44, "y": 0.93})`, then `imk_captions_check`.

## 4. Check the file, not the timeline

Export at 480 first, fix everything, then once at 1080. On the exported file, linked again:

- [ ] `imk_media_frames` with the last picture before and the first after **every** cut
      (`times=[cut - 0.04, cut + 0.01]`): no black, no jump, no pink.
- [ ] The middle of every shot at 1280 wide: words, hands, app screens, a caption over a face.
- [ ] `imk_transcribe`, compared with the script: a lost word lies under music or an effect. Lower that one.
- [ ] Loudness and peak; no black picture in the first second; the end is not cut off.
- [ ] `imk_video_check`, `imk_captions_check`.
- [ ] Remove the check copy. Tell the person that nobody has listened to it yet, if that is so.

## 5. Errors

| It says | Do |
| --- | --- |
| `revision_conflict` | read the project, send the edit again with the new number; after `imk_media_link` it comes twice |
| "still being read" | wait 20 s |
| "Unknown track" | `overwrite` with `__top`: use `place_media` for a new lane |
| the call ended after 120 s | the work goes on: `imk_render_list`, `imk_timeline_get`, the `job_id` |
| `wait_seconds` over 100 | 100 is the most a call may take |
| a second file "name (2).mp4" | the folder had one already: the one with the number is newer |

Working on a file by hand: Ducky's own ffmpeg has no `libx264`. Take what `ffmpeg -encoders` lists
(`h264_nvenc`, `h264_qsv`, `h264_amf`, `h264_videotoolbox`) and set the quality yourself, else it is blocky.
