"""Live streaming: RTMP(S) to YouTube, Twitch, Kick and custom targets at once.

Stream keys are only set in Settings (secret fields ``targets.SECRET_IDS``), never through
a tool or panel call, so they never land in a chat.
"""
from __future__ import annotations

import threading

from . import engine, targets


def shutdown() -> int:
    """Unload hook: stop every live stream; no ffmpeg or stream thread is left on return."""
    return engine.shutdown()


def build(api, core) -> dict:
    def _secrets():
        from backend.agent.secrets import get_key_fresh, set_key
        return get_key_fresh, set_key

    def _targets():
        get_key, set_key = _secrets()
        return targets.Targets(core.data, get_key, set_key)

    lock = threading.Lock()
    live = {"streamer": None, "keys": [], "preset": None}

    def imk_stream_targets() -> dict:
        """List live-stream targets (YouTube, Twitch, Kick, custom): on/off, server and whether a key is saved."""
        return dict(ok=True, targets=_targets().list(), presets=sorted(engine.PRESETS))

    def imk_stream_target_set(service: str, enabled=None, server=None) -> dict:
        """Turn a live-stream target on or off or change its RTMP(S) server; keys are set in Settings, never here."""
        try:
            return dict(ok=True, target=_targets().set(service, enabled=enabled, server=server))
        except ValueError as exc:
            return dict(ok=False, code="invalid_arguments", error=str(exc))

    def imk_stream_start(preset: str = "1080p30", source=None, overlay=None, services=None) -> dict:
        """Go live: stream to every enabled target (or the services listed) with one ffmpeg, auto-reconnecting.

        preset: 720p30 | 1080p30 | 1080p60. source: {kind: screen|file|test, path?, window?}.
        overlay: a rendered motion scene {path, x?, y?} (alpha .webm/.mov or .png) drawn on top.
        """
        with lock:
            if live["streamer"] and live["streamer"].state not in ("stopped", "failed"):
                return dict(ok=False, code="already_live", error="A stream is already running; stop it first.")
            names, urls, keys = _targets().resolve(services or None)
            if not urls:
                return dict(ok=False, code="no_targets",
                            error="Turn on a target and save its stream key in Settings → Island Media Kit first.")
            try:
                ffmpeg = engine.find_ffmpeg()
                cmd = engine.build_command(ffmpeg, urls, preset=preset, source=source, overlay=overlay,
                                           encoder=engine.pick_encoder(ffmpeg))
            except (ValueError, RuntimeError) as exc:
                return dict(ok=False, code="invalid_arguments", error=targets.scrub(str(exc), keys))
            live.update(keys=keys, preset=preset, streamer=engine.Streamer(
                cmd, names, scrub=lambda s: targets.scrub(s, keys), log=api.log,
                target_kbps=engine.PRESETS[preset]["bitrate"] + engine.AUDIO_KBPS).start())
            api.log(f"stream: live to {', '.join(names)} at {preset}")
            return dict(ok=True, targets=names, preset=preset, message=f"Live to {', '.join(names)}.")

    def imk_stream_stop() -> dict:
        """End the live stream on every target."""
        with lock:
            streamer = live["streamer"]
            if not streamer or streamer.state in ("stopped", "failed"):
                return dict(ok=True, message="Not live.")
            streamer.stop()
            return dict(ok=True, stats=streamer.stats(), message="Stream ended.")

    def imk_stream_status() -> dict:
        """Live-stream health: state, fps, bitrate, dropped frames, reconnects and each target's state."""
        streamer = live["streamer"]
        if not streamer:
            return dict(ok=True, state="offline")
        return dict(ok=True, preset=live["preset"], **streamer.stats())

    return dict(imk_stream_targets=imk_stream_targets, imk_stream_target_set=imk_stream_target_set,
                imk_stream_start=imk_stream_start, imk_stream_stop=imk_stream_stop,
                imk_stream_status=imk_stream_status)
