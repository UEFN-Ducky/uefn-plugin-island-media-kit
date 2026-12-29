---
description: "Island Media Kit titles: own fonts, any colour, gradients, shadows, spacing, animated words, colour palettes, and the 22 motion templates with their fields"
metadata:
  order: 27
  label: "Titles, fonts, motion templates"
  default_enabled: false
  load_condition: "A title with its own font, gradient, shadow or outline, typewriter or word by word text, brand colours, chapter card, end screen, scorebug, before and after, name tag, countdown"
---

# Titles, fonts, motion templates

Place a title with `place_text`, then `clip_patch` its fields. Besides those in `timeline`:

| Field | Value |
| --- | --- |
| `color`, `bg`, `outlineColor` | `#FFD400`, `#FFD40080` or `rgba(255,212,0,0.5)` |
| `gradient` | `{"stops": [[0, "#FFD400"], [1, "#FF5A00"]], "angle": 90}`, 2 to 8 stops |
| `shadows` | up to 6 of `{"x": 0, "y": 4, "blur": 12, "color": "#000000"}` |
| `tracking`, `leading` | letter spacing (-0.5 to 5) and line height (0.3 to 5), in letter sizes |
| `bgPad`, `bgRadius`, `outlineJoin` | background space and corner; `round`, `miter`, `bevel` |
| `fontFile` | an added font, see below |
| `tanim` | `{"kind": "typewriter", "by": "letter", "dur": 1.2, "out": true}` |

`tanim.kind`: `typewriter`, `highlight`, `bounce`, `slide`, `reveal`, `counter`, `tracking`. `by`:
`letter`, `word`, `line`. `out` plays it again at the end, `color` is the highlight.

## Fonts and palettes

- `imk_text_fonts(query="")`: added fonts and the ones of this PC.
- `imk_text_font_add(path, licence="")` adds a file; the answer's `set` is the patch for a title.
  Read its `note` to the person: some fonts may not be used in videos. The file stays on this PC, so a
  teammate needs it too.
- `imk_text_font_remove(sha256)`: titles that use it need another font.
- `imk_text_palettes(name="", colors=["#FFD400", "#0B1020"], remove=false)` saves brand colours;
  without a name it lists them.

The panel itself calls `imk_text_font_upload`, `imk_text_font_data` and `imk_text_template`; you can't.

## Motion templates

`imk_motion_generate(project_id, template="chapter_card", params={"number": "2", "title": "The race"})`,
then `imk_motion_place` (see `motion`). Every template also takes `bg`, `bg2`, `fg`, `accent`,
`duration`, `bpm` and `size`. `imk_motion_list(project_id)` has the defaults.

| Template | Own fields |
| --- | --- |
| `title_card`, `lower_third`, `kinetic_text`, `beat_pulse`, `logo_reveal`, `quote_card` | `title`, `subtitle` |
| `countdown` | `title`, `subtitle`, `from` |
| `chapter_card` | `label`, `number`, `title`, `subtitle` |
| `feature_list`, `diagram`, `map_route` | `title`, `items` |
| `story_film` | `scenes`, `image` (logo), `image2`, `image3`, `image4`: a whole film, see `story_film` |
| `podcast` | `title`, `subtitle`, `image` (the bars follow the beat, not the sound) |
| `before_after` | `image`, `image2`, `left`, `right` |
| `end_screen` | `title`, `subtitle`, `code`, `left`, `right`, `image`, `image2` |
| `big_number` | `value`, `before`, `after`, `title` |
| `name_tag`, `stream_alert` (overlay) | `title`, `subtitle` |
| `split_screen` (overlay) | `left`, `right`, `image`, `image2`; without pictures the halves stay clear |
| `product_card` (overlay) | `image`, `title`, `subtitle`, `price` |
| `tutorial_steps` (overlay) | `items` |
| `scorebug` (overlay) | `left`, `score`, `right`, `score2`, `clock` (seconds, 0 for none), `goal`: `none`, `left`, `right` |

`items` is a list of 1 to 8 short lines. Pictures are the full path of a file (made smaller
until it fits) or a `data:image/png;base64,...` link of at most 230,000 characters. Place an overlay with `transparent=true, track="__top"`. Numbers
and names in a template must be true: ask, don't invent a score or a player count.
