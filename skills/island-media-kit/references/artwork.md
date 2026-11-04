---
description: "Island Media Kit Discover artwork: key art source, logo box and layout, adjustments, the six verified exports (thumbnails, logo, lobby), A/B variants, image generation and how to make key art say this island"
metadata:
  order: 7
  label: "Discover artwork"
  default_enabled: false
  load_condition: "Discover thumbnails, key art, island logo, lobby image, artwork variants, image generation for an island"
---

# Discover artwork

Upload key art with `imk_asset_begin/putchunk/commit`, then `imk_artwork_source(project_id,
asset_id, name, expected_revision)`; adjust with `imk_artwork_box`, `imk_artwork_layout`,
`imk_artwork_adjust`; `imk_artwork_render` (the panel renders the canvases);
`imk_artwork_exports(project_id, variant)` lists the six verified files: landscape and portrait,
each art-only and art+logo, the logo (1440×608 PNG) and the lobby image (2048×1024).
`imk_artwork_materialize` turns an artwork into media for a video. A/B: `imk_variant_switch`,
`imk_variant_remove_b`. `imk_submission_readiness(project_id)`: from Oct 22 2026 an island can't
be published or updated without the landscape and portrait thumbnails and the logo.
Generation: `imk_gateway_capabilities`, then `imk_gateway_generate(..., confirm_spend=True)` only
with the person's explicit approval of the prompt, model, size and cost.

**Make the key art say this island** (from unslop by @heydamir, CC BY 4.0; full recipe:
`skill_read_subskill("agent-skills", "unslop_visuals")`):

- Write the subject as one plain sentence from the island's world before generating. Can't say
  it in one sentence: it isn't clear yet.
- One subject, one style, one light. No glossy orbs, nebulas, floating cubes, glowing circuits or
  a collage of everything in the game.
- Leave calm space where the logo sits and ask the model for that composition.
- End the prompt with: no text, no letters, no logos, no UI, no watermark.
- Judge one result against the sentence before changing the prompt; never reroll blind.
