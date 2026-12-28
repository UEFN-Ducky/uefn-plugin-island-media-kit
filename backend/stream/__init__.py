"""Live streaming: RTMP(S) to YouTube, Twitch, Kick and custom targets at once.

Stream keys are only set in Settings (secret fields ``targets.SECRET_IDS``), never through
a tool or panel call, so they never land in a chat.
"""
from __future__ import annotations

import threading
import time

from . import engine, hotkey, inputs, profiles, program, targets

OPTIONS = "stream.options"
CONNECT_WAIT = 12.0  # how long Go live waits to say which services really took the stream
UNSEEN = 15.0  # a preview nobody has asked for this long ends by itself


def shutdown() -> int:
    """Unload hook: stop every live stream; no ffmpeg or stream thread is left on return."""
    return engine.shutdown()


def build(api, core, actions=None) -> dict:
    def _secrets():
        from backend.agent.secrets import get_key_fresh, set_key
        return get_key_fresh, set_key

    def _targets():
        get_key, set_key = _secrets()
        return targets.Targets(core.data, get_key, set_key)

    lock, sound_lock = threading.Lock(), threading.Lock()
    live = {"streamer": None, "preset": None, "seen": 0.0, "muted": []}

    def _options() -> dict:
        saved = core.data.get(OPTIONS)
        saved = saved if isinstance(saved, dict) else {}
        return dict(share=saved.get("share") or "auto", max_kbps=dict(saved.get("max_kbps") or {}),
                    audio=[dict(a) for a in saved["audio"]] if isinstance(saved.get("audio"), list) else None,
                    mic=dict(saved["mic"]) if isinstance(saved.get("mic"), dict) else None,
                    game_gain_db=float(saved.get("game_gain_db") or 0),
                    levels={k: dict(v) for k, v in (saved.get("levels") or {}).items()})

    def _fail(code, text):
        return dict(ok=False, code=code, error=str(text))

    def _show(preset, source, overlay, ffmpeg, levels=None):
        """The running program when it already shows this preset, else a new one with the source on it.
        ``levels``: sound levels for this program only."""
        p = profiles.preset(preset)
        show = program.current()
        fits = show and (show.w, show.h, show.fps) == (p["width"], p["height"], p["fps"])
        if fits and levels:
            inputs.follow(show, _options(), levels)
        if fits and source is None and not overlay:
            return show
        spec = inputs.scene(core, source, p["width"], p["height"], p["fps"], overlay)
        if not fits:
            if show:
                show.stop()
            show = program.set_main(program.Program(ffmpeg, p["width"], p["height"], p["fps"], api.log).start())
            show.cover_spec = lambda: inputs.privacy_scene(core, p["width"], p["height"], p["fps"])
            inputs.follow(show, _options(), levels or {})
        try:
            show.switch(spec)
        except RuntimeError:
            if not fits:
                show.stop()
            raise
        return show

    def _on_air():
        streamer = live["streamer"]
        return streamer if streamer and streamer.state not in ("stopped", "failed") else None

    def imk_stream_targets() -> dict:
        """List live-stream targets (YouTube, Twitch, Kick, custom): on/off, server and whether a key is saved."""
        return dict(ok=True, targets=_targets().list(), presets=sorted(engine.PRESETS))

    def imk_stream_target_set(service: str, enabled=None, server=None) -> dict:
        """Turn a live-stream target on or off or change its RTMP(S) server; keys are set in Settings, never here."""
        try:
            return dict(ok=True, target=_targets().set(service, enabled=enabled, server=server))
        except ValueError as exc:
            return _fail("invalid_arguments", exc)

    def imk_stream_options(share: str = "", max_kbps=None, audio=None) -> dict:
        """Read or change how streams are sent. share: auto | separate | common (one encode at the rate
        every service takes). max_kbps: {service: highest video kbps}, 0 clears it. audio: the sound
        inputs, a list of {id, label, kind: desktop | app | mic | file, device?, window?, path?, gain_db,
        mute, delay_ms}; app without a window hears the scene's window. [] sends only the sound of videos in
        the scene; "auto" (the start) adds the app of a window or the desktop of a screen, never a
        microphone. A running program takes new inputs at once."""
        with sound_lock:
            return _set_options(share, max_kbps, audio)

    def _set_options(share, max_kbps, audio):
        now = _options()
        try:
            if share:
                if share not in profiles.SHARE:
                    raise ValueError("share is auto, separate or common.")
                now["share"] = share
            for service, kbps in dict(max_kbps or {}).items():
                if service not in profiles.RULES:
                    raise ValueError("Service must be one of " + ", ".join(profiles.RULES) + ".")
                if int(kbps or 0) > 0:
                    now["max_kbps"][service] = max(500, min(50000, int(kbps)))
                else:
                    now["max_kbps"].pop(service, None)
            if audio is not None:
                now["audio"] = None if audio == "auto" else inputs.clean_sounds(audio)
                show, ids = program.current(), [row["id"] for row in now["audio"] or []]
                for id in ids:  # what the new list says counts
                    now["levels"].pop(id, None)
                if show:
                    inputs.forget_once(show, ids, ("gain_db", "mute", "delay_ms"))
                    inputs.follow(show, now)
        except (TypeError, ValueError) as exc:
            return _fail("invalid_arguments", exc)
        if share or max_kbps or audio is not None:
            core.data.put(OPTIONS, now)
        return dict(ok=True, options=now, sound_choices=inputs.sound_choices())

    def imk_stream_profiles(preset: str = "1080p30", services=None, share: str = "") -> dict:
        """What each service will get with a preset (codec, constant bitrate, keyframes, its limit), how many
        encodes that takes and the upload speed needed. Without services: the ones turned on, else all."""
        now = _options()
        try:
            chosen = list(services or [r["service"] for r in _targets().list() if r["enabled"]] or profiles.RULES)
            plan = profiles.plan(chosen, preset, share or now["share"], now["max_kbps"])
        except (TypeError, ValueError) as exc:
            return _fail("invalid_arguments", exc)
        return dict(ok=True, presets=profiles.PRESETS, **plan)

    def imk_stream_start(preset: str = "1080p30", source=None, overlay=None, services=None, levels=None) -> dict:
        """Go live to every enabled target (or the services listed), each with settings it takes and its own
        connection. Answers once the services took the stream or refused it.

        preset: 720p30 | 1080p30 | 1080p60. source: {kind: screen|window|uefn|fortnite|scene|file|test, path?, window?, name?};
        empty keeps the scene of a running preview. overlay: a rendered motion scene {path, x?, y?}
        (alpha .webm/.mov or .png) drawn on top. levels: {sound id: {gain_db, mute, delay_ms}} for this stream
        only, over the saved ones (ids: mic, desktop, app, scene, master).
        """
        keys = []
        with lock:
            if _on_air():
                return _fail("already_live", "A stream is already running; stop it first.")
            chosen = _targets().resolve(services or None)
            keys = [t["key"] for t in chosen]
            if not chosen:
                return _fail("no_targets", "Turn on a target and save its stream key in Settings → Island Media Kit first.")
            now = _options()
            try:
                plan = profiles.plan([t["name"] for t in chosen], preset, now["share"], now["max_kbps"])
                ffmpeg = engine.find_ffmpeg()
                encoder = engine.pick_encoder(ffmpeg)
                show = _show(preset, source, overlay, ffmpeg, inputs.clean_levels(levels))
            except (TypeError, ValueError, RuntimeError) as exc:
                return _fail("invalid_arguments", targets.scrub(str(exc), keys))
            streamer = engine.Streamer(show, chosen, plan, ffmpeg, encoder, log=api.log,
                                       scrub=lambda s: targets.scrub(s, keys)).start()
            live.update(preset=preset, streamer=streamer, muted=inputs.starts_muted(now, show))
        labels = {name: spec["label"] for name, spec in targets.SERVICES.items()}
        streamer.wait_connected(CONNECT_WAIT)
        rows = [t.info() for t in streamer.targets]
        on = [labels[r["name"]] for r in rows if r["state"] == "live"]
        rest = [labels[r["name"]] + (": " + r["error"] if r["error"] else " is still connecting") for r in rows
                if r["state"] != "live"]
        if streamer.state in ("failed", "stopped"):
            why = "; ".join(rest) or (streamer.errors or ["the stream ended."])[-1]
            return dict(_fail("not_live", "Not live. " + why), targets=[r["name"] for r in rows], services=rows)
        message = ("Live to " + ", ".join(on) + "." if on else "Not live yet.") + (" " + "; ".join(rest) + "." if rest else "")
        return dict(ok=True, targets=[t["name"] for t in chosen], live=[r["name"] for r in rows if r["state"] == "live"],
                    services=rows, preset=preset, message=message.replace("..", "."))

    def imk_stream_stop() -> dict:
        """End the live stream on every target."""
        with lock:
            streamer = _on_air()
            if not streamer:
                return dict(ok=True, message="Not live.")
            streamer.stop()
            return dict(ok=True, stats=streamer.stats(), message="Stream ended.")

    def imk_stream_status() -> dict:
        """Live-stream health: state, fps, upload_kbps, dropped frames, reconnects, sound levels, the microphone
        (mic, muted) and services: for each its state, bitrate_kbps, health (good, weak, bad), dropped,
        reconnects and the reason when it is not good. hide_key {key, active, reason}: the key that hides
        everything from inside any program while a stream runs. starts_muted: the ids of the sounds this
        stream started muted with, or the next one will."""
        streamer, now, show = live["streamer"], _options(), program.current()
        mic = now["mic"] or {}
        sound = dict(mic=(mic.get("device") or "default") if mic.get("on") else "", muted=bool(mic.get("muted")),
                     starts_muted=live["muted"] if _on_air() else inputs.starts_muted(now, show))
        if not streamer:
            return dict(ok=True, state="offline", services=[], upload_kbps=0, hide_key=dict(hotkey.IDLE), **sound,
                        **({"program": show.info()} if show else {}))
        stats = streamer.stats()
        if show and not _on_air():
            stats["program"] = show.info()  # a preview after the stream, not the program that ended
        return dict(ok=True, preset=live["preset"], **sound, **stats)

    def imk_stream_audio(mic=None, muted=None, mic_gain_db=None, game_gain_db=None) -> dict:
        """Change the sound of the stream while it runs, or before: mic true (the default microphone), false or
        a microphone's id or name; muted silences the microphone; mic_gain_db and game_gain_db -60..24, game
        being the sound of the shared window or screen. Nothing restarts."""
        with sound_lock:
            now = _options()
            row = now["mic"]
            if row is None:  # takes over what was set on a microphone from the options
                old = now["levels"].pop("mic", {})
                row = dict(on=False, device="", muted=bool(old.get("mute")), gain_db=old.get("gain_db", 0.0),
                           delay_ms=old.get("delay_ms", 0))
            changed = [name for name, value in (("mute", muted), ("gain_db", mic_gain_db)) if value is not None]
            try:
                if mic is not None:
                    row["on"] = bool(mic)
                    if isinstance(mic, str):
                        row["device"] = mic.strip()[:200]
                        row["on"] = bool(row["device"])
                    elif mic:
                        row["device"] = ""
                if muted is not None:
                    row["muted"] = bool(muted)
                if mic_gain_db is not None:
                    row["gain_db"] = max(-60.0, min(24.0, float(mic_gain_db)))
                if game_gain_db is not None:
                    now["game_gain_db"] = max(-60.0, min(24.0, float(game_gain_db)))
                    for id in ("app", "desktop"):  # the last control that was moved counts
                        now["levels"].get(id, {}).pop("gain_db", None)
            except (TypeError, ValueError):
                return _fail("invalid_arguments", "The gains are numbers in dB.")
            now["mic"] = row
            core.data.put(OPTIONS, now)
            show = program.current()
            if show:
                inputs.forget_once(show, ("mic",), changed)
                if game_gain_db is not None:
                    inputs.forget_once(show, ("app", "desktop"), ("gain_db",))
                inputs.follow(show, now)
        return dict(ok=True, mic=(row["device"] or "default") if row["on"] else "", muted=row["muted"], mic_gain_db=row["gain_db"],
                    game_gain_db=now["game_gain_db"], sounds=show.info()["sounds"] if show else [])

    def _forget(show):
        """End a preview that nobody looks at any more; a stream takes it over instead."""
        while show.running:
            time.sleep(.5)
            with lock:
                if _on_air():
                    return
                if time.monotonic() - live["seen"] > UNSEEN:
                    show.stop()
                    return

    def imk_stream_preview(source=None, overlay=None, scene: str = "", preset: str = "1080p30", on=None) -> dict:
        """picture: a JPEG data link of what viewers get, taken from the frame that goes out. While live that is
        the last sent frame, whatever source says. Before, it shows source and overlay (as in
        imk_stream_start) or the saved scene, with sound levels in program; ask again within 15 seconds and
        it goes on, else it ends by itself. on=false ends it now."""
        with lock:
            try:
                show, on_air = program.current(), bool(_on_air())
                if on is False:
                    if show and not on_air:
                        show.stop()
                    return dict(ok=True, running=on_air, live=on_air, picture="")
                live["seen"] = time.monotonic()
                if scene:
                    source = dict(kind="scene", name=scene)
                asked = repr((source, overlay, preset))
                if not on_air and (source or overlay) and (show is None or live.get("asked") != asked):
                    before, show = show, _show(preset, source, overlay, engine.find_ffmpeg())
                    live["asked"] = asked
                    if show is not before:
                        threading.Thread(target=_forget, args=(show,), name="imk-stream-preview", daemon=True).start()
                if show is None:
                    return dict(ok=True, running=False, live=False, picture="")
                live["seen"] = time.monotonic()
            except (TypeError, ValueError, RuntimeError) as exc:
                return _fail("invalid_arguments", exc)
        return dict(ok=True, running=True, live=on_air, picture=show.picture(), program=show.info())
    imk_stream_preview.panel_only = True

    def imk_stream_privacy(on: bool = True, reason: str = "") -> dict:
        """Hide everything at once: viewers see the privacy scene (or a grey picture) and hear nothing, and
        no service is connected again until a scene is picked. on=false returns to the last scene."""
        show = program.current()
        if show is None:
            return _fail("not_running", "Nothing is being shown.")
        if on:
            show.hide(reason or "Hidden by you.")
            return dict(ok=True, program=show.info())
        if show.privacy:
            if not show.back:
                return _fail("pick_a_scene", "Pick a scene to end privacy.")
            try:
                show.switch(show.back())  # a window that is gone is refused here
            except (ValueError, RuntimeError) as exc:
                return _fail("scene_failed", exc)
        return dict(ok=True, program=show.info())

    def imk_stream_level(id: str = "master", gain_db=None, mute=None, delay_ms=None) -> dict:
        """Change one sound while live or in the preview: its id from the status ("master" for the whole mix,
        "scene" for the scene's own sound), gain_db -60..24, mute, delay_ms 0..2000. The next stream starts
        with the same gain and delay; a mute is remembered for the microphone only."""
        with sound_lock:
            show = program.current()
            if show is None:
                return _fail("not_running", "Nothing is being shown.")
            try:
                sound = show.set_level(str(id), gain_db, mute, delay_ms)
            except (TypeError, ValueError) as exc:
                return _fail("invalid_arguments", exc)
            given = [name for name, value in (("gain_db", gain_db), ("mute", mute), ("delay_ms", delay_ms))
                     if value is not None]
            if given:
                now = _options()
                inputs.remember(now, sound, show.scene, given)
                inputs.forget_once(show, (sound["id"], "scene:" + show.scene) if sound["id"] == "scene" else (sound["id"],), given)
                core.data.put(OPTIONS, now)
                inputs.follow(show, now)  # the next scene keeps it too
            return dict(ok=True, sound=sound)

    # The scenes feature registers these: features.py writes their tools, panel calls and nodes by itself.
    core.stream_extras = dict(imk_stream_options=imk_stream_options, imk_stream_profiles=imk_stream_profiles,
                              imk_stream_preview=imk_stream_preview, imk_stream_privacy=imk_stream_privacy,
                              imk_stream_level=imk_stream_level, imk_stream_audio=imk_stream_audio)
    return dict(imk_stream_targets=imk_stream_targets, imk_stream_target_set=imk_stream_target_set,
                imk_stream_start=imk_stream_start, imk_stream_stop=imk_stream_stop,
                imk_stream_status=imk_stream_status)
