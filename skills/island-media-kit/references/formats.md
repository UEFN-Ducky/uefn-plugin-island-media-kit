---
description: "Island Media Kit formats: one approved cut or picture shipped to 16:9, 9:16, 1:1 and 4:5, the crop / fit / rebuild ladder, platform safe areas, re-lettering per format and reading covers at feed size"
metadata:
  order: 12
  label: "Formats, aspect ratios, safe areas"
  default_enabled: false
  load_condition: "Vertical version, 9:16, Shorts, Reels, TikTok, square, 4:5, another aspect ratio, safe zone, cover readable at small size"
---

# Formats and placements

A new format is derived from one approved master, never re-made from scratch: five re-made versions
are five different videos. Make each one with `imk_version_create` (see `versions`): it follows later
edits of the master and can frame itself. A layout of its own is a separate sequence
(`imk_sequence_new`, then `imk_timeline_aspect {"value": "9:16"|"1:1"|"4:5"|"16:9"}`).

## The ladder (per target, take the first rung that fits)

| The target needs | Do |
| --- | --- |
| Same ratio, another size | Export at another `resolution`. Nothing else changes. |
| A tighter ratio, edges don't matter | `fit: "cover"` on each clip; check every shot's subject survives the crop. |
| A tighter ratio, the action moves | `fit: "cover"` plus per-clip `x` (−50..50) or an `anim` pan that follows the action. |
| A far ratio (16:9 → 9:16) | Rebuild the layout for that ratio: stack two clips, a big subject with words above and below, a vertical recording if there is one. Cropping 16:9 to 9:16 keeps 32 % of the frame. |
| Words | Re-letter per format: retype size and `ty` for the new canvas; never scale text with its footage. |

Never stretch (`fit` other than contain/cover) to hit a ratio.

## Safe areas (approximate; confirm current specs with the person)

| Placement | Keep words, faces, logos inside |
| --- | --- |
| TikTok / Reels / Shorts 9:16 | top ~14 % and bottom ~20 % are platform UI; right ~12 % is the action rail |
| Feed 4:5 and 1:1 | ~5 % margin all round |
| YouTube 16:9 | bottom-right corner holds the timestamp on thumbnails; ~5 % margin |
| Discover thumbnails, lobby | `artwork` and `imk_artwork_specs` own these |

## Covers and thumbnails read small

A cover is seen at roughly a tenth of its size. One focal subject, one action, a quiet area sized
for the actual words (not half the frame by default). Check the finished image scaled to ~120 px wide:
the subject and headline must still read. No invented headline, feature or reward: words and claims
come from the person and the island.

## Order

1. Approve the master (text-free picture, or the finished cut).
2. Derive every format from the master, never from another derivative.
3. Reframe first, then filters and grade (`color_grade`), then grain and text.
4. Export each, read the output's real width and height, check the safe areas with
   `imk_media_frames` on the linked export, remove the review media.
