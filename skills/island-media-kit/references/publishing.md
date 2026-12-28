---
description: "Island Media Kit publishing: draft posts for YouTube, TikTok, Instagram, X and more, the person's approval of exactly one file and text, sending, schedules, lost answers, retries and receipts"
metadata:
  order: 21
  label: "Publishing"
  default_enabled: false
  load_condition: "Posting, uploading, scheduling or publishing a finished video, checking whether a post went out, post statistics"
---

# Publishing

Posting is public and hard to take back. Never approve or send without the person's yes to this
post, on this account, with this text and file.

Ducky posts directly to YouTube, Instagram, Facebook, X, Bluesky and Discord, once the person has saved
their key in Settings. TikTok, LinkedIn and every other place are by hand: Ducky prepares the file and
text, the person posts. Only YouTube takes `unlisted` and `private`; the others are always public.

1. `imk_publish_targets()`: which places have a key, which are by hand, what each allows.
2. `imk_publish_add(project_id, job_id=<finished export>, posts=[{"service": "youtube", "text":
   {"title": "...", "description": "...", "tags": ["fortnite"]}, "options": {"made_for_kids": false,
   "synthetic": false}, "privacy": "private", "mode": "now"}])`: drafts only, nothing is sent. Ask the
   person for `made_for_kids` and `synthetic`; do not guess.
3. Show the person the account, file, text, privacy and time. After their yes:
   `imk_publish_approve(post_id, fingerprint)` with the fingerprint that was shown. Any change with
   `imk_publish_edit(post_id, fields)` takes the approval away.
4. `imk_publish_send(post_ids=[...])`, then follow with `imk_publish_list(project_id)`.

- `mode`: `now`, `native` (the service posts at `at`; YouTube and Facebook), `ducky` (this PC must be
  on), `reminder` (the person posts it). `"route": "by_hand"` leaves a direct service to the person.
- No answer or "may be out": `imk_publish_check(post_id)`. Never add the post again.
- `imk_publish_retry(post_id)` or `(batch)` sends only what certainly did not go out.
- `imk_publish_resolve(post_id, posted, url)` only with what the person told you.
- `imk_publish_cancel(post_id)` takes one out of the queue; `imk_publish_repost(post_id)` makes a new
  draft of something already posted, with its own approval.
- `imk_publish_metrics(post_id)`: `null` means the service does not say, not zero.
