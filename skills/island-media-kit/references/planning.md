---
description: "Island Media Kit planning: the project brief, 15 recipes (YouTube video, podcast short, tutorial, montage...), videos up to three hours with chapters, three openings and the check of a finished cut"
metadata:
  order: 17
  label: "Briefs, recipes and long videos"
  default_enabled: false
  load_condition: "A video longer than 90 seconds, chapters, YouTube video, podcast, tutorial, devlog, picking a kind of video, alternative openings, checking a finished cut"
---

# Briefs, recipes and long videos

1. `imk_brief_get(project_id, sequence_id)`: the brief, the footage, the aspect, locked tracks and
   the revision. Read it before you plan.
2. `imk_brief_set(project_id, brief={goal, audience, language, platform, style, delivery, duration,
   aspect, budget, recipe, chapters, sources, avoid, brand_kit, notes})`: what the person said, kept
   for the next job. An empty value removes a field. `sources` are the only media ids to use.
3. `imk_recipe_list()`: the 15 kinds of video with usual length, parts and what to check at the end.
4. `imk_trailer_plan(project_id, sequence_id, brief={"recipe": "youtube", "title": "...",
   "chapters": ["The map", {"title": "First race", "length": 90}]}, target=300)`: up to 10800
   seconds. No moment is used twice and nothing is stretched. `item.missing` says what is too short:
   ask for a recording, never fill it with footage that does not show it.
5. `item.openings` holds up to three starts (`action`, `reveal`, `payoff`). Look at their first
   frames, then `imk_plan_opening(plan, opening="reveal")` swaps only the hook.
6. `imk_trailer_build(project_id, plan=..., expected_revision, new_sequence=true, name=...)`.
7. `imk_video_check(project_id, sequence_id)`: gaps, repeated or flagged shots, texts too fast or on
   top of each other, music over the voice, length, chapter marks. Make its `fixes` the `commands`
   of one `imk_edit_batch` as `{"op": action, "payload": payload}`, then check again. A problem gets
   two tries, then it is under `for_person`: tell them, with its time.

The check reads the timeline. It does not watch or listen: look at frames too.
