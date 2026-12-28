"""The tools of this feature: how a clip runs, and the frame rate of a video."""
from __future__ import annotations

from copy import deepcopy

from ..edit import fields, timeline as tl
from ..render import hooks
from . import clock, rates

KEYS = ("rev", "ramp", "hold", "sampling")
CURVES = ("slow", "faster", "slower")
MAX_PLAYS = 20


def curve(clip, name, at):
    """Ready curves. The slow middle sits around ``at`` (source seconds)."""
    begin, stop = float(clip["in"]), float(clip["out"])
    span = stop - begin

    def row(t, v):
        return dict(t=t, v=v, e="smooth")
    if name == "faster":
        return [row(begin, .5), row(stop, 2)]
    if name == "slower":
        return [row(begin, 2), row(stop, .5)]
    if name != "slow":
        raise ValueError("curve must be one of " + ", ".join(CURVES))
    wide = min(1, span / 4)
    mid = max(begin + wide, min(stop - wide, at))
    return [row(mid - wide, 1), row(mid - wide * .3, .3), row(mid + wide * .3, .3), row(mid + wide, 1)]


def retime(state, clip_id, patch, ripple=True, plays=1, ping_pong=False, make_id=tl.uid):
    """Change how a clip runs, in place. What comes after moves along (``ripple``), sound linked to it gets the same
    change, and markers over a clip of the main track stay on their picture. ``plays``: how often it plays in a row."""
    old = deepcopy(tl.unlocked(state, [clip_id])[0])
    if tl.kind(state, old) not in ("video", "audio"):
        raise ValueError("Only video and sound can be retimed.")
    locked = {l["id"] for l in state["lanes"] if l.get("lock")}
    mates = [c for c in state["clips"] if c["id"] == clip_id or (old.get("link") and c.get("link") == old["link"]
             and c.get("mediaId") == old.get("mediaId") and c["track"] not in locked)]
    was, end = tl.length(old), tl.end(old)
    for c in mates:
        fields.apply("clip", c, deepcopy(patch))
    new = next(c for c in mates if c["id"] == clip_id)
    once = tl.length(new)
    by = once * plays - was
    if ripple:
        same = {c["id"] for c in mates}
        tl.shift(dict(clips=[c for c in state["clips"] if c["id"] not in same]), {old["track"]} | tl.synced(state), end, by)
    if old["track"] == tl.main_id(state):
        state["markers"] = [round(old["start"] + (clock.when(new, s) if clock.retimed(new) else (s - new["in"]) / new["speed"]), 4)
                            if old["start"] <= m < end and (s := hooks.source_at(old, m - old["start"])) is not None
                            else m + by if ripple and m >= end else m for m in state.get("markers") or []]
    for turn in range(1, plays):
        link = make_id()
        for c in mates:
            extra = deepcopy(c)
            extra.update(id=make_id(), start=c["start"] + once * turn, trans="none", fadeIn=0)
            if extra.get("link"):
                extra["link"] = link
            if ping_pong and turn % 2:
                fields.apply("clip", extra, dict(rev=not extra.get("rev")))
            state["clips"].append(extra)
    if plays > 1:
        for c in mates:
            c.update(fadeOut=0, transOut="none")
    state["clips"] = tl.resolve(state["clips"])
    tl.validate(state)
    return dict(length_before=was, length=once * plays, before={k: old[k] for k in KEYS if k in old})


