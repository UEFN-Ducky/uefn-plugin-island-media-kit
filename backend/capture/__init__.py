"""Record a screen, window, UEFN or Fortnite into the media library; keep a replay buffer.

Actions: imk_record_start, imk_record_stop, imk_record_list, imk_record_save_replay.
Play Tester hook: ``core.playtester_record`` = dict(start(run_id), stop(run_id)).
"""
from . import command, session as _session

MAX_RUNNING = 3


def shutdown():
    """Unload hook: stop every recording and replay buffer; no ffmpeg is left on return."""
    return _session.shutdown()


def build(api, core):
    live = {}   # id -> Session
    runs = {}   # play tester run id -> record id

    def fail(code, text):
        return dict(ok=False, code=code, error=text)

    def start(mode="record", target="screen", title="", fps=30, audio="auto", max_seconds=3600,
              replay_seconds=30, label=""):
        try:
            if mode not in ("record", "replay"):
                return fail("invalid_arguments", "mode is record or replay.")
            if target not in command.TARGETS:
                return fail("invalid_arguments", "target is one of " + ", ".join(command.TARGETS) + ".")
            if type(fps) is not int or not 1 <= fps <= command.MAX_FPS:
                return fail("invalid_arguments", "fps is 1 through %d." % command.MAX_FPS)
            if type(max_seconds) is not int or not 1 <= max_seconds <= command.MAX_SECONDS:
                return fail("invalid_arguments", "max_seconds is 1 through %d." % command.MAX_SECONDS)
            if type(replay_seconds) is not int or not 5 <= replay_seconds <= 600:
                return fail("invalid_arguments", "replay_seconds is 5 through 600.")
            if sum(1 for s in live.values() if s.running) >= MAX_RUNNING:
                return fail("too_many", "Stop a running capture first.")
            made = _session.Session(mode, target, str(title or "")[:200], fps, str(audio or "auto")[:200],
                                    str(label or "")[:80], replay_seconds, max_seconds).start()
            live[made.id] = made
            return dict(ok=True, record=made.info())
        except ValueError as exc:
            return fail("record_failed", str(exc))
        except Exception:
            return fail("record_failed", "The capture could not start.")

    def stop(record_id="", save_seconds=None, project_id=""):
        """Stop a capture. A recording's file is added to the project's media when the host provides
        core.store_recording; a replay buffer saves its last save_seconds first."""
        s = live.get(str(record_id))
        if s is None:
            return fail("not_found", "No capture with that id.")
        try:
            try:
                saved = s.save_replay(save_seconds) if s.mode == "replay" and s.running else None
            finally:
                s.stop()  # a failed save still ends ffmpeg
            path = saved or s.output
            if path is None or not path.exists() or path.stat().st_size == 0:
                return fail("record_failed", "Nothing was recorded; check the window title.")
            result = dict(ok=True, record=s.info(), file=str(path), bytes=path.stat().st_size)
            keep = getattr(core, "store_recording", None)
            if keep and project_id:
                result["media"] = keep(project_id=project_id, path=str(path), name=s.label or path.name)
            return result
        except ValueError as exc:
            return fail("record_failed", str(exc))
        except Exception:
            return fail("record_failed", "The capture could not be finished.")

    def save_replay(record_id="", seconds=None, project_id=""):
        """Save the last seconds of a running replay buffer; it keeps buffering."""
        s = live.get(str(record_id))
        if s is None or s.mode != "replay":
            return fail("not_found", "No replay buffer with that id.")
        try:
            path = s.save_replay(seconds)
        except ValueError as exc:
            return fail("record_failed", str(exc))
        except Exception:
            return fail("record_failed", "The replay could not be saved.")
        result = dict(ok=True, file=str(path), bytes=path.stat().st_size)
        keep = getattr(core, "store_recording", None)
        if keep and project_id:
            result["media"] = keep(project_id=project_id, path=str(path), name=path.name)
        return result

    def list_records():
        return dict(ok=True, records=[s.info() for s in live.values()])

    def play_start(run_id, target="fortnite", title=""):
        out = start(target=target, title=title, label="Play Tester " + str(run_id)[:40])
        if out.get("ok"):
            runs[str(run_id)] = out["record"]["id"]
        return out

    def play_stop(run_id, project_id=""):
        rid = runs.pop(str(run_id), None)
        return stop(rid, project_id=project_id) if rid else fail("not_found", "That run was not being recorded.")

    core.playtester_record = dict(start=play_start, stop=play_stop)
    return {"imk_record_start": start, "imk_record_stop": stop, "imk_record_list": list_records,
            "imk_record_save_replay": save_replay}
