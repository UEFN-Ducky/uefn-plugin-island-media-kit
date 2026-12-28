"""Placeholder shots of a storyboard, and the check that keeps them out of a finished video.

A placeholder is a text clip whose words start with MARK. The mark travels with the clip, so a copy, a split
or a duplicated video is still seen; putting a shot in the clip, or writing other words, ends it.
"""
from __future__ import annotations

MARK = "Missing shot"
_drafts = set()  # videos whose next export may show placeholders


def is_placeholder(clip):
    return clip.get("kind") == "text" and not clip.get("mediaId") and str(clip.get("text") or "").startswith(MARK)


def found(video, sequence_id="", seen=()):
    """Visible placeholders of a video, videos placed inside it included."""
    current = video.get("seqCur")
    sequence_id = sequence_id or current
    state = video if sequence_id == current or not video.get("seqs") else next((q for q in video["seqs"] if q.get("id") == sequence_id), {})
    hidden = {l.get("id") for l in state.get("lanes") or [] if l.get("hide")}
    out = []
    for clip in state.get("clips") or []:
        if clip.get("track") in hidden:
            continue
        if is_placeholder(clip):
            out.append(clip)
        elif clip.get("seqId") and clip["seqId"] not in seen + (sequence_id,):
            out += found(video, clip["seqId"], seen + (sequence_id,))
    return sorted(out, key=lambda c: c.get("start") or 0)


def allow_draft(project_id, sequence_id):
    _drafts.add((project_id, sequence_id))


def refusal(project, sequence_id):
    """Why this video cannot be exported yet, or None. An allowed draft counts for one export."""
    missing = found((project or {}).get("video") or {}, sequence_id)
    if not missing:
        return None
    one = ((project or {}).get("id"), sequence_id)
    if one in _drafts:
        _drafts.discard(one)
        return None
    words = [" ".join(str(c.get("text") or "").split("\n")[1:]).strip()[:80] for c in missing]
    return dict(ok=False, code="placeholders", clip_ids=[c["id"] for c in missing],
                missing=[dict(clip_id=c["id"], start=c.get("start"), text=w) for c, w in zip(missing, words)],
                error=("1 shot is" if len(missing) == 1 else "%d shots are" % len(missing)) + " still missing: " + "; ".join(w or "no description" for w in words[:5])
                      + ". Put a shot in each, or allow one draft export with imk_storyboard_draft.")
