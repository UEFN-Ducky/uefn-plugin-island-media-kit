---
description: "UEFN Ducky video style guide: the flat, inked, bouncy Ducky brand look for Ducky promos and explainers: palette, type, motion tokens, 128 BPM 3-bar rhythm, the layer stack, the 28-layer Motion Kit, sound, do and don't, known export workarounds"
metadata:
  order: 15
  label: "UEFN Ducky brand video style"
  default_enabled: false
  load_condition: "A video, promo, explainer or reel about UEFN Ducky itself, Ducky brand colours, the Ducky Motion Kit, the logo duck, on-brand Ducky motion graphics"
---

# UEFN Ducky video style

Flat, inked, bouncy motion graphics in Ducky colours, built as reusable layers. Use it for any
video about UEFN Ducky itself (promos, feature explainers, release reels); island videos follow the
island's own look.

**Find before you make:** the kit already exists. `ducky_find("Motion Kit")`, or General storage
folder `uefn-ducky-motion-kit` (`README.md`, the style guide HTML, the 1:52 reference reel, `layers/`
ProRes 4444 `.mov`, `layers/webm/`, `scenes/*.motion.html`, `sfx/`, `music/` 128 BPM 60-bar bed). The
team's Island Media Kit project **UEFN Ducky Motion Kit**, video **Motion Kit Reel**, has every
layer on its own lane and as an editable motion scene of the same name: reuse, retype, recolour with
`imk_motion_edit`, never rebuild.

**A narrated update film** (a problem, a reveal, what is new, an end card) is quicker and better with
the `story_film` template (page `story_film`): its colours are Ducky's already. The logo for its
`image` field: `ducky_storage_get(name="logo-duck.png", folder="uefn-ducky-motion-kit/logo",
save_to="<a folder>")`, then give the full path of that file.

## Look

- **Only the logo duck:** the official UEFN Ducky logo duck (rubber duck, green sunglasses), the
  image as-is with an ink sticker outline. Never draw, trace, restyle or generate another duck.
- **Inked flat vector:** every shape has a `#12161F` ink outline, 7 px on hero art, 3–6 px on UI
  and small parts (at 1080p). One flat fill, one shade tone, one white glint; no gradients on objects.
- **Chunky and rounded:** round joins and caps; cards 22–28 px corners, buttons full pills, tiles
  with a 14 px depth slab under them so they read as toys.
- **Things float:** objects hover over a soft shadow and bob; the duck sits on rippling water, hops
  and squashes; confetti dots and four-point sparkles around the hero.
- **Real Ducky UI:** `#181818` cards, `#262626` borders, window dots, amber focus, green LIVE pills,
  coloured cursors with name tags (green, blue, "You" amber).
- **One hero per section,** centred, bottom 12 % free for the caption. A second layer (ticker,
  toasts) may join only when it supports the same idea.

## Colour

| Role | Hex | Use |
| --- | --- | --- |
| Night | `#0A0A0A` | default background |
| Ducky Yellow | `#FFC72C` | duck body, punch background (shade `#E8A812`) |
| Pond Blue | `#4AA8EF` | third background, water, sky |
| Ink | `#12161F` | every outline |
| Amber | `#F8A800` | brand focus, actions, progress |
| Beak Orange | `#FF8A00` | beak, roofs, badges (shade `#D96F00`) |
| Live Green | `#3DDC84` | success, LIVE, checks only (shade `#1FA463`) |
| Verse Blue | `#5EB3F6` | water, Verse (shade `#2F86C9`) |
| Wizard Purple | `#C084FC` | keywords, plugins, sparkles (shade `#9255D6`) |
| Alert Red | `#FF6058` | badges and errors only (shade `#D63F38`) |
| Card / border | `#181818` / `#262626` | UI surfaces |
| Text / dim / muted | `#EDEDED` / `#A1A1A1` / `#666666` | UI text |

Backgrounds are only Night, Ducky Yellow and Pond Blue (no cream or white). Cut between them on a
bar line; never fade from one background colour to another.

## Type

- Headline: heavy sans, weight 900, tight. In IMK the `title` text preset.
- Tagline: `sub` preset in amber (`var(--amber)`). Section captions: `lower` preset at `size` 30,
  `ty` 0.925.
- Eyebrow: 800, caps. Mono (code, tool names, island codes): JetBrains Mono → Consolas.
- Art text inside layers: Inter → Segoe UI. Headlines and captions are always text clips; only UI
  labels that belong to the mock (tool names, card titles) live inside the art.

## Motion tokens

