"""One edit in many formats and languages: versions that follow the main video, and automatic framing for them."""
from __future__ import annotations

import hashlib
from pathlib import Path
import subprocess
import tempfile

from ..edit import fields
from ..edit import timeline as tl
from ..edit.presets import ASPECTS
from . import link, reframe

fields.register("versions", sequence=dict(version=fields.Field(None, kind="object")),
                clip=dict(keep=fields.Field([], check=reframe.checked_keep), layout=fields.Field(None, kind="object", check=reframe.checked_layout)))


def watch(ffmpeg, path, start, length):
    """Small grey pictures of a piece of footage, for what moves in it."""
    w, h = reframe.GRID
    run = subprocess.run([str(ffmpeg), "-nostdin", "-v", "error", "-ss", "%.3f" % start, "-t", "%.3f" % (length + .4), "-i", str(path), "-an", "-vf", "fps=%d,scale=%d:%d:flags=area,format=gray" % (reframe.LOOK, w, h),
                          "-f", "rawvideo", "-"], capture_output=True, timeout=600, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if run.returncode or not run.stdout:
        raise ValueError("The footage could not be read")
    return run.stdout


def write(doc, sequences, changed, looks=True):
    """Put the videos back; the open one is also what the project shows, and a finished export of one that looks different is stale."""
    video = doc["video"]
    current = next((q for q in sequences if q["id"] == video.get("seqCur")), None)
    if looks:
        video["exports"] = {k: v for k, v in (video.get("exports") or {}).items() if k not in {q.get("vMode", "trailer") for q in sequences if q["id"] in changed}}
    if current is not None and current["id"] in changed:
        doc["video"] = tl.load_sequence(video, sequences, current)
    else:
        video["seqs"] = sequences
    return doc


def build(api, core, actions):
    def project(project_id):
        doc = core.get_project(project_id)
        if doc is None:
            raise ValueError("Project not found")
        return doc, tl.sequence_list(doc.get("video") or {})

    def chosen(sequences, sequence_id, version_ids):
        """The main video and the versions meant: all of them, or the named ones."""
        main = link.main_of(sequences, sequence_id or (sequences[0]["id"] if sequences else ""))
        rows, wanted = link.versions_of(sequences, main["id"]), list(version_ids or [])
        unknown = set(wanted) - {q["id"] for q in rows}
        if unknown:
            raise ValueError("Not a version of %s: %s" % (main.get("name", "this video"), ", ".join(sorted(map(str, unknown)))))
        return main, [q for q in rows if not wanted or q["id"] in wanted]

    def told(q, rows=None):
        v = q.get("version") or {}
        out = dict(id=q["id"], name=q.get("name", ""), format=q.get("aspect", "16:9"), language=v.get("lang", ""), duration=tl.duration(q))
        if v:
            out["states"] = {p: link.state_of(q, p) for p in link.PARTS}
        return dict(out, **link.summary(rows), rows=rows) if rows is not None else out

    def imk_versions_get(project_id="", sequence_id=""):
        """The main video of a video and its versions (formats, languages), with what each part does:
        follow, override (keeps its own) or locked, and how many changes of the main video wait."""
        try:
            doc, sequences = project(project_id)
            main, rows = chosen(sequences, sequence_id or doc["video"].get("seqCur"), ())
            media = doc["video"].get("media") or []
            items = [dict(told(q), **link.summary(link.update(main, q, media)[1])) for q in rows]
            return dict(ok=True, revision=doc.get("revision"), main=told(main), items=items)
        except Exception as exc:
            return core._error(exc)

    def imk_version_create(project_id="", sequence_id="", format="", language="", name="", expected_revision=None, origin_id=""):
        """Make a version of a video that follows it: another format (16:9, 9:16, 1:1, 4:5), another language, or both.
        A new format fills its frame from the middle and keeps its own crop; a new language keeps its own titles and captions."""
        made = {}

        def change(doc):
            sequences = tl.sequence_list(doc["video"])
            main = link.main_of(sequences, sequence_id or doc["video"].get("seqCur"))
            q = link.create(main, format, language, name)
            twin = next((x for x in link.versions_of(sequences, main["id"]) if (x.get("aspect"), x["version"].get("lang", "")) == (q["aspect"], q["version"].get("lang", ""))), None)
            if twin:
                raise ValueError("There is one already: " + (twin.get("name") or twin["id"]))
            at = max(i for i, x in enumerate(sequences) if x["id"] == main["id"] or (x.get("version") or {}).get("of") == main["id"]) + 1
            sequences.insert(at, q)
            made.update(q)
            return write(doc, sequences, ())
        result = core.mutate(project_id, expected_revision, "imk_version_create", change, origin_id)
        return dict(ok=True, revision=result["revision"], version=told(made)) if result.get("ok") else result

    def imk_version_state(project_id="", version_id="", states=None, expected_revision=None, origin_id=""):
        """Set what parts of a version do, e.g. {"titles": "locked", "crop": "override", "cuts": "follow"}.
        Parts: cuts, crop, titles, captions, sound, look."""
        made = {}

        def change(doc):
            sequences = tl.sequence_list(doc["video"])
            q = next((x for x in sequences if x["id"] == version_id), None)
            if q is None:
                raise ValueError("Unknown version")
            made.update(link.set_states(q, states))
            return write(doc, sequences, ())
        result = core.mutate(project_id, expected_revision, "imk_version_state", change, origin_id)
        return dict(ok=True, revision=result["revision"], version=told(made)) if result.get("ok") else result

    def imk_version_preview(project_id="", sequence_id="", version_ids=None, parts=None, resolve=""):
        """What an update from the main video would do to its versions, stored nowhere. Per version rows of kind
        update, add, remove, move, own (its own edit, kept) or conflict (changed on both sides)."""
        try:
            doc, sequences = project(project_id)
            main, rows = chosen(sequences, sequence_id or doc["video"].get("seqCur"), version_ids)
            media = doc["video"].get("media") or []
            return dict(ok=True, revision=doc.get("revision"), main=told(main), items=[told(q, link.update(main, q, media, parts or (), resolve)[1]) for q in rows])
        except Exception as exc:
            return core._error(exc)

    def imk_version_apply(project_id="", sequence_id="", version_ids=None, parts=None, resolve="", expected_revision=None, origin_id=""):
        """Bring the main video's changes to its versions, or only to the named ones, as one undoable edit. Own and
        locked parts stay. parts=["sound"] brings only those, also to a version that keeps its own (never to a locked one).
        Conflicts stay open unless resolve is "main" (take the main video) or "mine" (keep the version's)."""
        report = []

        def change(doc):
            video = doc["video"]
            sequences = tl.sequence_list(video)
            main, rows = chosen(sequences, sequence_id or video.get("seqCur"), version_ids)
            if not rows:
                raise ValueError("This video has no versions yet")
            media = video.get("media") or []
            for q in rows:
                new, done = link.update(main, q, media, parts or (), resolve)
                tl.validate(dict(new, media=media))
                sequences[next(i for i, x in enumerate(sequences) if x["id"] == q["id"])] = new
                report.append(told(new, done))
            return write(doc, sequences, {r["id"] for r in report if r["changes"]})
        result = core.mutate(project_id, expected_revision, "imk_version_apply", change, origin_id)
        return dict(ok=True, revision=result["revision"], items=report) if result.get("ok") else result

    def source_file(row, folder):
        asset = api.data.get("asset." + str(row.get("asset_ref") or ""))
        if not isinstance(asset, dict) or asset.get("status", "ready") != "ready":
            raise ValueError("The footage is not ready")
        if asset.get("storage") == "linked":
            from ..media.linked import resolve_linked_source
            return resolve_linked_source(api.data, asset)
        from ..media import read_chunk_bytes
        target, whole = Path(folder) / "source.bin", hashlib.sha256()
        with target.open("wb") as out:
            for chunk in asset.get("chunks") or []:
                raw = read_chunk_bytes(api.data, chunk)
                if not isinstance(raw, bytes):
                    raise ValueError("The stored file is not complete")
                out.write(raw)
                whole.update(raw)
        if whole.hexdigest() != asset.get("sha256"):
            raise ValueError("The stored file changed")
        return target

    def moving(clip, row, frame):
        """Where the movement is over the clip, or None and why nobody could look."""
        shot = reframe.Shot(clip, row, frame)
        first, last = min(shot.at), max(shot.at)
        try:
            if last - first > 1800:
                raise ValueError("The clip is longer than half an hour")
            from ..render.runtime import _helper
            pair = _helper()[0]()
            if not pair:
                raise ValueError("The video tool is missing")
            with tempfile.TemporaryDirectory(prefix="imk-frame-") as folder:
                raw = watch(pair[0], source_file(row, folder), first, last - first)
            return reframe.aim_of(shot, first, reframe.movement(raw, shot.axis)), ""
        except Exception as exc:
            return None, str(exc) if isinstance(exc, ValueError) else type(exc).__name__

    def pinned(clip, main):
        """The boxes of the clip and of the same clip in the main video."""
        theirs = next((c for c in main.get("clips") or [] if c["id"] == clip["id"] and c.get("mediaId") == clip.get("mediaId")), {})
        own = clip.get("keep") or []
        return own + [r for r in theirs.get("keep") or [] if r["name"] not in {o["name"] for o in own}]

    def pictures(doc, sequences, version_id, clip_ids=()):
        q = next((x for x in sequences if x["id"] == version_id), None)
        if q is None:
            raise ValueError("Unknown version")
        media = {m["id"]: m for m in doc["video"].get("media") or []}
        rows = [c for c in q.get("clips") or [] if (media.get(c.get("mediaId")) or {}).get("kind") in ("video", "image") and (not clip_ids or c["id"] in clip_ids)]
        unknown = set(clip_ids or ()) - {c["id"] for c in rows}
        if unknown:
            raise ValueError("Not a picture or video of this version: " + ", ".join(sorted(map(str, unknown))))
        return q, link.main_of(sequences, version_id), rows, media

    def imk_frame_keep(project_id="", sequence_id="", clip_id="", name="", box=None, time=None, hard=True, remove=False, expected_revision=None, origin_id=""):
        """Mark what must stay in the picture when a clip is framed for other formats: a face, the target, the timer.
        box is [left, top, width, height] as shares of the source picture; time is the second in the source video.
        Call it again with the same name and another time when it moves. hard=false is only nice to have.
        Mark it in the main video: its versions use it too. remove=true takes the box away."""
        made = []

        def change(doc):
            sequences = tl.sequence_list(doc["video"])
            q, _, rows, _ = pictures(doc, sequences, sequence_id or doc["video"].get("seqCur"), [clip_id])
            title, keep = str(name or "").strip()[:60], list(rows[0].get("keep") or [])
            if not title:
                raise ValueError("Give the box a name, like timer or driver")
            old = next((r for r in keep if r["name"] == title), None)
            keep = [r for r in keep if r is not old]
            if not remove:
                at = float(rows[0]["in"]) if time is None else time
                keys = [k for k in (old or {}).get("keys", []) if abs(k["t"] - at) > 1e-3] + [dict(t=at, box=box)]
                keep.append(dict(old or {}, name=title, hard=bool(hard), keys=keys))
            fields.apply("clip", rows[0], dict(keep=keep))
            made[:] = rows[0].get("keep") or []
            return write(doc, sequences, {q["id"]}, looks=False)
        result = core.mutate(project_id, expected_revision, "imk_frame_keep", change, origin_id)
        return dict(ok=True, revision=result["revision"], keep=made) if result.get("ok") else result

    def imk_version_reframe(project_id="", version_id="", clip_ids=None, layout="auto", follow=True, preview=False, expected_revision=None, origin_id=""):
        """Frame the clips of a version for its format, so that every box marked with imk_frame_keep stays visible.
        layout auto takes the first that works: crop (moves calmly along), split (two parts under each other), inset
        (a small part shown on top), full (the whole picture over a soft copy of itself). Without marked boxes the crop
        follows what moves (follow=false keeps it in the middle). preview=true changes nothing. problems lists a box that
        still leaves the picture, with its seconds. Timers and scores are shown from the footage, never drawn anew."""
        try:
            if layout not in ("auto",) + reframe.LAYOUTS:
                raise ValueError("layout is auto, " + ", ".join(reframe.LAYOUTS))
            doc, sequences = project(project_id)
            if not preview and (expected_revision is None or int(expected_revision) != doc.get("revision")):
                return dict(ok=False, code="revision_conflict", revision=doc.get("revision"), error="Pass expected_revision: the project is at revision %s." % doc.get("revision"))
            q, main, rows, media = pictures(doc, sequences, version_id, clip_ids or ())
            if link.state_of(q, "crop") == "locked":
                raise ValueError("The crop of this version is locked")
            frame, done, report = ASPECTS[q.get("aspect", "16:9")], {}, []
            for clip in rows:
                row, keep = media[clip["mediaId"]], pinned(clip, main)
                aim, note = moving(clip, row, frame) if follow and not keep and row["kind"] == "video" and layout in ("auto", "crop") else (None, "")
                made = reframe.frame_clip(dict(clip, keep=keep), row, frame, layout, aim)
                # Boxes of the main video stay there: the version is not edited by using them.
                done[clip["id"]] = {k: v for k, v in dict(made["clip"], keep=clip.get("keep")).items() if k != "keep" or v}
                report.append(dict(clip_id=clip["id"], name=row.get("name", ""), layout=made["layout"], moves=any("x" in k or "y" in k for k in made["clip"].get("anim") or []), follows="boxes" if keep else "movement" if aim else "nothing",
                                   tried=made["tried"], problems=made["problems"], **(dict(note="In the middle: " + note) if note else {})))
            if preview:
                return dict(ok=True, revision=doc.get("revision"), items=report)

            def change(doc):
                sequences = tl.sequence_list(doc["video"])
                q = next(x for x in sequences if x["id"] == version_id)
                q["clips"] = [done.get(c["id"], c) for c in q["clips"]]
                if q.get("version") and link.state_of(q, "crop") == "follow":
                    link.set_states(q, dict(crop="override"))
                return write(doc, sequences, {version_id})
            result = core.mutate(project_id, expected_revision, "imk_version_reframe", change, origin_id)
            return dict(ok=True, revision=result["revision"], items=report) if result.get("ok") else result
        except Exception as exc:
            return core._error(exc)

    def imk_version_check(project_id="", version_id=""):
        """Look at every frame of a version: marked boxes that leave the picture, with their seconds in the video."""
        try:
            doc, sequences = project(project_id)
            q, main, rows, media = pictures(doc, sequences, version_id)
            frame, problems, marked = ASPECTS[q.get("aspect", "16:9")], [], 0
            for clip in rows:
                keep = pinned(clip, main)
                marked += len(keep)
                problems += [dict(p, clip_id=clip["id"], start=round(clip["start"] + p["start"], 3), end=round(clip["start"] + p["end"], 3)) for p in (reframe.check(dict(clip, keep=keep), media[clip["mediaId"]], frame) if keep else ())]
            return dict(ok=True, revision=doc.get("revision"), marked=marked, problems=sorted(problems, key=lambda p: p["start"]))
        except Exception as exc:
            return core._error(exc)

    return {fn.__name__: fn for fn in (imk_versions_get, imk_version_create, imk_version_state, imk_version_preview, imk_version_apply,
                                       imk_frame_keep, imk_version_reframe, imk_version_check)}
