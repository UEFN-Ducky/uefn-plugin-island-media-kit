---
description: "Island Media Kit shot library: camera moves (push in, crash zoom, orbit, bullet time, FPV, dolly zoom), effects (fire, freeze, disintegrate, turn to gold, portal), transformations, product and social ads as ready prompt lines for AI clips, which of them we tried, and which the kit does for nothing"
metadata:
  order: 36
  label: "Shot library: camera moves, effects, ads"
  default_enabled: false
  load_condition: "Camera move prompt, crash zoom, bullet time, 360 orbit, FPV drone shot, dolly zoom, crane shot, whip pan, Higgsfield preset, visual effect clip, explosion, disintegrate, freeze, portal, product ad video, UGC ad, unboxing, before and after"
---

# Shot library

Lines to put into the prompt pattern of `ai_clips` (part 2 the camera, part 4 what happens). **Tried** means
we used it in a film and it worked. The others are the usual names of the moves: draft one at 360p first.

**Free first.** On a still or a recording the kit does these itself: slow push (`anim: "kenBurns"` or
`effect: "slow"`), punch-in (`crash`), beat kicks (`punch`), pans (`panLeft`...), `shake`, whip pan between
two shots (`trans: "whip"`), speed ramps and freeze frames (`retime`). Pay when the camera has to see around
something.

## Camera

| Shot | Prompt line | Good for | |
| --- | --- | --- | --- |
| Still | "The camera is locked and does not move at all." | acting, loops, a screen in the shot | tried |
| Push in | "A very slow, smooth, small camera push-in." | feeling, focus | tried |
| Forward over a shoulder | "Slow, smooth camera push forward over the ducks toward the island." | showing the goal | tried |
| Rise and reveal | "The camera rises slowly and moves back, so more and more of the town is seen." | openings, endings | tried |
| Time-lapse | "One continuous time-lapse, camera locked: clouds race, sun patches sweep across the desk, night falls." | time passing | tried |
| Pull out | "The camera glides straight back and shows how small the character is in the room." | loneliness, scale | |
| Crash zoom | "A very fast zoom from a wide shot into the eyes, ends sharp." | jokes, shock | |
| Dolly zoom | "The camera moves in while the lens zooms out: the character stays the same size, the background stretches away." | a bad surprise | |
| Orbit | "The camera circles once around the standing character at chest height, steady speed." | heroes, products | |
| Bullet time | "Everything freezes in the air while the camera moves half a circle around the character, then time goes on." | the peak of an action | |
| FPV flight | "First-person drone flight, fast and smooth, through the gate, along the street, up over the roofs." | places, islands | |
| Overhead | "Straight from above, looking down, the camera follows the character." | maps, choices | |
| Whip pan | "The camera whips to the right with motion blur and stops on the second character." | pace, two places | |
| Through an object | "The camera flies through the keyhole into the room behind it." | new chapters | |
| Focus change | "Focus slowly moves from the mug in front to the character behind." | noticing something | |
| Handheld | "Light handheld movement, like a documentary." | closeness, realism | |
| Mounted on the body | "The camera is fixed to the character's chest and looks at the face; the world moves behind." | panic, running | |
| Tilted | "The horizon is tilted, the camera low." | danger | |

One move for each clip. Two moves are two clips. Keep light, lens and style words the same in all clips.

## What happens in the shot

| Effect | How | |
| --- | --- | --- |
| Drawing or cartoon turns real | first and last picture, "a wave of warm light; what it touches turns real" | tried |
| Place builds itself | first and last picture, "beams, stairs and windows build themselves piece by piece" | tried |
| Lights go on across a city | "windows, boats and the lighthouse switch on in a quick warm wave" | tried |
| One thing changes colour | "a ring of white light runs over the island and the pink trees turn green one after the other; everything else stays exactly the same" | tried |
| Shrinks and is gone | "shrinks smoothly into one bright point and bursts into soft white sparkles that fade" | tried |
| Fountain, avalanche of things | "the door bursts open and a huge fountain of letters pours over the character" | tried |
| Fireworks | "golden fireworks bloom high above, their light shines on water and feathers" | tried |
| Endless machine | last picture = first picture, "turns steadily at constant speed" | tried |
| Fire, lightning, energy | "flames run up the arms and do not burn; warm light on the face" | |
| Freezes to ice, turns to stone, gold or metal | first and last picture, "from the feet upward" | |
| Falls into dust | "dissolves into fine grains the wind carries to the right"; last picture: the empty place | |
| Bursts and comes together again | "every part flies outward, hangs in the air, then returns to its place" | |
| Floats | "rises slowly off the ground, small stones rise with it" | |
| Portal | "a glowing ring opens in the air, another place is seen inside, the character steps through" | |
| Giant, tiny | change it in the start picture, not in the prompt | |

## Ads and social clips

| Kind | Shots | Length |
| --- | --- | --- |
| Product turns | a clean picture of the product, first = last picture, "turns once on its own axis" | 5 s loop |
| Product in use | hands, one clear action, the result in the same shot | 5 to 8 s |
| Unboxing | closed box, lid opens, light from inside, the product | 3 × 4 s |
| Before and after | first and last picture of the same frame | 5 s |
| Character presents | the character beside free space, words as text clips | 5 to 8 s |
| Key art comes alive | your own key art as start picture, wind, light, one glance | 5 s |

`social_ads` has the hooks, exact lengths and end cards.

- The person's own product pictures as the start picture. Check label, shape and colour in every clip.
- An AI person is never shown as a real customer, and nobody says they used what they did not.
- A generated scene is never shown as gameplay of an island or a game. Mark a mood shot as one ("cinematic").

Names of moves compared with the public list of camera presets at higgsfield.ai/camera-controls, read
December 31, 2026. The prompt lines are our own.