| Move | Timing | Where |
| --- | --- | --- |
| Pop in | easeOutBack s=1.7, 0.45 s, scale 0 → 1.1 → 1 | every entrance |
| Stagger | 0.07–0.15 s between siblings, back to front | grids, props, toasts, tool calls |
| Hold | alive ≥1.5 s after the build | every section |
| Pop out | easeInBack 0.32 s, starts ~0.45 s before the cut | every exit |
| Travel | easeInOutCubic 0.5–2 s | moves |
| Bob | sine ±12 px, ~2 s, ±3° | anything alive |
| Squash | 6–8 % on landing, back in 0.2 s | duck landing, button press (8 %) |
| Draw on | easeInOutCubic along the path | check (0.55 s), chart line (2.1 s) |
| Type on | 40–60 characters a second, amber caret | Verse editor, Ducky's reply |
| Burst | 8–18 dots and sparkles, 0.8 s, easeOutCubic | every success beat |
| Ring pulse | grows and fades over 0.6–0.9 s | clicks, 100 % loader, logo reveal |

CSS / Lottie tokens: `--ease-pop: cubic-bezier(0.34,1.56,0.64,1)`,
`--ease-exit: cubic-bezier(0.36,0,0.66,-0.56)`, `--ease-move: cubic-bezier(0.65,0,0.35,1)`,
`--stagger: 80ms`, `--bob: 12px / 1.96s`.

## Rhythm

128 BPM, one idea per 3 bars (5.625 s), cuts on bar lines. Inside a section: 0–0.6 s it builds,
0.6–~4.6 s it lives (bob, type, tick, burst), the last 0.45 s it pops out before the cut. Alternate
backgrounds so every cut reads; a transition layer straddles about every other cut, the rest are
hard cuts on the downbeat.

- `TR_BubbleWipe` 1.25 s, full cover at 0.6 s: start it 0.6 s before the cut.
- `TR_ArrowSweep` 2.5 s: start it 1.0 s before the cut.
- A whoosh on each; never two transitions in a row, never one longer than 2.5 s.

Bed: `imk_music_generate(style="edm", bpm=128, bars=3*sections)`, or the kit's 60-bar bed.

## Layer stack (top to bottom)

| Lane | Holds |
| --- | --- |
| TXT | text clips (`title`, `sub`, `lower`) |
| TR | `TR_BubbleWipe`, `TR_ArrowSweep` over the cut |
| FX | `FX_Sparkles` at 90 % opacity on calm sections |
| B | second element (ticker, toasts), placed with `x` / `y` / `scale` |
| A | main element: `HERO_`, `UI_`, `ICON_` layers, centred |
| V1 | background: `BG_Night`, `BG_DuckyYellow`, `BG_PondBlue` (opaque 8 s loops) |
| SFX | 2–4 audio lanes so no two sounds overlap on one lane |
| MUSIC | 128 BPM bed, `volume` 0.5, `fadeOut` 2.5 |

Layer contract: 1920×1080, 30 fps, transparent, centred; element layers are 5.625 s with in, live
and out built in; loops wrap at their length. Two at once: scale and shift instead of re-rendering
(loader `x` −24, `scale` 0.75 beside toasts `x` +20, `scale` 0.8; ticker `y` −36.5 over a stats card
at `y` +6).

Library (28): HERO (duck, island build, Team Storage, idea bulb, rocket publish, trophy podium) ·
SCHOOL (skill class, skill badges, level up, graduation) · UI (Ducky AI chat, approve + check, Verse
typing, workflow nodes, stats chart, live kanban, search + find, alert toasts, duck loader) · ICON
(plugin grid) · LOOP (status ticker) · FX (sparkles) · TR (bubble wipe, arrow sweep) · END (logo
lockup) · BG (night, Ducky yellow, pond blue).

## Sound

| Sound | Plays on | Volume |
| --- | --- | --- |
| pop | pop-ins, tool-call ticks, toasts, files landing | 0.6 |
| whoosh | every transition | 0.6 |
| success | check marks, "Build succeeded", 100 % | 0.6 |
| click | Send, Allow, Play presses | 0.6 |
| coin | numbers and chips, counters, logo sparkle | 0.6 |
| riser | into the loader finish and into the end card | 0.45 |
| impact | island landing, logo landing | 0.6 |
| swoosh_down | drag and drop | 0.6 |

Every visible beat gets a sound, quiet enough to sit under a voice.

## Do and don't

- **Do:** ink-outline everything (sparkles and dots over 6 px too); one hero per section, bottom
  12 % free; green only for success/LIVE, red only for badges/errors; show real Ducky things (tool
  names, Verse, skills, workflows, island codes, Team Storage, Live cursors); every headline a text
  clip; end on the duck app icon with the title and the amber tagline (`END_LogoLockup`).
- **Don't:** fade between background colours or put gradients on objects; use Epic, Fortnite or
  other brands' logos or characters in the art; draw or generate a duck; hold a still frame
  (something always bobs, ticks or twinkles); start an element on a cut or leave it on through one;
  stack two transitions or run one past 2.5 s.

## Export workarounds the kit uses

Found while building the kit; re-check them before relying on them, a fix may have landed.

- Transparent `.webm` layers can export as a black box: link the ProRes 4444 `.mov` layers instead.
- The panel preview may show black around `.mov` layers (it plays the H.264 proxy): judge the look
  in an export.
- MP4 export of a timeline with no sound can fail: keep the music bed on.
- Generated sounds shorter than ~0.7 s can block the export: pad them to 1 s.