def build(api, core, actions):
    def change(project_id, sequence_id, command, fn, expected_revision, origin_id):
        """fn(state, row) edits one video: state holds its clips, markers, lanes and media, row is what is stored."""
        answer = {}

        def mutate(doc):
            video = doc["video"]
            ident = sequence_id or video.get("seqCur")
            seq = next((q for q in tl.sequence_list(video) if q["id"] == ident), None)
            row = next((q for q in video.get("seqs") or [] if q["id"] == ident), None)
            if seq is None or row is None:
                raise ValueError("That video is not in this project.")
            seq["media"] = video.get("media") or []
            answer.clear()
            answer.update(fn(seq, row) or {})
            for part in (row,) + ((video,) if ident == video.get("seqCur") else ()):
                part.update(clips=deepcopy(seq["clips"]), markers=deepcopy(seq.get("markers") or []))
            exports = dict(video.get("exports") or {})
            exports.pop(seq.get("vMode", "trailer"), None)
            video["exports"] = exports
            answer["sequence_id"] = ident
            return doc
        try:
            pid = core.safe_id(project_id)
            project = core.get_project(pid)
            if not project:
                raise ValueError("Open a project first.")
            revision = project["revision"] if expected_revision is None else int(expected_revision)
            result = core.mutate(pid, revision, command, mutate, origin_id=origin_id)
        except Exception as exc:
            return core._error(exc)
        return dict(ok=True, revision=result["revision"], **answer) if result.get("ok") else result

    def imk_clip_retime(project_id: str = "", clip_id: str = "", sequence_id: str = "", curve_name: str = "", ramp: list = None, at: float = None,
                        reverse: bool = None, freeze_at: float = None, freeze_seconds: float = 1.0, sampling: str = "", plays: int = 1,
                        ping_pong: bool = False, reset: bool = False, ripple: bool = True, expected_revision: int = None, origin_id: str = "") -> dict:
        """Change how a clip runs: a speed ramp, reversed, a freeze, repeated. Times are seconds on the timeline as it is now.
        curve_name: slow (1x to 0.3x and back around ``at``), faster or slower; or ramp: [{at, speed, ease}], ease smooth,
        straight or jump, speed times the clip's own speed; ramp [] takes it off. freeze_at holds that picture for
        freeze_seconds. plays repeats the clip, ping_pong turns every second one around. sampling for slow parts: sharp,
        blend, or flow (calculated in-between pictures: slow to export, smears around HUD text, particles and fast edges).
        reset takes all of it off. Sound keeps its pitch and is silent in a freeze; captions, linked sound and markers follow.
        ``before`` in the answer holds the old values."""
        def fn(state, row):
            clip = next((c for c in state["clips"] if c["id"] == clip_id), None)
            if clip is None:
                raise ValueError("That clip is not in this video.")

            def there(t):
                p = tl.number(t) - clip["start"]
                if not 0 <= p <= tl.length(clip):
                    raise ValueError("%.2f s is not on this clip: it plays from %.2f to %.2f s." % (t, clip["start"], tl.end(clip)))
                return round(hooks.source_at(clip, p), 4)
            patch, notes = ({k: None for k in KEYS} if reset else {}), []
            if curve_name:
                patch["ramp"] = curve(clip, curve_name, there(at) if at is not None else (clip["in"] + clip["out"]) / 2)
            elif ramp is not None:
                how = {"smooth": "smooth", "jump": "hold", "straight": "", "": ""}
                for q in ramp:
                    if not isinstance(q, dict) or "speed" not in q or "at" not in q or str(q.get("ease", "smooth")) not in how:
                        raise ValueError("A ramp point is {at, speed, ease}, ease smooth, straight or jump.")
                patch["ramp"] = [dict(t=there(q["at"]), v=q["speed"], e=how[str(q.get("ease", "smooth"))]) for q in ramp]
            if reverse is not None:
                patch["rev"] = bool(reverse)
            if freeze_at is not None:
                t = there(freeze_at)
                kept = [] if reset else [h for h in clip.get("hold") or [] if abs(h["t"] - t) >= .02]
                patch["hold"] = kept + [dict(t=t, d=freeze_seconds)]
            if sampling:
                patch["sampling"] = sampling
            if isinstance(plays, bool) or not 1 <= int(plays) <= MAX_PLAYS:
                raise ValueError("plays goes from 1 to %d" % MAX_PLAYS)
            if not patch and int(plays) == 1:
                raise ValueError("Say what to change: curve_name, ramp, reverse, freeze_at, sampling, plays or reset.")
            made = retime(state, clip_id, patch, ripple, int(plays), ping_pong)
            now = next(c for c in state["clips"] if c["id"] == clip_id)
            how = now.get("sampling") or "sharp"
            if how != "sharp":
                if now.get("hold"):
                    notes.append("This clip has a freeze, so it is exported with whole frames.")
                elif how == "flow":
                    notes.append("Look at HUD text, particles, cuts and fast edges in the export: calculated pictures smear there.")
            if now.get("rev"):
                notes.append("Speech in a reversed clip can't be understood; its captions are left out.")
            return dict(made, clip={k: now[k] for k in ("id", "start", "in", "out", "speed", *KEYS) if k in now}, **(dict(notes=notes) if notes else {}))
        return change(project_id, sequence_id, "clip.retime", fn, expected_revision, origin_id)

    def imk_video_rate(project_id: str = "", sequence_id: str = "", fps: str = None, expected_revision: int = None, origin_id: str = "") -> dict:
        """The frame rate of a video and of the recordings in it. fps sets it: 23.976, 24, 25, 29.97, 30, 48, 50, 59.94, 60, or
        "" for automatic (the recordings' own rate, the highest one when they differ). Recordings of any rate stay in sync.
        Epic's trailer file always keeps the rate it was recorded at and refuses a mix (epic_ok)."""
        def fn(state, row):
            if fps is not None:
                fields.apply("sequence", row, dict(fps=str(fps).strip()))
            return rates.report(state["clips"], state["media"], row.get("fps", ""))
        if fps is not None:
            return change(project_id, sequence_id, "video.rate", fn, expected_revision, origin_id)
        try:
            project = core.get_project(core.safe_id(project_id))
            if not project:
                raise ValueError("Open a project first.")
            video = project["video"]
            seq = next((q for q in tl.sequence_list(video) if q["id"] == (sequence_id or video.get("seqCur"))), None)
            if seq is None:
                raise ValueError("That video is not in this project.")
            return dict(ok=True, sequence_id=seq["id"], **rates.report(seq["clips"], video.get("media") or [], seq.get("fps", "")))
        except Exception as exc:
            return core._error(exc)
    return dict(imk_clip_retime=imk_clip_retime, imk_video_rate=imk_video_rate)
