"""Cutting out, green screen, steadying and tracking: the clip fields masks, key, stab and tracked.

shapes.py draws masks, keying.py takes a colour out, cleanup.py steadies and cleans, track.py follows a target.
The order on a clip's own picture: clean, blurred areas, key, cut out, steady; then the clip is placed, and what sticks
to a target moves with it. ui/masks.js draws the same in the preview."""
from __future__ import annotations

import copy
import hashlib
import math
import tempfile
import threading
import time
import uuid
from pathlib import Path

from ..edit import timeline as tl
from ..edit.fields import Field, register
from ..render import hooks
from . import cleanup, keying, shapes, track

register("masks", clip=dict(
    masks=Field([], kind="list", check=shapes.checked),
    key=Field({}, kind="object", check=keying.checked),
    stab=Field({}, kind="object", check=cleanup.checked),
    tracked=Field({}, kind="object", check=track.checked)))


def _picture(field):
    return lambda c: bool(c.get(field)) and c.get("kind") != "text"


def _install():
    """Cleaning to steadying work on the untouched picture, so they stand before other changes of it (a crop): masks
    and tracks are measured on the whole picture."""
    mine = ((cleanup.clean, "stab"), (shapes.layer, "masks"), (keying.layer, "key"), (shapes.cut, "masks"), (cleanup.hold, "stab"))
    for fn, field in mine:
        hooks.layer("source", fn, _picture(field))
    rows, ours = hooks._layers["source"], {hooks._key(fn): n for n, (fn, _) in enumerate(mine)}
    rows.sort(key=lambda r: ours.get(r[0], len(ours)))
    hooks.layer("placed", track.zoomed, lambda c: bool((c.get("tracked") or {}).get("zoom")))
    hooks.layer("placed", track.stick, lambda c: bool((c.get("tracked") or {}).get("follow")))


_install()


