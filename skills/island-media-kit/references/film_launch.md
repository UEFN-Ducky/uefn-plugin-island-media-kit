---
description: "Island Media Kit launching a film: wide and upright thumbnail from the film's own pictures, YouTube title, description, chapters, tags and settings, an X post, an honest breakdown of time, cost, tokens and plan share, credits and AI labels"
metadata:
  order: 40
  label: "Launch a film: thumbnails, texts, cost breakdown"
  default_enabled: false
  load_condition: "Thumbnail for my video, YouTube title and description, what to write for publishing, X post about the video, breakdown of how it was made, how much did this video cost, tokens used, behind the scenes post"
---

# Launch a film

Keep everything in one `publish.md` in the film's folder. Post nothing without the person's yes to this
text, this file and this account (`publishing`).

## Thumbnails

Two pictures: wide 1280 × 720 and upright 1080 × 1920.

- Start from the best picture of the film itself (`imk_media_frames` at full width) or its start picture. An
  upright one gets its own picture: `codex_image` with the wide one as `image` and "the same scene, upright,
  free space above the character".
- One face looking at us or at the thing, one thing, two to four words. Words as text on top, not made by the
  picture model.
- The words say what the film gives, the picture shows it. Nothing on it that is not in the film.
- Look at it 120 pixels wide: words still readable, the lower right corner free (the length sits there).

## YouTube

- **Title:** up to 60 letters are seen. What it is, then the name.
- **Description:** two lines that stand alone, because only those show before "more". Then what is in the
  film, one link, credits.
- **Chapters:** from 0:00, at least three, 10 s or longer each, taken from the film's clock.
- **Tags:** the names people search for, about ten.
- **Settings:** category, "made for kids" and "altered content" are the person's answers. Suggest: realistic
  pictures made with AI = altered content yes.
- **Credits:** voice model, for example "Voice: Kyutai Pocket TTS (CC BY 4.0)", music and pictures "made
  with AI". When the film names another company's product: "not affiliated with or endorsed by" that company.

## Post on X

First line: the result with a number or a surprise, readable without the video. Then what it is, three to six
short lines, the link last. One emoji a line at most, if the person likes them. Write what the person's own
product does; say nothing false or belittling about others.

## The breakdown post

People like to see how it was made. Count, never guess:

| Number | Where from |
| --- | --- |
| Time for each step | `times.csv`, or the chat's own clock. From the person's yes to the saved file |
| Clips, seconds, list price | `cost.csv`: seconds × price a second |
| Pictures, voice takes, music | the files, counted with the ones thrown away |
| Claude tokens | `ducky_token_audit(days=1)`, or the chat log for the film's hours alone |
| Share of a plan | this film's part of all use this week × the week's percent in `ducky_accounts()` |
| ChatGPT share | the weekly percent before and after |

- "The meter shows 18 %" is everything of that week, not this film.
- Say "list price" or "about". The bill stands in the person's account at the maker.
- Two sums: what was paid extra, and what it is with the share of the plans. Never API prices for tokens
  that ran on a plan.
- Most tokens are the AI reading the same chat again at every step. Say so when somebody asks.
- Say what the person looked at before it was finished, and that the rest ran by itself, if that is so.

Order that works: result and length → what the person did → time, cost, tokens → steps with minutes → tools
with model names and price → total → one last line and the link.
