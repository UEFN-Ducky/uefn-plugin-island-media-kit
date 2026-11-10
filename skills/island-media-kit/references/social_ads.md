---
description: "Island Media Kit short social promos and ad cuts for an island: exact lengths (6, 10, 15, 20, 30 s), hook in the first frame, gameplay that makes a stranger want to play, a sound on every event, an end card from the island's world, variants and a reject list"
metadata:
  order: 13
  label: "Short promos and ad cuts"
  default_enabled: false
  load_condition: "Short promo, ad, TikTok or Shorts clip for the island, hook, end card, call to action, 15 second cut, ad variants"
---

# Short promos and ad cuts

A short that plays like the island: real gameplay, an instant hook, an escalation and an end card.
The test for every beat: a stranger who has never seen the island thinks "I want to try that".

> Real footage only: show what the island really has. Never fake mechanics, rewards or numbers.
> Not a Discover trailer (that one has its own rules, see `trailer`).

## Ask once

Placement (fixes ratio, safe area and length), exact length, the recordings to use, the island code
for the end card, palette. No length given: 15 s.

## Length plan

| Length | Hook / setup | Payoff | End card |
| --- | --- | --- | --- |
| 6 s | hook over the payoff | 4.5 s | 1.5 s |
| 10 s | 3.5 s | 4.5 s | 2 s |
| 15 s | 5 s | 6 s | 4 s |
| 20 s | 5 s | 6 s, then a 5 s escalation | 4 s |
| 30 s | two rounds of fail and win, or three escalations | | 4 s |

Build each ratio natively as its own sequence (`formats`); never crop one from another.

## Rules that carry it

- **The first frame holds the premise:** the action, a hook line, the stakes. Sound at 0.0, motion
  by 0.3 s, no logo intro.
- **The input reads within 2 s:** the player's action and the game's answer in the same shot.
- **Show a limit, then beat it:** a near-fail, then the clever move. A fail tease is two shots: the
  wrong move and its consequence, then the right move, cut on a burst word.
- **Escalate:** each beat bigger or faster than the last; the biggest moment just before the end
  card.
- **Counters only climb,** in 4–5 visible steps, each caused by something on screen.
- **What the fun rides on reads at phone size:** punch in (`effect: crash`, `scale`) until the
  subject is about a third of the frame.
- **A sound on every event,** on its frame and above the music: `pop` on a pickup, `coin` on a
  counter step, `hit`/`impact` on an elimination or landing, `success` on a win, `whoosh` on a cut.
  Generate the bed separately (`imk_music_generate`) and time its lift to the payoff.
- **End card from the island's world:** its own scene or key art with words from the island
  (`SAVE HIM`, `CAN YOU CLEAR ROUND 2?`) and the island code. Social feeds ban fake buttons: the call
  to action is a label, not a button. It starts exactly when the last clip ends, with no black frame.

## Variants

One approved cut, then variants as duplicated sequences that change one thing each: the hook (first
3 s), the end-card line, or the length. Keep the gameplay and its sounds; label each variant
(`A hook-fail`, `B hook-win`) so results can be compared.

## Reject list

- A beat where the screen changes with no visible player action, or an action with no reaction.
- A counter, reward or burst with nothing on screen to cause it.
- Words outside the placement's safe area, overlapping, or under ~70 px on a 1080-wide frame.
- A black frame at a cut, a quiet first second, an event with no sound or a sound >0.1 s off it.
- An end card any other island could carry.

Check with a 480 `webm` export linked and `imk_media_frames` every 0.5 s; remove the review media.
