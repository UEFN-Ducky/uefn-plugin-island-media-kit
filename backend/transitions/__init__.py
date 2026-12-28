"""Transitions that use real frames of both clips.

Fields on the clip that comes in, beside the editor's trans and transDur:
    transAlign  ""  the clip before holds its last frame (as always)
                "start", "center", "end": the transition starts at, sits on or ends at the cut and both clips play
    transDir    "" the look's own way, or left, right, up, down
    transEase   "" the look's own curve, or linear, in, out, inOut
    transSoft   0..1, how wide the edge of a wipe fades
    transAudio  "" equal power, "linear", or "cut": the sound changes at the cut
    transColor  "" the look's own, or the colour of a dip or flash as #rrggbb
"""
from __future__ import annotations

from ..edit.fields import Field, register
from ..edit.presets import TRANS
from ..render import hooks
from .look import DIRECTIONS, EASES, n as _n
from .library import FAMILIES, LOOKS, ROWS, color
from .plan import ALIGNS, aligned, cuts, expand, widen  # noqa: F401

SOUNDS = ("linear", "cut")
register("transitions", clip=dict(
    transAlign=Field("", choices=("",) + ALIGNS), transDir=Field("", choices=("",) + DIRECTIONS),
    transEase=Field("", choices=("",) + EASES), transSoft=Field(0, 0, 1), transAudio=Field("", choices=("",) + SOUNDS),
    transColor=Field("", check=color)))
# The editor checks names and lists its presets from here.
TRANS.extend(list(row[:3]) for row in ROWS if row[0] not in {q[0] for q in TRANS})


def crossfade(clip, ctx):
    """The gain of a clip's share in its transitions, per sample."""
    out = []
    for key, going in (("_xin", False), ("_xout", True)):
        x = clip.get(key)
        if not x:
            continue
        k = "clip((n/" + str(ctx.sample_rate) + "+" + _n(ctx.local - x["at"]) + ")/" + _n(x["d"]) + ",0,1)"
        if x["curve"] == "linear":
            gain = "(1-" + k + ")" if going else k
        else:
            gain = ("cos(" if going else "sin(") + k + "*PI/2)"
        out.append("aeval=exprs='val(0)*" + gain + "|val(1)*" + gain + "'")
    return out


hooks.audio("clip", crossfade, match=lambda c: bool(c.get("_xin") or c.get("_xout")))
hooks.prepare(expand)


def describe(row):
    fps = row["fps"]
    out = dict(clip_id=row["clip"]["id"], from_clip_id=row["previous"]["id"], name=row["name"], align=row["align"],
               frames=row["frames"], seconds=round(row["frames"] / fps, 4), wanted_frames=row["want"],
               frames_before_cut=row["before"], frames_after_cut=row["after"],
               unused_frames=dict(before_the_clip=row["head"], after_the_one_before=row["tail"]),
               longest_frames=dict(row["longest"]), longest_seconds={k: round(v / fps, 4) for k, v in row["longest"].items()})
    if row["frames"] < row["want"]:
        other = max(row["longest"], key=row["longest"].get)
        out["warning"] = ("There is no unused footage for this transition, so it is a hard cut." if not row["frames"] else
                          "Only %d of %d frames fit: the clips have no more unused footage at this cut." % (row["frames"], row["want"]))
        if row["longest"][other] > row["frames"]:
            out["warning"] += " Align it to the %s for up to %.2f s, or hold the last frame." % (other, row["longest"][other] / fps)
        else:
            out["warning"] += " Trim the clips, or hold the last frame."
    return out


