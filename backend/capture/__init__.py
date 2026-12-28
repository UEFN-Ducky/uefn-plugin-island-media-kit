"""Record a screen, window, UEFN or Fortnite into the media library; keep a replay buffer.

Actions: imk_record_start, imk_record_stop, imk_record_list, imk_record_save_replay.
Takes of earlier runs, storage and settings: ``library`` (imk_record_library, _recover, _settings).
Play Tester hook: ``core.playtester_record`` = dict(start(run_id), stop(run_id)).
"""
import threading
import time
from pathlib import Path

from . import command, library, session as _session, sources_panel

MAX_RUNNING = 3


def shutdown():
    """Unload hook: stop every recording and replay buffer; no ffmpeg is left on return."""
    return _session.shutdown()


def build(api, core):
    live = {}   # id -> Session
    runs = {}   # play tester run id -> record id

    def fail(code, text):
        return dict(ok=False, code=code, error=text)

    def project(pid):
        """The project's document in the open workspace, or None."""
        try:
            return core.get_project(pid) if pid else None
        except Exception:
            return None

    def add_to_media(pid, path, name):
        """The finalizer's importer: the media row of ``path``, added now unless it is there already."""
        doc = project(pid)
        if doc is None:
            raise ValueError("Its project is not in the open workspace.")
        row = library.linked_row(core, doc, path)
        if row:
            return row
        out = {}
        for _attempt in range(3):
            out = core.store_recording(project_id=pid, path=path, name=name)
            if not isinstance(out, dict):
                return dict(id="added")
            if out.get("code") != "revision_conflict":
                break
        if not out.get("ok"):
            raise ValueError(out.get("error") or "It could not be added to Media.")
        return out.get("item") or out

    def finish(ident, project_id="", ended_by=""):
        """Finalize a take and add it to its project; the one path for stop, limits, crash and restart."""
        take = _session.load_take(ident) or {}
        if take.get("state") != "imported" and project(project_id or take.get("project_id")):
            _session.update_take(ident, space=library.space(core))
        return _session.finalize(ident, add_to_media if getattr(core, "store_recording", None) else None,
                                 project_id, ended_by)

    def answer(take, record=None, project_id=""):
        """What a stop or save returns. An imported take asked into another project is added there too, once."""
        if take["state"] == "failed":
            return fail("record_failed", "Nothing was recorded; check the window title.")
        if not take.get("files"):
            return fail("record_failed", take.get("error") or "The recording is still being finished.")
        files = take["files"]
        result = dict(ok=True, record=record or library.summary(take), file=files[0]["file"], files=[f["file"] for f in files],
                      bytes=sum(f.get("bytes") or 0 for f in files), seconds=round(sum(f.get("seconds") or 0 for f in files), 2),
                      state=take["state"], project_id=take.get("project_id", ""))
        added = [f["media_id"] for f in files if f.get("media_id")]
        if added and project_id and project_id != take.get("project_id"):
            try:
                rows = [add_to_media(project_id, f["file"], Path(f["file"]).name) for f in files]
                result.update(media=dict(ok=True, item=rows[0]), media_ids=[r.get("id") for r in rows], project_id=project_id)
            except ValueError as exc:
                result.update(media=dict(ok=False, error=str(exc)), import_error=str(exc))
        elif added:
            row = next((m for m in ((project(take.get("project_id")) or {}).get("video") or {}).get("media") or []
                        if m.get("id") == added[0]), None)
            result.update(media=dict(ok=True, item=row or dict(id=added[0])), media_ids=added)
        if take.get("error"):
            result["import_error"] = take["error"]
            result.setdefault("media", dict(ok=False, error=take["error"]))
        if take.get("markers"):
            result["markers"] = take["markers"]
        return result

    def ended(s, by):
        try:
            finish(s.id, ended_by=by)
        except Exception:
            pass  # the take stays on disk as it is; the next start or imk_record_recover goes on
        finally:
            _session.HELD.discard(s.id)

    def start(mode="record", target="screen", title="", fps: int | None = None, audio: str | None = None,
              max_seconds: int | None = None, replay_seconds: int | None = None, label="", project_id: str | None = None):
        """Start recording the screen, a window, UEFN or Fortnite (mode=record), or a replay buffer of the last
        seconds (mode=replay); max_seconds=0 records until stopped. The take is added to project_id however it ends.
        A value you give is used as given; one you leave out comes from imk_record_settings. The answer names both."""
        s = None
        try:
            if mode not in ("record", "replay"):
                return fail("invalid_arguments", "mode is record or replay.")
            if target not in command.TARGETS:
                return fail("invalid_arguments", "target is one of " + ", ".join(command.TARGETS) + ".")
            use = library.resolve(fps=fps, audio=audio, max_seconds=max_seconds, replay_seconds=replay_seconds)
            fps, max_seconds, replay_seconds = use["fps"], use["max_seconds"], use["replay_seconds"]
            if type(fps) is not int or not 1 <= fps <= command.MAX_FPS:
                return fail("invalid_arguments", "fps is 1 through %d." % command.MAX_FPS)
            if type(max_seconds) is not int or not 0 <= max_seconds <= command.MAX_SECONDS:
                return fail("invalid_arguments", "max_seconds is 1 through %d, or 0 for no limit." % command.MAX_SECONDS)
            if type(replay_seconds) is not int or not 5 <= replay_seconds <= 600:
                return fail("invalid_arguments", "replay_seconds is 5 through 600.")
            if project_id and project(project_id) is None:
                return fail("not_found", "That project is not in the open workspace.")
            if project_id is None:
                project_id = use["project_id"] if project(use["project_id"]) else ""
            if sum(1 for x in live.values() if x.running or x.starts_at) >= MAX_RUNNING:
                return fail("too_many", "Stop a running capture first.")
            s = _session.Session(mode, target, str(title or "")[:200], fps, str(use["audio"] or "auto")[:200],
                                 str(label or "")[:80], replay_seconds, max_seconds, settings=use,
                                 project_id=str(project_id or ""), on_end=ended)
            if use["countdown"] and mode == "record":
                live[s.id] = s
                if not s.count_down(use["countdown"]):
                    live.pop(s.id, None)
                    return fail("cancelled", "The recording was stopped before it began.")
            s.start()
            live[s.id] = s
            return dict(ok=True, record=s.info(), fps=fps, audio=s.audio, max_seconds=max_seconds,
                        replay_seconds=replay_seconds, project_id=s.project_id)
        except ValueError as exc:
            text = str(exc)
        except Exception:
            text = "The capture could not start."
        if s is not None:
            live.pop(s.id, None)
        return fail("record_failed", text)

    def stop(record_id="", save_seconds=None, project_id=""):
        """Stop a capture and add it to its project (project_id, else the one it started with). A replay
        buffer saves its last save_seconds first. Also takes the id of a capture that ended by itself."""
        s = live.get(str(record_id))
        if s is None:
            return finished(record_id, project_id)
        try:
            if s.starts_at:
                s.stop()
                return dict(ok=True, record=s.info(), cancelled=True)
            by, was_running = s.end_reason(), s.running
            s.stop()  # first: a failed save still ends ffmpeg
            by = "stop" if was_running else by
            take = _session.load_take(s.id)
            if s.mode == "replay" and take and take["state"] == "recording" and not take.get("files"):
                _session.update_take(s.id, state="recorded", ended=time.time(), ended_by=by)
                path = s.save_replay(save_seconds)
                info = _session.probe(path) or dict(bytes=path.stat().st_size)
                _session.update_take(s.id, files=[dict(file=str(path), **info)])
                for part, _ in s.segments():
                    part.unlink(missing_ok=True)
            take = finish(s.id, project_id, by)
            return answer(take, s.info(), project_id)
        except ValueError as exc:
            return fail("record_failed", str(exc))
        except Exception:
            return fail("record_failed", "The capture could not be finished.")
        finally:
            if not s.running and not s.starts_at:
                s.join()
                _session.HELD.discard(s.id)

    def finished(record_id, project_id=""):
        """The same answer for a take this run did not start."""
        take = _session.load_take(record_id)
        if take is None or take["state"] == "discarded":
            return fail("not_found", "No capture with that id.")
        if _session.in_use(take):
            return fail("busy", "Another Ducky window is recording or finishing this take.")
        try:
            _session.end_orphan(take)
            return answer(finish(take["id"], project_id), project_id=project_id)
        except ValueError as exc:
            return fail("record_failed", str(exc))
        except Exception:
            return fail("record_failed", "The capture could not be finished.")

    def save_replay(record_id="", seconds=None, project_id=""):
        """Save the last seconds of a running replay buffer; it keeps buffering. The moment of the press is
        marked in the saved replay and in every recording that runs."""
        pressed = time.time()
        s = live.get(str(record_id))
        if s is None or s.mode != "replay":
            return fail("not_found", "No replay buffer with that id.")
        try:
            for other in list(live.values()):
                if other.mode == "record" and other.running:
                    with _session._io:
                        take = _session.load_take(other.id) or {}
                        _session.update_take(other.id, markers=(take.get("markers") or []) + [
                            dict(time=round(pressed - other.started, 2), at=pressed, name="Replay saved")])
            wanted = float(seconds or s.seconds)
            path = s.save_replay(seconds)
            info = _session.probe(path) or dict(bytes=path.stat().st_size)
            length = info.get("seconds") or 0
            child = dict(s.take(), id=path.stem.rsplit(" ", 1)[-1], label=s.label or "Replay", project_id=s.project_id,
                         state="recorded", started=pressed - length, ended=pressed, ended_by="replay_saved",
                         seconds=length, files=[dict(file=str(path), **info)],
                         markers=[dict(time=length, at=pressed, name="Replay saved")])
            _session.save_take(child)
            result = answer(finish(child["id"], project_id))
            if length and length < wanted - 1:
                result.update(short=True, message="The buffer held only %g of %g s." % (round(length, 1), wanted))
            return result
        except ValueError as exc:
            return fail("record_failed", str(exc))
        except Exception:
            return fail("record_failed", "The replay could not be saved.")

    def list_records():
        """The captures of this run, running and ended. imk_record_library also has the earlier ones."""
        return dict(ok=True, records=[s.info() for s in list(live.values())])

    def unfinished():
        """Takes nobody is working on that are not finished, or not in their project yet."""
        return [t for t in _session.all_takes() if not _session.in_use(t) and (
            t["state"] in _session.OPEN_STATES or t["state"] == "ready" and t.get("project_id"))]

    def recover(record_id="", project_id="", auto=False):
        """Finish what a crash or restart left. ``auto`` only touches takes whose project is open here."""
        done = []
        if record_id:
            take = _session.load_take(record_id)
            if take is None:
                raise ValueError("No recording with that id.")
            rows = [] if _session.in_use(take) else [take]
        else:
            rows = unfinished()
        for take in rows:
            if auto and project(take.get("project_id")) is None:
                continue
            _session.end_orphan(take)
            try:
                done.append(finish(take["id"], project_id if record_id or not take.get("project_id") else ""))
            except (OSError, ValueError):
                continue
        return done

    def recover_soon():
        """At start: finish and add what the last run left, in the background and only when there is something."""
        try:
            waiting = [t for t in unfinished() if project(t.get("project_id")) is not None]
        except Exception:
            return None
        if not waiting:
            return None
        thread = threading.Thread(target=recover, kwargs=dict(auto=True), name="imk-recover", daemon=True)
        thread.start()
        return thread

    def play_start(run_id, target="fortnite", title=""):
        out = start(target=target, title=title, label="Play Tester " + str(run_id)[:40], project_id="")
        if out.get("ok"):
            runs[str(run_id)] = out["record"]["id"]
        return out

    def play_stop(run_id, project_id=""):
        rid = runs.pop(str(run_id), None)
        return stop(rid, project_id=project_id) if rid else fail("not_found", "That run was not being recorded.")

    core.playtester_record = dict(start=play_start, stop=play_stop)
    core.recordings = dict(recover=recover, recover_soon=recover_soon, project=project)
    return {"imk_record_start": start, "imk_record_stop": stop, "imk_record_list": list_records,
            "imk_record_save_replay": save_replay, **sources_panel.build()}
