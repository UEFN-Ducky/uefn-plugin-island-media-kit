---
description: "Island Media Kit generated shots and storyboards: scene cards from a script, brief or recording, placeholders for missing shots, a quoted price before anything is made, takes side by side, swap one in"
metadata:
  order: 22
  label: "Storyboards and generated shots"
  default_enabled: false
  load_condition: "Storyboard, script to video, missing shot, generating a video or picture for one shot, making a shot again, comparing takes, cost of a generated shot"
---

# Storyboards and generated shots

## Storyboard

1. `imk_storyboard_make(project_id, source="script", text="...", seconds=30, allow_paid=false)`.
   `source` is also `brief`, `recording` (with `media_id`) or `scenes`. Claims are kept as written.
2. `imk_storyboard_get(project_id, story_id)`: every card's state, and `to_film`, what the person
   still has to record.
3. `imk_storyboard_edit(project_id, story_id, card_id, fields={"show": "...", "source": {"media_id":
   "m1", "start": 12}})`; `add`, `remove`, `order` for cards, `sheet` for the look every shot shares.
4. `imk_storyboard_build(project_id, story_id)`: a new video of ordinary clips. Cards without a shot
   become placeholders, and an export is refused until each has one.
   `imk_storyboard_draft(project_id, sequence_id, confirm=true)` lets the next export show them,
   only when the person asked for a draft.

## Make one shot

Use own footage first. Anything paid needs the person's yes to the shown price.

1. `imk_generate_options(kind="video")`: what is connected, and what is paid. Empty, although a plugin like
   Google can make videos? Use that plugin's own tool: `ai_clips`, which also has the prompts.
2. `imk_generate_quote(project_id, clip_id, prompt, provider, ceiling=2.0, keep="blue car, night")`:
   the price. Nothing is made.
3. After their yes: `imk_generate_make(project_id, job_id, confirm=true)`. Calling again never pays
   twice; `again=true` may, so ask first.
4. `imk_generate_status(project_id, job_id)` also finds a paid job whose answer was lost.
   `imk_generate_cancel(project_id, job_id)`: a job already at the provider may still be charged.
5. `imk_generate_takes(project_id, clip_id)`: the original and every take with cost and rights.
   `imk_generate_use(project_id, clip_id, take="B")` puts one in its place, `"original"` goes back.
   `imk_generate_note(project_id, job_id, mark="good", note="...", rights="...")` keeps the verdict.

A generated shot never stands in for real gameplay: on Discover, show what the island really does.
