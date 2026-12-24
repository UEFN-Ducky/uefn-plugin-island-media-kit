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

**Epic's thumbnail rules.** Check the picture against every line before you show it, and repair
what breaks one:

- The logo is never part of the art. Upload clean art as the own-art override
  (`imk_artwork_override(kind="art")`) and the logo as a transparent PNG (`kind="logo"`). The kit
  makes the `art-logo` files itself, for Epic's "With art and logo" slots; `art-only` stays clean.
- Keep the kit's logo defaults: `logoPos` bottom, `logoScaleL` 50, `logoScaleP` 80, `lx` and `ly`
  0. Fortnite places the logo on the art-only tile itself, at the top or the bottom.
- The top and bottom 15 % (about 200 px) belong to Fortnite's tags and player counts: no face,
  hand or key action there. The band above the bottom one stays simple, because the logo sits there.
- General audience: no gun pointed at the viewer or at a character's head, no bullet hit on a
  character, no bullet trail toward a head, no crosshair on a face, no blood of any kind, nothing
  sexualized, no dread or grotesque creatures, no gambling, crude humor or strong language. Two
  characters in a fight aim at something else (a wall, a flying piece of a building).
- No third-party characters, brands or logos, no Fortnite logo, no real people. The art shows what
  the island really is.
- One clear focal point, readable at 300 px wide.

`imk_submission_readiness` returns `warnings[]` (a logo in the 15 % bands, low logo contrast), each
with the `fix` call, and `policy_open[]`, the rules nobody has confirmed. Apply the fixes and render
again. Only the person confirms the rules (`imk_policy_attest`); tell them which are open.

One own-art picture serves both shapes. When the tall art is its own composition, put both on one
sheet of 2160×3175: wide art 2160×1215 on top, a 40 px gutter, tall art 1440×1920 bottom left, with
`focalL` y 0, `focalP` x 0 y 1, `focalLB` y 0.19 and `zoomP` 150.

**Make the key art say this island** (from unslop by @heydamir, CC BY 4.0; full recipe:
`skill_read_subskill("agent-skills", "unslop_visuals")`):

- Write the subject as one plain sentence from the island's world before generating. Can't say
  it in one sentence: it isn't clear yet.
- One subject, one style, one light. No glossy orbs, nebulas, floating cubes, glowing circuits or
  a collage of everything in the game.
- Leave calm space where the logo sits and ask the model for that composition.
- End the prompt with: no text, no letters, no logos, no UI, no watermark.
- Judge one result against the sentence before changing the prompt; never reroll blind.
