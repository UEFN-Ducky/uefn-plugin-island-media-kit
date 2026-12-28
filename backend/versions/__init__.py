"""One edit in many formats and languages: versions that follow the main video, and automatic framing for them."""
from __future__ import annotations

from ..edit import fields
from ..edit import timeline as tl
from . import link

fields.register("versions", sequence=dict(version=fields.Field(None, kind="object")))


def write(doc, sequences, changed):
    """Put the videos back; the open one is also what the project shows, and a finished export of a changed one is stale."""
    video = doc["video"]
    current = next((q for q in sequences if q["id"] == video.get("seqCur")), None)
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

    return {fn.__name__: fn for fn in (imk_versions_get, imk_version_create, imk_version_state, imk_version_preview, imk_version_apply)}
