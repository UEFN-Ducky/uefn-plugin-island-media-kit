"""Crop, anchor, separate width and height, skew and corner pin of a clip, and lining clips up."""
from __future__ import annotations

import math

from ..edit.fields import Field, register
from ..edit.presets import ASPECTS
from ..render import hooks
from . import shape

SIDES = ("left", "center", "right", "top", "middle", "bottom", "spread_x", "spread_y")


def _number(value, name, lo, hi):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not lo <= value <= hi:
        raise ValueError("%s goes from %s to %s" % (name, lo, hi))
    return value


def crop_checked(value):
    if set(value) - set("ltrb"):
        raise ValueError("crop takes l, t, r and b: how much of each edge is cut, 0.1 is 10 %")
    crop = {k: _number(value.get(k) or 0, "crop " + k, 0, .99) for k in "ltrb"}
    if crop["l"] + crop["r"] > .991 or crop["t"] + crop["b"] > .991:
        raise ValueError("The crop leaves nothing of the picture")
    return crop if any(crop.values()) else None


def corners_checked(value):
    if len(value) != 4 or any(not isinstance(p, (list, tuple)) or len(p) != 2 for p in value):
        raise ValueError("corners takes four [x, y] moves: top left, top right, bottom right, bottom left; 0.1 is 10 % of the picture")
    moved = [[_number(n, "corner", -2, 2) for n in p] for p in value]
    if not any(n for p in moved for n in p):
        return None
    if not shape.convex(shape.pins(dict(corners=moved))):
        raise ValueError("The corners cross each other")
    return moved


def register_all():
    register("transform", clip=dict(
        crop=Field(None, kind="object", check=crop_checked), corners=Field(None, kind="list", check=corners_checked),
        sx=Field(1, .01, 10), sy=Field(1, .01, 10), ax=Field(.5, 0, 1), ay=Field(.5, 0, 1), skx=Field(0, -75, 75), sky=Field(0, -75, 75)))
    # Last at the source stage: keying and masks work on the picture as it was filmed.
    hooks.size(_size, match=shape.changed)
    hooks.layer("source", _source, match=shape.changed, last=True)


def _size(clip, width, height):
    return shape.canvas(clip, width, height)


def _source(clip, ctx):
    return shape.filters(clip, int(ctx.media["w"]), int(ctx.media["h"]), ctx)


register_all()


def frame_of(video):
    return ASPECTS.get(video.get("aspect") or "16:9") or ASPECTS["16:9"]


def fitted(clip, media, W, H):
    """The picture's size on the frame at 100 %."""
    w, h = float(media.get("w") or W), float(media.get("h") or H)
    k = (max if clip.get("fit") == "cover" else min)(W / w, H / h)
    return w * k, h * k


def line_up(boxes, to):
    """boxes: {id: (left, top, right, bottom)} -> {id: (dx, dy)} in the same units on a 1 x 1 frame."""
    moves = {}
    if to.startswith("spread"):
        if len(boxes) < 3:
            raise ValueError("Spreading needs three clips or more")
        k = 0 if to == "spread_x" else 1
        middle = {i: (b[k] + b[k + 2]) / 2 for i, b in boxes.items()}
        order = sorted(middle, key=middle.get)
        first, last = middle[order[0]], middle[order[-1]]
        for n, i in enumerate(order):
            d = first + (last - first) * n / (len(order) - 1) - middle[i]
            moves[i] = (d, 0) if k == 0 else (0, d)
        return moves
    for i, (l, t, r, b) in boxes.items():
        moves[i] = dict(left=(-l, 0), center=(.5 - (l + r) / 2, 0), right=(1 - r, 0), top=(0, -t), middle=(0, .5 - (t + b) / 2), bottom=(0, 1 - b))[to]
    return moves