def build(api, core, actions) -> dict:
    def timeline(project_id, sequence_id):
        got = actions["imk_timeline_get"](project_id=project_id, sequence_id=sequence_id)
        if not got.get("ok"):
            return None, got
        return got, None

    def rate(video):
        from fractions import Fraction
        for m in video.get("media") or []:
            if m.get("kind") == "video" and m.get("fps"):
                try:
                    value = Fraction(str(m["fps"]))
                    if value > 0:
                        return value
                except (ValueError, ZeroDivisionError):
                    continue
        return Fraction(30)

    def rows(video):
        return cuts(video.get("clips") or [], {m["id"]: m for m in video.get("media") or []}, rate(video))

    def imk_transition_check(project_id: str = "", sequence_id: str = "", clip_id: str = "") -> dict:
        """The transitions that play real frames of both clips: how many frames each has on both sides of its cut,
        the longest that fits at start, center and end, and a warning where the footage runs out.
        clip_id: only the transition into that clip, also when it has none yet."""
        got, error = timeline(project_id, sequence_id)
        if error:
            return error
        video = got["item"]
        if clip_id:
            clip = next((c for c in video.get("clips") or [] if c["id"] == clip_id), None)
            if clip is None:
                return dict(ok=False, code="not_found", error="Clip not found.")
            if not aligned(clip):
                clip.update(transAlign="center", trans=clip["trans"] if (clip.get("trans") or "none") != "none" else "cross")
        found = [describe(r) for r in rows(video) if not clip_id or r["clip"]["id"] == clip_id]
        if clip_id and not found:
            return dict(ok=False, code="no_cut", error="No clip touches this one's start, so there is no cut to put a transition on.")
        return dict(ok=True, transitions=found, revision=got.get("revision"))

    def imk_transition_set(project_id: str = "", sequence_id: str = "", clip_id: str = "", name: str = "cross",
                           align: str = "center", seconds: float = 0.5, frames: int = 0, direction: str = "", ease: str = "",
                           softness: float = 0.0, sound: str = "", color: str = "", expected_revision: int = 0, origin_id: str = "") -> dict:
        """Put a transition on the cut before a clip. align start, center or end plays real frames of both clips and
        crosses their sound; "hold" freezes the last frame of the clip before. frames wins over seconds.
        direction left, right, up, down; ease linear, in, out, inOut; softness 0 to 1 for the edge of a wipe;
        sound "" (equal power), linear or cut; color #rrggbb for dipColor, flash and lightFade.
        imk_transition_list has every name. Too long for the unused footage: the longest that fits is set and
        reported as shortened. The timeline never changes length."""
        got, error = timeline(project_id, sequence_id)
        if error:
            return error
        video = got["item"]
        clip = next((c for c in video.get("clips") or [] if c["id"] == clip_id), None)
        if clip is None:
            return dict(ok=False, code="not_found", error="Clip not found.")
        if align not in ALIGNS + ("hold",):
            return dict(ok=False, code="invalid_input", error="align must be start, center, end or hold.")
        fps = float(rate(video))
        patch = dict(trans=name, transAlign="" if align == "hold" or name == "none" else align, transDir=direction, transEase=ease,
                     transSoft=softness, transAudio=sound, transColor=color, transDur=frames / fps if frames else seconds)
        shortened = False
        if patch["transAlign"]:
            if not isinstance(patch["transDur"], (int, float)) or not 0 < patch["transDur"] <= 60:
                return dict(ok=False, code="invalid_input", error="A transition is longer than 0 and at most 60 seconds.")
            clip.update(patch)
            row = next((r for r in rows(video) if r["clip"] is clip), None)
            if row is None:
                return dict(ok=False, code="no_cut", error="No clip touches this one's start, so there is no cut to put a transition on.")
            if not row["frames"]:
                return dict(ok=False, code="no_handles", error=describe(row)["warning"], transition=describe(row))
            shortened = row["frames"] < row["want"]
            if shortened:
                patch["transDur"] = row["frames"] / fps
        # The editor keeps transitions of .05 s and longer; a single frame stays one frame.
        patch["transDur"] = max(.05, patch["transDur"]) if patch["transAlign"] == "" else patch["transDur"]
        done = actions["imk_timeline_apply"](project_id=project_id, sequence_id=sequence_id, action="clip_patch",
                                             payload=dict(clip_id=clip_id, patch=patch), expected_revision=expected_revision, origin_id=origin_id)
        if done.get("ok") and patch["transAlign"]:
            done = dict(done, transition=describe(row), shortened=shortened)
        return done

    def imk_transition_list(family: str = "") -> dict:
        """Every transition by family (basic, clean, directional, camera, graphic, signal) with the directions it takes."""
        rows = [dict(name=q[0], label=q[1], family=LOOKS[q[0]]["family"] if q[0] in LOOKS else "basic", directions=list(LOOKS.get(q[0], {}).get("ways", ())))
                for q in TRANS if q[0] != "none"]
        return dict(ok=True, families=["basic"] + [q[0] for q in FAMILIES], transitions=[r for r in rows if family in ("", r["family"])])

    return dict(imk_transition_list=imk_transition_list, imk_transition_check=imk_transition_check, imk_transition_set=imk_transition_set)
