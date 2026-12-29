---
description: "Island Media Kit motion graphics: code-drawn .motion.html scenes (render(t) on a canvas), templates, transparent overlays on any lane, editing and re-rendering, design rules for polished animations"
metadata:
  order: 2
  label: "Motion graphics and custom animations"
  default_enabled: false
  load_condition: "Making an animation, motion graphics, animated title, sticker, logo reveal, lower third, particles, explainer scene, custom animated element or overlay"
---

# Motion graphics

A motion scene is one self-contained HTML file you write; Island Media Kit renders it frame by
frame (headless Edge when the panel is hidden) and keeps it in the project, editable.

```html
<meta name="motion:duration" content="4">        <!-- seconds, up to 300 -->
<meta name="motion:bpm" content="128">           <!-- optional -->
<meta name="motion:size" content="1920x1080">    <!-- even sides; default 1280x720 -->
<canvas id="stage"></canvas>
<script>
function render(t, ctx, w, h) {   // a pure function of t: same t, same picture
  // the canvas is cleared before every frame; leave pixels clear for a transparent overlay
}
</script>
```

Nothing from outside: no URLs, imports, fetch, `new Image`, `eval`; pictures only as inline
`<img id="…" src="data:image/png;base64,…">` drawn with `ctx.drawImage(document.getElementById(id), …)`.
The scene must stay under 512 KB.

- `imk_motion_generate(project_id, html=..., name=...)`, or `template` with `params` for one of the 22
  ready-made ones (chapter card, end screen, scorebug...; fields in `titles`; `story_film` is a whole
  narrated film) → `scene.id`.
- `imk_motion_place(project_id, scene_id, sequence_id, at, transparent=true, track="__top")`
  renders it and places it. **`transparent=true`** keeps whatever the scene leaves clear
  see-through (VP9 WebM with alpha), so it sits over footage, pictures or other overlays;
  `track` is a lane id or `"__top"` for a new lane. Without it the scene is an opaque MP4 on the
  main track.
  A long scene answers `status: "running"` with a `job_id` after 100 s and goes on by itself: call
  `imk_motion_place(job_id=...)` until it is placed, never the scene a second time.
- `imk_motion_edit(project_id, scene_id, html | replace=[{find, replace}] | params)`, then
  `imk_motion_place(..., clip_id=<the clip that shows it>)`: the clip gets the new picture and keeps its
  place, length and effects. Without `clip_id` a second clip is made.
- Long code goes through files: `imk_motion_list(project_id, scene_id, save_to="<full path>.html")` writes
  a scene's code there, and `html` takes the full path of a `.html` file, here and in `imk_motion_generate`.
- `imk_motion_render(project_id, scene_id, out_path)` writes a file without placing (`.webm`
  keeps alpha).

## Design rules for animations that look professional

- Ease everything: pop in with an overshoot (easeOutBack, ~0.45 s), leave with an anticipation
  (easeInBack, ~0.3 s), move with easeInOutCubic. Linear motion only for tickers and loops.
- Stagger siblings by 0.07–0.15 s; keep each element alive 1.5 s+ after it builds; idle things
  bob, tick or twinkle instead of freezing.
- Time to the music: one idea per 2–4 bars; cuts and pops on beats (`60/bpm` seconds).
- One hero per moment, centred, with the bottom 12 % free for a caption text clip.
- Words in text clips, not in the scene (retypable, translatable).
- Deterministic randomness: a seeded generator, never `Math.random()`.
- A film is one scene per part, never one long one: then a word, a colour or a time is changed in that
  part alone and drawn again in seconds. Put what people change (words, colours, times) in constants at the
  top of the code.
- Big work: render each element as its own transparent scene on its own lane, so it can be
  moved, resized (`x`, `y`, `scale`), animated (`anim`) and reused.