def build(api, core, actions) -> dict:
    def clips_of(project_id, sequence_id, clip_ids):
        got = actions["imk_timeline_get"](project_id=project_id, sequence_id=sequence_id)
        if not got.get("ok"):
            raise ValueError(got.get("error") or "Project unavailable")
        video, wanted = got["item"], list(clip_ids or [])
        if not wanted:
            raise ValueError("Give clip_ids")
        rows = {c["id"]: c for c in video.get("clips") or []}
        media = {m["id"]: m for m in video.get("media") or []}
        for i in wanted:
            if i not in rows:
                raise ValueError("Unknown clip " + str(i))
            kind = rows[i].get("kind") or (media.get(rows[i].get("mediaId")) or {}).get("kind")
            if kind not in ("video", "image"):
                raise ValueError("Pick videos and pictures: " + str(i) + " is " + str(kind or "missing"))
        return video, [(rows[i], media[rows[i]["mediaId"]]) for i in wanted]

    def commit(project_id, sequence_id, patches, origin_id):
        steps = [dict(action="clip_patch", payload=dict(clip_id=i, patch=p)) for i, p in patches.items()]
        return actions["imk_timeline_batch"](project_id=project_id, sequence_id=sequence_id, steps=steps, origin_id=origin_id)

    def imk_clip_transform(project_id="", clip_ids=None, sequence_id="", crop=None, width=None, height=None, anchor=None,
                           skew=None, corners=None, reset=False, origin_id=""):
        """Crop, stretch, slant or corner-pin videos and pictures; several clips take the same change in one call.
        crop={l,t,r,b}: cut edges, 0.1 is 10 %. width, height: 0.01 to 10, 1 is as filmed (scale sets both together).
        anchor=[x,y]: the point it turns and grows around, [0.5,0.5] is the middle; the picture stays where it is.
        skew=[x,y] degrees, -75 to 75. corners=[[x,y],...] moves top left, top right, bottom right, bottom left by
        parts of the picture. reset=true first puts all of these back. Position, scale and rotation: imk_timeline_clip_patch."""
        try:
            video, rows = clips_of(project_id, sequence_id, clip_ids)
            W, H = frame_of(video)
            patches = {}
            for clip, media in rows:
                patch = dict(crop=None, corners=None, sx=1, sy=1, ax=.5, ay=.5, skx=0, sky=0) if reset else {}
                if crop is not None:
                    patch["crop"] = {**(clip.get("crop") or {} if not reset else {}), **crop}
                if corners is not None:
                    patch["corners"] = corners
                patch.update({k: v for k, v in (("sx", width), ("sy", height)) if v is not None})
                if skew is not None:
                    patch.update(skx=skew[0], sky=skew[1])
                if anchor is not None or reset:
                    ax, ay = (_number(n, "anchor", 0, 1) for n in (anchor or (.5, .5)))
                    # Seen with the new width, height and skew, so only the anchor's own move is evened out.
                    now = {**clip, **{k: v for k, v in patch.items() if k in ("sx", "sy", "skx", "sky")}}
                    x, y = shape.anchor_moved(now, ax, ay, *fitted(clip, media, W, H), W, H)
                    patch.update(ax=ax, ay=ay, x=round(x, 4), y=round(y, 4))
                if not patch:
                    raise ValueError("Give at least one change")
                patches[clip["id"]] = patch
            return commit(project_id, sequence_id, patches, origin_id)
        except (ValueError, KeyError, TypeError, IndexError) as exc:
            return dict(ok=False, error=str(exc), code="invalid_edit")

    def imk_clip_align(project_id="", clip_ids=None, to="center", sequence_id="", origin_id=""):
        """Line videos and pictures up on the frame. to: left, center, right, top, middle or bottom; spread_x or
        spread_y puts equal distances between three or more clips, the outer two stay."""
        try:
            if to not in SIDES:
                raise ValueError("to is one of " + ", ".join(SIDES))
            video, rows = clips_of(project_id, sequence_id, clip_ids)
            W, H = frame_of(video)
            boxes = {}
            for clip, media in rows:
                points = shape.placed(clip, *fitted(clip, media, W, H), W, H)
                xs, ys = [p[0] / W for p in points], [p[1] / H for p in points]
                boxes[clip["id"]] = min(xs), min(ys), max(xs), max(ys)
            moves = line_up(boxes, to)
            return commit(project_id, sequence_id, {clip["id"]: dict(
                x=round(float(clip.get("x") or 0) + moves[clip["id"]][0] * 100, 4), y=round(float(clip.get("y") or 0) + moves[clip["id"]][1] * 100, 4))
                for clip, _ in rows}, origin_id)
        except (ValueError, KeyError, TypeError) as exc:
            return dict(ok=False, error=str(exc), code="invalid_edit")

    return dict(imk_clip_transform=imk_clip_transform, imk_clip_align=imk_clip_align)