def build(api, core, actions) -> dict:
    data, lock, jobs = api.data, threading.RLock(), {}
    local = getattr(api, "local_dir", None)
    if callable(local):
        shapes.FOLDER[0] = lambda: Path(local("render-cache")) / "masks"

    def refuse(exc):
        text = str(exc) if isinstance(exc, ValueError) else "That did not work: " + type(exc).__name__
        return dict(ok=False, code="mask_failed", error=text)

    def scope():
        s = data.scope()
        return s.get("kind"), (s.get("spaceId") or s.get("teamId"))

    def opened(project_id, sequence_id, clip_id=""):
        """(project id, the sequence's state, the clip)"""
        project = core.get_project(core.safe_id(project_id))
        if not project:
            raise ValueError("Open a project first.")
        video = copy.deepcopy(project.get("video") or {})
        if not video.get("seqs"):
            video = tl.normalize_video(video)
        if sequence_id and sequence_id != video.get("seqCur"):
            rows = tl.sequence_list(video)
            wanted = next((q for q in rows if q["id"] == sequence_id), None)
            if wanted is None:
                raise ValueError("That sequence is not in this project.")
            video = tl.load_sequence(video, rows, wanted)
        clip = next((c for c in video.get("clips") or [] if c["id"] == clip_id), None)
        if clip_id and clip is None:
            raise ValueError("That clip is not on the timeline.")
        return project["id"], video, clip

    def media_of(video, clip):
        row = next((m for m in video.get("media") or [] if m["id"] == clip.get("mediaId")), None)
        if clip.get("kind") == "text" or not row or row.get("kind") not in ("video", "image"):
            raise ValueError("Pick a video or picture clip.")
        return row

    def save(pid, sequence_id, clip_id, patch, origin_id=""):
        out = {}
        for _ in range(3):
            out = actions["imk_timeline_apply"](project_id=pid, sequence_id=sequence_id, action="clip_patch", payload=dict(clip_id=clip_id, patch=patch),
                                                expected_revision=(core.get_project(pid) or {}).get("revision"), origin_id=origin_id)
            if out.get("ok") or out.get("code") != "revision_conflict":
                break
        if not out.get("ok"):
            raise ValueError(out.get("error") or "The clip could not be changed.")
        return out.get("revision")

    def frame_of(video):
        w, h = dict(zip(("16:9", "9:16", "1:1", "4:5"), ((1280, 720), (720, 1280), (960, 960), (864, 1080)))).get(video.get("aspect") or "16:9", (1280, 720))
        return w, h

    def target_of(clip, item_id):
        found = track.item(clip, item_id)
        if found is None:
            raise ValueError("That target is not tracked on this clip. Start imk_track_start first.")
        return found

    # ---------- shapes, key, cleaning ----------
    def imk_mask_set(project_id="", clip_id="", mask=None, remove="", sequence_id="", origin_id="") -> dict:
        """Cut a shape out of a video or picture clip, or blur, pixelate or dim an area. mask: {id (to change one), shape:
        rect|ellipse|polygon|pen, mode: add|subtract|intersect, use: cut|blur|pixelate|dim, x, y (centre), w, h: shares of the
        picture 0..1, rot degrees, round 0..1, feather and grow percent, invert, opacity, amount percent, points in the mask's box
        [{x, y, ix, iy, ox, oy}], keys [{t source seconds, x, y, w, h, rot, feather, grow, opacity, points, ease}]}. A round
        picture in picture is one ellipse. remove: id of a mask to take away. Answers with every mask of the clip."""
        try:
            pid, video, clip = opened(project_id, sequence_id, clip_id)
            media_of(video, clip)
            rows = [m for m in clip.get("masks") or [] if m["id"] != remove]
            if remove and len(rows) == len(clip.get("masks") or []):
                raise ValueError("That mask is not on this clip.")
            if mask:
                if not isinstance(mask, dict):
                    raise ValueError("mask is an object.")
                at = next((n for n, m in enumerate(rows) if m["id"] == mask.get("id")), None)
                if at is None:
                    rows.append(mask)
                else:
                    rows[at] = {k: v for k, v in {**rows[at], **mask}.items() if v is not None}
            elif not remove:
                raise ValueError("Give a mask, or remove with a mask's id.")
            rows = shapes.checked(rows)
            revision = save(pid, sequence_id, clip_id, dict(masks=rows), origin_id)
            return dict(ok=True, items=rows, revision=revision)
        except Exception as exc:
            return refuse(exc)

    def imk_key_set(project_id="", clip_id="", key=None, sequence_id="", origin_id="") -> dict:
        """Green screen: make one colour of a clip transparent, so what lies under it shows (a facecam over gameplay).
        key: {type: chroma|luma, color "#00ff00", tol, soft, spill, choke: 0..100, bright}. luma takes dark pixels away
        (bright: the bright ones). Empty takes the key off."""
        try:
            pid, video, clip = opened(project_id, sequence_id, clip_id)
            media_of(video, clip)
            if key is not None and not isinstance(key, dict):
                raise ValueError("key is an object.")
            value = keying.checked({**(clip.get("key") or {}), **key}) if key else {}
            return dict(ok=True, item=value, revision=save(pid, sequence_id, clip_id, dict(key=value), origin_id))
        except Exception as exc:
            return refuse(exc)

    def imk_clean_set(project_id="", clip_id="", settings=None, sequence_id="", origin_id="") -> dict:
        """Clean up a clip: settings {denoise, deflicker, sharpen: 0..100, strength 0..100 and zoom (0 = as needed) of the
        steadying, on}. Steadying needs the camera measured once: imk_track_start with what="camera"."""
        try:
            pid, video, clip = opened(project_id, sequence_id, clip_id)
            media_of(video, clip)
            if not isinstance(settings, dict) or set(settings) & {"path", "fps", "t0"}:
                raise ValueError("Settings are denoise, deflicker, sharpen, strength, zoom and on.")
            if set(settings) & {"strength", "zoom"} and not (clip.get("stab") or {}).get("path"):
                raise ValueError("Measure the camera first: imk_track_start with what=\"camera\".")
            value = cleanup.checked({**(clip.get("stab") or {}), **settings})
            revision = save(pid, sequence_id, clip_id, dict(stab=value), origin_id)
            return dict(ok=True, item={k: v for k, v in value.items() if k != "path"}, steady=bool(value.get("path")), revision=revision)
        except Exception as exc:
            return refuse(exc)

    # ---------- measuring in the background ----------
    def file_of(row, folder):
        asset = data.get("asset." + str(row.get("asset_ref") or ""))
        if not isinstance(asset, dict) or asset.get("status") != "ready":
            raise ValueError("The video is still being processed.")
        if asset.get("storage") == "linked":
            from ..media.linked import resolve_linked_source
            return resolve_linked_source(data, asset)
        from ..media import read_chunk_bytes
        path, whole = Path(folder) / "source.bin", hashlib.sha256()
        with path.open("wb") as out:
            for chunk in asset.get("chunks") or []:
                raw = read_chunk_bytes(data, chunk)
                if not isinstance(raw, bytes):
                    raise ValueError("The stored file is not complete.")
                out.write(raw)
                whole.update(raw)
        if whole.hexdigest() != asset.get("sha256"):
            raise ValueError("The stored file changed.")
        return path

    def shown(job):
        return {k: copy.deepcopy(v) for k, v in job.items() if not k.startswith("_")}

    def run(job, row, work, keep):
        from ..media.linked import _SLOTS
        from ..render.runtime import _helper
        held = False

        def check():
            if job["status"] == "cancelled" or scope() != job["_scope"] or not getattr(api, "is_enabled", lambda: True)():
                raise InterruptedError
        try:
            while not _SLOTS.acquire(timeout=.2):
                check()
            held = True
            with lock:
                check()
                job["status"] = "running"
            with tempfile.TemporaryDirectory(prefix="imk-track-") as folder:
                result = work(_helper()[0]()[0], file_of(row, folder), check, lambda k: job.update(progress=round(100 * k, 1)))
            check()
            if keep:
                keep(result)
            with lock:
                check()
                job.update(result, status="completed", progress=100.)
        except InterruptedError:
            job["status"] = "cancelled"
        except Exception as exc:
            job.update(status="failed", error=str(exc) if isinstance(exc, ValueError) else type(exc).__name__)
        finally:
            if held:
                _SLOTS.release()

    def imk_track_start(project_id="", clip_id="", what="target", box=None, time_s=-1.0, name="", item_id="", until=-1.0,
                        kind="area", sequence_id="", save_result=True, origin_id="") -> dict:
        """Follow something through a video clip, on this PC. what="target": box {x, y (centre), w, h} as shares of the picture at
        time_s (SOURCE seconds; -1 is the clip's first frame); kind area also follows its size, point only its place.
        what="camera": measure the shaking and steady the clip. item_id tracks an existing target again: onward from time_s,
        up to its next place set by hand (or ``until``). Poll imk_track_status; then imk_track_attach."""
        try:
            if data.scope().get("readOnly"):
                raise ValueError("This project is read-only here.")
            if what not in ("target", "camera"):
                raise ValueError("what is target or camera.")
            pid, video, clip = opened(project_id, sequence_id, clip_id)
            row = media_of(video, clip)
            if row["kind"] != "video":
                raise ValueError("Only a video moves. Pick a video clip.")
            lo, hi = track.used(clip)
            job = dict(id=uuid.uuid4().hex, project_id=pid, sequence_id=video.get("seqCur") or "", clip_id=clip_id, what=what, status="queued",
                       progress=0., created=int(time.time() * 1000), _scope=scope())
            if what == "camera":
                def work(ffmpeg, path, check, tell):
                    made = cleanup.measure(ffmpeg, path, row, lo, hi, check, tell)
                    return dict(item=cleanup.checked({**(clip.get("stab") or {}), "on": True, **made}))

                def keep(result):
                    save(pid, sequence_id, clip_id, dict(stab=result["item"]), origin_id)
            else:
                old = track.item(clip, item_id) if item_id else None
                if item_id and old is None:
                    raise ValueError("That target is not on this clip.")
                at = min(hi, max(lo, float(time_s))) if float(time_s) >= 0 else lo
                if old:
                    now = track.position(old, at)
                    box, later = now, [t for t in old.get("fixes") or [] if t > at + .05]
                    first, last = at, min([hi] + later + ([float(until)] if float(until) >= 0 else []))
                    kind = old["kind"]
                else:
                    first, last = lo, hi
                    if not isinstance(box, dict) or kind not in track.KINDS:
                        raise ValueError("Give a box {x, y, w, h} around the target, and kind area or point.")
                    if kind == "point":
                        box = dict(dict(w=.05, h=.05 * float(row.get("w") or 16) / float(row.get("h") or 9)), **box)
                    box = {k: track._num("box " + k, box.get(k), .004 if k in "wh" else 0, 1) for k in "xywh"}

                def work(ffmpeg, path, check, tell):
                    made = track.follow_target(ffmpeg, path, row, box, at, first, last, kind, check, tell)
                    base = old or dict(id=uuid.uuid4().hex[:8], name=str(name or "Target")[:60], kind=kind, keys=[])
                    item = track.merge(base, made, first, last)
                    return dict(item=item, confidence=made["confidence"], lost=item.get("lost") or [])

                def keep(result):
                    _, _, fresh = opened(pid, sequence_id, clip_id)
                    value = dict(fresh.get("tracked") or {})
                    value["items"] = [i for i in value.get("items") or [] if i["id"] != result["item"]["id"]] + [result["item"]]
                    save(pid, sequence_id, clip_id, dict(tracked=value), origin_id)
            with lock:
                for key in [k for k, j in jobs.items() if j["status"] not in ("queued", "running")][:-20]:
                    jobs.pop(key)
                jobs[job["id"]] = job
            threading.Thread(target=run, args=(job, row, work, keep if save_result else None), daemon=True).start()
            return dict(ok=True, item=shown(job))
        except Exception as exc:
            return refuse(exc)

    def _job(job_id):
        job = jobs.get(str(job_id))
        if not job or job["_scope"] != scope():
            raise ValueError("That run is gone. Start imk_track_start again.")
        return job

    def imk_track_status(job_id="") -> dict:
        """How far imk_track_start is. When completed: the target with its path, ``lost`` (stretches in source seconds where it was
        not seen: correct them with imk_track_fix) and ``confidence`` [[t, 0..1]]."""
        try:
            return dict(ok=True, item=shown(_job(job_id)))
        except Exception as exc:
            return refuse(exc)

    def imk_track_cancel(job_id="") -> dict:
        """Stop a running imk_track_start; the clip stays as it was."""
        try:
            with lock:
                job = _job(job_id)
                if job["status"] in ("queued", "running"):
                    job["status"] = "cancelled"
            return dict(ok=True, item=shown(job))
        except Exception as exc:
            return refuse(exc)

    def imk_track_fix(project_id="", clip_id="", item_id="", time_s=0.0, x=-1.0, y=-1.0, accept=False, remove=False, sequence_id="", origin_id="") -> dict:
        """Correct a tracked target by hand: its centre x, y (shares of the picture) at SOURCE second time_s. The place stays through
        later tracking, trims and speed changes. accept=true: the lost stretch at time_s was checked and is fine (the target is
        not in the picture there), so it no longer stops an export. remove=true drops the target."""
        try:
            pid, video, clip = opened(project_id, sequence_id, clip_id)
            item, value = target_of(clip, item_id), copy.deepcopy(clip["tracked"])
            if remove:
                value["items"] = [i for i in value["items"] if i["id"] != item_id]
                item = None
            elif accept:
                left = [s for s in item.get("lost") or [] if not s[0] <= time_s <= s[1]]
                if len(left) == len(item.get("lost") or []):
                    raise ValueError("The target is not lost at that time.")
                item = {**item, "lost": left}
            else:
                item = track.corrected(item, track._num("time_s", time_s, 0, 1e7), track._num("x", x, 0, 1), track._num("y", y, 0, 1))
            if item:
                value["items"] = [item if i["id"] == item_id else i for i in value["items"]]
            revision = save(pid, sequence_id, clip_id, dict(tracked=value), origin_id)
            return dict(ok=True, lost=(item or {}).get("lost") or [], revision=revision)
        except Exception as exc:
            return refuse(exc)

    def imk_track_attach(project_id="", clip_id="", item_id="", to="blur", follower_id="", offset=None, amount=60.0, privacy=True,
                         lost="hide", sequence_id="", origin_id="") -> dict:
        """Let something stick to a tracked target. to="blur" or "pixelate": the target is hidden; with privacy (the default) an export
        stops while the target is lost. to="clip": the text, arrow or picture clip follower_id moves along; offset [x, y] in percent
        of the frame puts it there beside the target ([0, -12] above), without one it stays where it is now; lost hide|hold says
        what it does while the target is gone. to="zoom": enlarge the clip (amount 100..500 percent) with the target in the middle.
        to="none": the follower_id, or the clip's own zoom, lets go."""
        try:
            pid, video, clip = opened(project_id, sequence_id, clip_id)
            row = media_of(video, clip)
            if to == "none":
                other = clip_id if not follower_id else follower_id
                _, _, held = opened(pid, sequence_id, other)
                value = {k: v for k, v in (held.get("tracked") or {}).items() if k != ("follow" if follower_id else "zoom")}
                return dict(ok=True, revision=save(pid, sequence_id, other, dict(tracked=value), origin_id))
            item = target_of(clip, item_id)
            if to in ("blur", "pixelate"):
                at = item["keys"][0]
                mask = dict(shape="ellipse" if to == "blur" else "rect", use=to, name=item["name"], x=at[1], y=at[2], w=at[3] * 1.3, h=at[4] * 1.3,
                            amount=track._num("amount", amount, 0, 100), privacy=bool(privacy), follow=dict(item=item_id, ref=at[0]))
                if to == "blur":
                    mask["feather"] = 2
                rows = shapes.checked([*(clip.get("masks") or []), mask])
                revision = save(pid, sequence_id, clip_id, dict(masks=rows), origin_id)
                stops = [p["text"] for p in track.problems({**clip, "masks": rows})]
                return dict(ok=True, item=rows[-1], stops_export=stops, revision=revision)
            if to == "zoom":
                value = {**clip["tracked"], "zoom": dict(item=item_id, amount=track._num("amount", amount, 100, 500) / 100)}
                return dict(ok=True, revision=save(pid, sequence_id, clip_id, dict(tracked=value), origin_id))
            if to != "clip":
                raise ValueError("to is blur, pixelate, clip, zoom or none.")
            _, _, other = opened(pid, sequence_id, follower_id)
            if other is None or other["id"] == clip_id:
                raise ValueError("Give follower_id: the text or picture clip that moves along.")
            W, H = frame_of(video)
            q = min(hooks.clip_length(clip), max(0., float(other["start"]) - float(clip["start"])))
            now = track.position(item, hooks.source_at(clip, q))
            x, y = track.to_frame(clip, row, q, now["x"], now["y"], W, H)
            patch = {}
            if offset is not None:
                if not isinstance(offset, (list, tuple)) or len(offset) != 2:
                    raise ValueError("offset is [x, y] in percent of the frame.")
                rest = float(other["ty"] if other.get("ty") is not None else .5) if other.get("kind") == "text" else .5
                patch = dict(x=round((x / W - .5) * 100 + float(offset[0]), 2), y=round((y / H - rest) * 100 + float(offset[1]), 2))
            patch["tracked"] = {**(other.get("tracked") or {}), "follow": dict(clip=clip_id, item=item_id, at=[x / W, y / H], lost=lost)}
            return dict(ok=True, item=patch["tracked"]["follow"], revision=save(pid, sequence_id, follower_id, patch, origin_id))
        except Exception as exc:
            return refuse(exc)

    def imk_mask_check(project_id="", sequence_id="") -> dict:
        """Before an export: privacy blurs that lose their target, with the source seconds to correct. An export refuses while
        ``items`` is not empty."""
        try:
            _, video, _ = opened(project_id, sequence_id)
            hidden = {lane["id"] for lane in video.get("lanes") or [] if lane.get("hide")}
            rows = [dict(p, clip_id=c["id"], at=round(float(c["start"]) + _when(c, p["start"]), 3))
                    for c in video.get("clips") or [] if c["track"] not in hidden for p in track.problems(c)]
            return dict(ok=True, items=rows, ready=not rows)
        except Exception as exc:
            return refuse(exc)

    def _when(clip, t):
        """The clip's second that shows source second t."""
        length = hooks.clip_length(clip)
        return min((abs(hooks.source_at(clip, length * n / 400) - t), length * n / 400) for n in range(401))[1] if math.isfinite(length) else 0.

    return {f.__name__: f for f in (imk_mask_set, imk_key_set, imk_clean_set, imk_track_start, imk_track_status, imk_track_cancel,
                                    imk_track_fix, imk_track_attach, imk_mask_check)}
