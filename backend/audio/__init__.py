"""The sound mixer: levels in dB, pan, buses, effects, ducking and fades (route, inserts, duck), and its agent tools."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import subprocess
import tempfile

from ..edit import timeline as tl
from . import duck, inserts, route

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def build(api, core, actions) -> dict:
    def safely(fn):
        try:
            return fn()
        except Exception as exc:
            return core._error(exc)

    def sequence(project, sequence_id):
        ident = sequence_id or project["video"].get("seqCur")
        seq = next((q for q in tl.sequence_list(project["video"]) if q["id"] == ident), None)
        if seq is None:
            raise ValueError("That video is not in this project.")
        return seq

    def opened(project_id):
        project = core.get_project(core.safe_id(project_id))
        if not project:
            raise ValueError("Open a project first.")
        return project

    def change(project_id, sequence_id, command, fn, origin_id):
        """fn(audio, seq, project) works on the mixer settings of one video in place and returns what to answer."""
        pid, answer, result = core.safe_id(project_id), {}, {}

        def mutate(doc):
            seq = sequence(doc, sequence_id)
            audio = deepcopy(seq.get("audio") or {})
            answer.clear()
            answer.update(fn(audio, seq, doc) or {})
            audio = route.checked({k: v for k, v in audio.items() if v})
            row = next(q for q in doc["video"]["seqs"] if q["id"] == seq["id"])
            if audio:
                row["audio"] = audio
            else:
                row.pop("audio", None)
            exports = dict(doc["video"].get("exports") or {})
            exports.pop(seq.get("vMode", "trailer"), None)
            doc["video"]["exports"] = exports
            answer.update(sequence_id=seq["id"], audio=audio)
            return doc
        for _attempt in range(3):
            result = core.mutate(pid, opened(project_id)["revision"], command, mutate, origin_id=origin_id)
            if result.get("code") != "revision_conflict":
                break
        return dict(ok=True, revision=result["revision"], **answer) if result.get("ok") else result

    def imk_audio_mix(project_id="", sequence_id=""):
        """The mixer of a video: every track with its bus and settings, the buses, ducking, and the effects there are
        with [default, lowest, highest] of each param. Levels are dB, -60 is silence, pan goes from -1 to 1."""
        def run():
            project = opened(project_id)
            seq = sequence(project, sequence_id)
            a, media = seq.get("audio") or {}, {m["id"]: m for m in project["video"]["media"]}
            tracks = [dict(id=l["id"], name=l.get("name") or "", bus=route.bus_of(l, seq["clips"], media), muted=bool(l.get("mute")),
                           clips=sum(c["track"] == l["id"] for c in seq["clips"]), **((a.get("tracks") or {}).get(l["id"]) or {})) for l in seq["lanes"]]
            return dict(ok=True, sequence_id=seq["id"], tracks=tracks, buses={b: (a.get("buses") or {}).get(b) or {} for b in route.BUSES + ("master",)},
                        duck={k: v for k, v in (a.get("duck") or {}).items() if k != "speech"} or None, soft_cuts=bool(a.get("softCuts")),
                        loudness=a.get("loudness"), effects={k: {n: list(v) for n, v in p.items()} for k, p in inserts.KINDS.items()},
                        fade_shapes=list(route.CURVES))
        return safely(run)

    def imk_audio_set(project_id="", sequence_id="", target="", gain_db=None, pan=None, mute=None, bus="", effects=None, soft_cuts=None,
                      loudness=None, origin_id=""):
        """Set a strip of the mixer. target: a track id, dialogue, music, game, effects or master; only what is given
        changes. effects: the whole list, as [{kind, on, params}] (imk_audio_mix names them). bus sends a track to a
        bus. soft_cuts takes the click off hard cuts of the whole video. loudness: {lufs, peak} the export is brought
        to, {off: true} to leave the mix as it is, {} for the file kind's own. A clip's own gainDb, pan, inserts,
        gainEnv, fadeInCurve and fadeOutCurve are clip fields: change them with imk_timeline_apply."""
        def run():
            strip = {k: v for k, v in dict(gainDb=gain_db, pan=pan, inserts=effects).items() if v is not None}

            def fn(audio, seq, doc):
                if soft_cuts is not None:
                    audio["softCuts"] = bool(soft_cuts)
                if loudness is not None:
                    audio["loudness"] = loudness
                if not target:
                    if strip or bus or mute is not None:
                        raise ValueError("Say which track or bus with target.")
                    return {}
                is_bus = target in route.BUSES + ("master",)
                if not is_bus:
                    lane = next((l for l in seq["lanes"] if l["id"] == target), None)
                    if lane is None:
                        raise ValueError("target is a track id, a bus or master.")
                    if lane.get("lock"):
                        raise ValueError("This track is locked.")
                    if bus and bus not in route.BUSES:
                        raise ValueError("The buses are " + ", ".join(route.BUSES) + ".")
                    # The open video keeps its tracks beside the list as well.
                    rows = [q.get("lanes") or [] for q in doc["video"]["seqs"] if q["id"] == seq["id"]]
                    if doc["video"].get("seqCur") == seq["id"]:
                        rows.append(doc["video"].get("lanes") or [])
                    for row in (l for lanes in rows for l in lanes if l["id"] == target):
                        if bus:
                            row["bus"] = bus
                        if mute is not None:
                            row["mute"] = bool(mute)
                elif bus:
                    raise ValueError("Only a track is sent to a bus.")
                elif mute is not None:
                    if target == "master":
                        raise ValueError("The master has no mute; use gain_db.")
                    strip["mute"] = bool(mute)
                group = audio.setdefault("buses" if is_bus else "tracks", {})
                group[target] = {**(group.get(target) or {}), **strip}
                return {}
            return change(project_id, sequence_id, "audio.set", fn, origin_id)
        return safely(run)

    def source(row, folder):
        """The original file of a media row as a path."""
        from ..media.linked import resolve_linked_source
        asset = core.data.get("asset." + str(row.get("asset_ref") or ""))
        if not isinstance(asset, dict):
            raise ValueError("The original file is missing.")
        if asset.get("storage") == "linked":
            return resolve_linked_source(core.data, asset, wait=True)
        path = Path(folder) / "source.bin"
        with path.open("wb") as out:
            for chunk in sorted(asset.get("chunks") or [], key=lambda c: c.get("index", 0)):
                raw = core.data.get_file(chunk["path"])
                if not isinstance(raw, bytes) or len(raw) != chunk["size"]:
                    raise ValueError("The original file is not complete on this PC yet.")
                out.write(raw)
        return path

    def heard(row):
        from ..speech.engines import ffmpeg
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            return duck.listen(ffmpeg(), source(row, folder), _NO_WINDOW)

    def imk_audio_listen(project_id="", media_id=""):
        """Where someone talks in a file, as [[from, to]] in its own seconds."""
        def run():
            row = next((m for m in opened(project_id)["video"]["media"] if m["id"] == media_id), None)
            if row is None:
                raise ValueError("That file is not in this project.")
            return dict(ok=True, speech=heard(row))
        return safely(run)
    imk_audio_listen.panel_only = True

    def imk_audio_duck(project_id="", sequence_id="", on=True, db=8.0, lead=0.08, hold=0.2, release=0.35, bus="music", again=False, origin_id=""):
        """Lower the music (or the game or effects bus) while someone talks on the dialogue bus: by db, starting lead
        seconds early, held for hold and back over release. It listens to the dialogue files for where they are loud,
        so the dialogue bus should hold voices only. The dips follow later edits; again=true listens once more."""
        def run():
            if not on:
                return change(project_id, sequence_id, "audio.duck", lambda audio, seq, doc: audio.pop("duck", None) and {}, origin_id)
            project = opened(project_id)
            seq = sequence(project, sequence_id)
            media = {m["id"]: m for m in project["video"]["media"]}
            voices = {l["id"] for l in seq["lanes"] if route.bus_of(l, seq["clips"], media) == "dialogue"}
            used = {c["mediaId"] for c in seq["clips"] if c["track"] in voices and media.get(c.get("mediaId"), {}).get("kind") in ("audio", "video")
                    and media[c["mediaId"]].get("has_audio") is not False}
            if not used:
                raise ValueError("Nothing is on the dialogue bus. Send the track with the voice there first: imk_audio_set(target=<track>, bus=\"dialogue\").")
            before = ((seq.get("audio") or {}).get("duck") or {}).get("speech") or {}
            speech = {m: rows for m, rows in before.items() if m in used and not again}
            for mid in sorted(used - set(speech)):
                speech[mid] = heard(media[mid])
            silent = [media[m]["name"] for m in sorted(speech) if not speech[m]]

            def fn(audio, _seq, _doc):
                audio["duck"] = dict(db=db, lead=lead, hold=hold, release=release, bus=bus, speech=speech)
                dips = duck.spoken([c for c in seq["clips"] if c["track"] in voices and c.get("mediaId") in used and not c.get("muted")], audio["duck"])
                return dict(dips=[[round(a, 2), round(b, 2)] for a, b in dips[:200]], count=len(dips), silent_files=silent)
            return change(project_id, sequence_id, "audio.duck", fn, origin_id)
        return safely(run)

    def imk_audio_crossfade(project_id="", sequence_id="", first_clip="", second_clip="", origin_id=""):
        """Crossfade two overlapping clips on different tracks at even power: the first fades out and the second in over
        the time they share, without a dip or a bump in between."""
        def run():
            seq = sequence(opened(project_id), sequence_id)
            rows = [next((c for c in seq["clips"] if c["id"] == i), None) for i in (first_clip, second_clip)]
            if None in rows:
                raise ValueError("Name two clips of this video.")
            a, b = sorted(rows, key=lambda c: c["start"])
            shared = tl.end(a) - b["start"]
            if a["track"] == b["track"] or shared <= .01 or tl.end(b) <= tl.end(a):
                raise ValueError("The clips must overlap on two tracks: the second starts before the first ends, and ends after it.")
            for clip, patch in ((a, dict(fadeOut=shared, fadeOutCurve="equal")), (b, dict(fadeIn=shared, fadeInCurve="equal"))):
                done = actions["imk_timeline_apply"](project_id, seq["id"], "clip_patch", dict(clip_id=clip["id"], patch=patch), None,
                                                     opened(project_id)["revision"], origin_id)
                if not done.get("ok"):
                    return done
            return dict(ok=True, revision=done.get("revision"), seconds=round(shared, 3))
        return safely(run)

    return dict(imk_audio_mix=imk_audio_mix, imk_audio_set=imk_audio_set, imk_audio_duck=imk_audio_duck, imk_audio_listen=imk_audio_listen, imk_audio_crossfade=imk_audio_crossfade)
